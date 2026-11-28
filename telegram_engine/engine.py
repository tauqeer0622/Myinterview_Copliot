"""
Telegram Engine Controller
==========================
Manages background scraping execution for Telegram channels and supergroups,
interfacing with FastAPI and the Central Dashboard.
"""

import os
import asyncio
import logging
import threading
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone

from telegram_engine.config import (
    TELEGRAM_API_ID,
    TELEGRAM_API_HASH,
    TELEGRAM_PHONE,
    SESSION_FILE,
    CSV_PATH,
    TARGETS_FILE,
    DELAY_BETWEEN_TARGETS,
)
from telegram_engine.database import (
    init_db,
    get_stats,
    get_recent_leads,
    get_recent_logs,
    get_all_users_for_export,
    log_message,
    get_completed_channels,
    is_channel_completed_recently,
)
from telegram_engine.scraper import (
    get_telegram_client,
    scrape_target,
    get_joined_dialogs,
)

logger = logging.getLogger("telegram_engine.engine")


def _is_target_completed(target: Any, completed_map: Dict[str, Dict[str, Any]]) -> bool:
    """Checks whether a target entity or string has already completed scraping within 24h."""
    candidates = []
    if isinstance(target, str):
        clean = target.lower().replace("https://t.me/", "").replace("http://t.me/", "").replace("t.me/", "").replace("@", "").strip()
        candidates.append(clean)
    else:
        if hasattr(target, "id"):
            candidates.append(str(target.id))
        if hasattr(target, "username") and getattr(target, "username"):
            candidates.append(str(target.username).lower().replace("@", "").strip())
        if hasattr(target, "title") and getattr(target, "title"):
            candidates.append(str(target.title).lower().strip())

    for c in candidates:
        if c in completed_map:
            rec = completed_map[c]
            if rec.get("status") in ("completed", "completed_empty"):
                last_scraped = rec.get("last_scraped")
                if last_scraped:
                    try:
                        scraped_dt = datetime.fromisoformat(last_scraped)
                        elapsed_hours = (datetime.now(timezone.utc) - scraped_dt).total_seconds() / 3600.0
                        if elapsed_hours < 24.0:
                            return True
                    except Exception:
                        return True
                else:
                    return True
    return False


