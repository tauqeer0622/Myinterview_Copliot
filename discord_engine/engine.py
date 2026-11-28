import asyncio
import logging
import random
from typing import Dict, Any, Optional

from .config import get_discord_config, DiscordConfig
from .database import log_activity, get_stats, get_all_guild_checkpoints
from .browser_controller import DiscordBrowserController

logger = logging.getLogger("discord_engine.engine")

class DiscordEngine:
    def __init__(self, config: Optional[DiscordConfig] = None):
        self.config = config or get_discord_config()
        self.browser = DiscordBrowserController(self.config)
        self.agent_client = None
        self.is_running = False
        self._task: Optional[asyncio.Task] = None
        self._client_task: Optional[asyncio.Task] = None
        self._stop_event = asyncio.Event()

    async def start(self):
        if self.is_running:
            return
        self.is_running = True
        self._stop_event.clear()
        self.config = get_discord_config()

        # If DISCORD_TOKEN is provided, run exact D:\discord_agent client (discord.py-self)
        if self.config.discord_token:
            try:
                from .agent import DiscordAgentClient
                self.agent_client = DiscordAgentClient(self.config)
                self._client_task = asyncio.create_task(self.agent_client.start(self.config.discord_token))
                log_activity("INFO", "Discord Agent connected via Gateway Token (exact D:\\discord_agent architecture active).")
                print("\n[Discord Engine] Connected via User Token. Real-time message listener + Adaptive Prefix Search active.")
            except Exception as e:
                logger.error(f"Failed starting Discord Agent Token Client: {e}")
                log_activity("ERROR", f"Agent Token start error: {str(e)}. Falling back to visual browser.")

        # Also maintain visual browser capability
        if not self.config.discord_token:
            self._task = asyncio.create_task(self._run_browser_loop())
            log_activity("INFO", "Discord visual channel harvester loop active.")

    async def stop(self):
        if not self.is_running:
            return
        self.is_running = False
        self._stop_event.set()

        if self.agent_client and not self.agent_client.is_closed():
            try:
                await self.agent_client.close()
            except Exception:
                pass
            self.agent_client = None

        if self._client_task:
            self._client_task.cancel()
            self._client_task = None

        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

        await self.browser.stop()
        log_activity("INFO", "Discord candidate scraping engine stopped.")

    async def scrape_now(self) -> Dict[str, Any]:
        """Manually trigger a single scrape round across target channels."""
        log_activity("INFO", "Manual scrape round triggered from dashboard.")
        
        # If Agent client is live, trigger guild sync
        if self.agent_client and not self.agent_client.is_closed():
            asyncio.create_task(self.agent_client.sync_all_guilds())
            return {
                "success": True,
                "mode": "gateway_agent",
                "message": f"Syncing {len(self.agent_client.guilds)} guilds with Adaptive Prefix search tree.",
                "stats": get_stats()
            }

        # Otherwise run visual browser scrape
        channels = self.config.target_channels
        total_scraped = 0
        total_leads = 0

        for ch in channels:
            server = ch["server"]
            channel = ch["channel"]
            res = await self.browser.scrape_channel(server, channel)
            if res.get("success"):
                total_scraped += res.get("messages_scraped", 0)
                total_leads += res.get("leads_found", 0)
            await asyncio.sleep(random.uniform(3.0, 6.0))

        return {
            "success": True,
            "mode": "visual_browser",
            "channels_scanned": len(channels),
            "messages_scraped": total_scraped,
            "leads_found": total_leads,
            "stats": get_stats()
        }

    async def _run_browser_loop(self):
        """Autonomous visual browser scraping loop."""
        while not self._stop_event.is_set():
            try:
                channels = self.config.target_channels
                for ch in channels:
                    if self._stop_event.is_set():
                        break
                    server = ch["server"]
                    channel = ch["channel"]
                    await self.browser.scrape_channel(server, channel)
                    await asyncio.sleep(random.uniform(15.0, 30.0))

                for _ in range(self.config.scrape_interval_minutes * 6):
                    if self._stop_event.is_set():
                        break
                    await asyncio.sleep(10)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in Discord scraping loop: {e}")
                await asyncio.sleep(60)

    def get_status(self) -> Dict[str, Any]:
        stats = get_stats()
        is_agent_connected = self.agent_client is not None and not self.agent_client.is_closed()
        mode = "gateway_agent" if is_agent_connected else ("visual_browser" if self.is_running else "idle")
        checkpoints = get_all_guild_checkpoints()
        
        return {
            "state": "running" if self.is_running else "stopped",
            "mode": mode,
            "stats": stats,
            "checkpoints": checkpoints,
            "configured_channels": len(self.config.target_channels),
            "token_configured": bool(self.config.discord_token)
        }