class TelegramEngine:
    """Manages the background execution and lifecycle of the Telegram Harvester."""

    def __init__(self):
        self.is_running = False
        self._stop_requested = False
        self._wake_event: Optional[asyncio.Event] = None
        self._thread: Optional[threading.Thread] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self.current_target: Optional[str] = None
        self.last_run_time: Optional[str] = None
        self.error_message: Optional[str] = None
        init_db()

    def get_status(self) -> Dict[str, Any]:
        """Return engine status and database metrics."""
        stats = get_stats()
        return {
            "platform": "telegram",
            "is_running": self.is_running,
            "current_target": str(self.current_target) if (self.current_target and isinstance(self.current_target, str)) else None,
            "last_run_time": self.last_run_time,
            "error_message": self.error_message,
            "credentials_configured": bool(TELEGRAM_API_ID and TELEGRAM_API_HASH),
            "stats": stats,
        }

    def start(self, targets: Optional[List[str]] = None, auto_joined: bool = True):
        """Start the harvester in a dedicated background worker thread."""
        if self.is_running:
            if self._wake_event and self._loop and self._loop.is_running():
                self._loop.call_soon_threadsafe(self._wake_event.set)
                log_message("INFO", "Telegram Harvester triggered for an immediate scrape pass.")
                return {"status": "triggered", "message": "Immediate scrape pass initiated."}
            return {"status": "already_running", "message": "Telegram Harvester is already active."}

        self.is_running = True
        self._stop_requested = False
        self.error_message = None

        self._thread = threading.Thread(
            target=self._run_thread_entry,
            args=(targets, auto_joined),
            daemon=True,
            name="TelegramHarvesterWorker",
        )
        self._thread.start()
        log_message("INFO", "Telegram Harvester background worker started (Continuous Mode).")
        return {"status": "started", "message": "Telegram Harvester started successfully."}

    def stop(self):
        """Signal the worker to halt gracefully."""
        if not self.is_running:
            return {"status": "not_running", "message": "Telegram Harvester is not running."}

        self._stop_requested = True
        if self._wake_event and self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._wake_event.set)
        log_message("WARNING", "Stop requested for Telegram Harvester...")
        return {"status": "stopping", "message": "Signal sent to halt Telegram Harvester."}

    def _run_thread_entry(self, custom_targets: Optional[List[str]], auto_joined: bool):
        """Thread target function to run asyncio event loop."""
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._execute_harvester(custom_targets, auto_joined))
        except Exception as exc:
            logger.error("Unhandled error in Telegram harvester thread: %s", exc)
            self.error_message = str(exc)
            log_message("ERROR", f"Thread error: {exc}")
        finally:
            self.is_running = False
            self.current_target = None
            self.last_run_time = datetime.now(timezone.utc).isoformat()
            self._loop.close()

    async def _execute_harvester(self, custom_targets: Optional[List[str]], auto_joined: bool):
        """Core async harvester execution running in a continuous cycle."""
        if not TELEGRAM_API_ID or not TELEGRAM_API_HASH:
            self.error_message = "Missing TELEGRAM_API_ID / TELEGRAM_API_HASH in .env"
            logger.error(self.error_message)
            log_message("ERROR", self.error_message)
            return

        client = get_telegram_client()
        self._wake_event = asyncio.Event()

        try:
            await client.connect()
            if not await client.is_user_authorized():
                self.error_message = "Telegram session is not authorized. Run login_telegram.bat to authenticate."
                logger.error(self.error_message)
                log_message("ERROR", self.error_message)
                return

            me = await client.get_me()
            log_message("INFO", f"Authenticated as {me.first_name} (@{getattr(me, 'username', 'N/A')})")

            while not self._stop_requested:
                # Determine targets dynamically each cycle
                targets_to_scrape: List[str] = []

                if custom_targets:
                    targets_to_scrape = [t.strip() for t in custom_targets if t.strip()]
                else:
                    # 1. Dynamically harvest all joined dialogs in user account
                    dialogs = await get_joined_dialogs(client)
                    targets_to_scrape = [d.entity for d in dialogs]

                    # 2. Also harvest targets from targets.txt for maximum reach
                    if os.path.isfile(TARGETS_FILE):
                        with open(TARGETS_FILE, "r", encoding="utf-8") as f:
                            file_targets = [
                                line.strip()
                                for line in f
                                if line.strip() and not line.strip().startswith("#")
                            ]
                        seen_unames = {getattr(d.entity, 'username', '').lower() for d in dialogs if getattr(d.entity, 'username', '')}
                        for ft in file_targets:
                            clean = ft.replace('https://t.me/', '').replace('http://t.me/', '').replace('t.me/', '').lower()
                            if clean not in seen_unames:
                                targets_to_scrape.append(ft)

                if not targets_to_scrape:
                    log_message("WARNING", "No Telegram targets found to scrape.")
                else:
                    completed_map = get_completed_channels()

                    # Separate into pending vs completed targets
                    pending_targets = []
                    done_targets = []
                    for t in targets_to_scrape:
                        if not custom_targets and _is_target_completed(t, completed_map):
                            done_targets.append(t)
                        else:
                            pending_targets.append(t)

                    if done_targets and not custom_targets:
                        log_message(
                            "INFO",
                            f"🔄 [RESUME CHECKPOINT] {len(done_targets)} channels already completed recently. "
                            f"Resuming immediately on {len(pending_targets)} pending targets!"
                        )

                    ordered_targets = pending_targets + done_targets
                    log_message("INFO", f"Active queue: {len(pending_targets)} pending targets to harvest...")

                    for target in ordered_targets:
                        if self._stop_requested:
                            log_message("INFO", "Scrape loop halted per user stop signal.")
                            break

                        if isinstance(target, str):
                            target_str = target
                        elif hasattr(target, "title") and isinstance(getattr(target, "title"), str):
                            target_str = getattr(target, "title")
                        else:
                            target_str = str(target)

                        # Checkpoint Skip: if already completed recently, skip instantly
                        if not custom_targets and _is_target_completed(target, completed_map):
                            log_message("INFO", f"⏭️ [RESUME] Skipping '{target_str}' (Already completed in SQLite). Next target...")
                            continue

                        self.current_target = str(target_str)
                        try:
                            await scrape_target(client, target)
                            # Refresh map dynamically so newly completed channels are recorded
                            completed_map = get_completed_channels()
                        except Exception as exc:
                            logger.error("Error scraping %s: %s", target_str, exc)
                            log_message("ERROR", f"Error scraping {target_str}: {exc}")

                        if self._stop_requested:
                            break

                        await asyncio.sleep(DELAY_BETWEEN_TARGETS)

                if self._stop_requested or custom_targets:
                    break

                self.current_target = "Idle (Monitoring for new groups)"
                self.last_run_time = datetime.now(timezone.utc).isoformat()
                log_message("INFO", "Telegram scrape cycle completed. Harvester staying ACTIVE in background (next scan in 15 mins).")

                # Paced sleep between cycles, awake instantly on stop or scrape-now trigger
                self._wake_event.clear()
                for _ in range(900):  # 15 minutes sleep
                    if self._stop_requested or self._wake_event.is_set():
                        break
                    await asyncio.sleep(1)

        finally:
            if client.is_connected():
                await client.disconnect()


# Singleton instance
telegram_engine_instance = TelegramEngine()

