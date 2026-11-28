import os
import time
import json
import random
import threading
import urllib.request
import urllib.error
from datetime import datetime, timezone
from typing import Dict, Any, Optional, Tuple

from discord_engine.database import (
    init_db,
    log_activity,
    get_discord_outreach_eligible_users,
    record_dc_outreach,
    update_dc_outreach_step2,
    get_dc_awaiting_reply_users,
    get_dc_outreach_count_today,
    get_dc_outreach_stats,
)
from discord_engine.outreach_generator import discord_outreach_generator


class DiscordOutreachEngine:
    """
    Safeguarded 2-Step Discord DM Outreach Engine (8 DMs/day max):
    - Step 1: Sends unique, zero-link icebreaker to shared-server users.
    - Step 2: Delivers invite link ONLY after the recipient replies.
    - Instant Captcha / 429 / Verification circuit breaker + 6-12 min pacing delays.
    """

    API_BASE = "https://discord.com/api/v9"

    def __init__(self):
        init_db()
        self.state: str = "stopped"  # stopped | running | paused
        self.activity: str = "Idle"
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    @property
    def daily_limit(self) -> int:
        return int(os.getenv("DISCORD_DAILY_DM_LIMIT", "8"))

    @property
    def min_delay(self) -> int:
        return int(os.getenv("DISCORD_DM_MIN_DELAY", "360"))

    @property
    def max_delay(self) -> int:
        return int(os.getenv("DISCORD_DM_MAX_DELAY", "720"))

    @property
    def dry_run(self) -> bool:
        return os.getenv("DISCORD_OUTREACH_DRY_RUN", "true").lower() in ("true", "1", "yes")

    @property
    def auto_step2(self) -> bool:
        return os.getenv("DISCORD_AUTO_SEND_STEP2", "true").lower() in ("true", "1", "yes")

    @property
    def token(self) -> str:
        return (os.getenv("DISCORD_OUTREACH_TOKEN", "") or os.getenv("DISCORD_TOKEN", "")).strip()

    def get_status(self) -> Dict[str, Any]:
        stats = get_dc_outreach_stats()
        return {
            "state": self.state,
            "activity": self.activity,
            "sent_today": stats["sent_today"],
            "daily_limit": self.daily_limit,
            "dry_run": self.dry_run,
            "stats": stats,
        }

    def start(self) -> Dict[str, Any]:
        if self.state == "running":
            return {"success": True, "message": "Discord DM Outreach already running."}
        self._stop_event.clear()
        self.state = "running"
        self.activity = "Starting Discord DM Outreach..."
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="DiscordOutreachWorker")
        self._thread.start()
        log_activity("INFO", f"Discord 2-Step DM Outreach started (limit={self.daily_limit}/day, dry_run={self.dry_run}).")
        return {"success": True, "message": "Discord DM Outreach started."}

    def stop(self) -> Dict[str, Any]:
        self._stop_event.set()
        self.state = "stopped"
        self.activity = "Idle"
        log_activity("INFO", "Discord DM Outreach stopped.")
        return {"success": True, "message": "Discord DM Outreach stopped."}

    def _sleep_with_cancel(self, seconds: float) -> bool:
        steps = int(seconds * 2)
        for _ in range(steps):
            if self._stop_event.is_set():
                return False
            time.sleep(0.5)
        return True

    def test_single_dry_run(self) -> Dict[str, Any]:
        """Tests picking 1 eligible Discord user and synthesizing Step 1 & Step 2 previews in dry-run mode."""
        candidates = get_discord_outreach_eligible_users(limit=1)
        if not candidates:
            return {"success": False, "message": "No eligible Discord Snowflake users remaining in discord_users."}

        user = candidates[0]
        msg1 = discord_outreach_generator.generate_step1_icebreaker(user)
        msg2 = discord_outreach_generator.generate_step2_invite(user)

        record_dc_outreach(
            user_id=user["user_id"],
            username=user.get("username", ""),
            display_name=user.get("display_name", ""),
            server_name=user.get("server_name", ""),
            intent_tags=user.get("intent_tags", ""),
            message_1=msg1,
            status="dry_run",
            mode="dry_run",
        )
        log_activity("INFO", f"[DRY RUN] Discord DM preview for @{user.get('username')} ({user.get('server_name')}): \"{msg1}\"")
        return {
            "success": True,
            "mode": "dry_run",
            "user_id": user["user_id"],
            "username": user.get("username"),
            "server_name": user.get("server_name"),
            "step1_icebreaker": msg1,
            "step2_invite": msg2,
        }

    def _api_request(self, method: str, path: str, payload: Optional[dict] = None) -> Tuple[int, dict]:
        url = f"{self.API_BASE}{path}"
        headers = {
            "Authorization": self.token,
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        }
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                raw = resp.read().decode("utf-8")
                return resp.status, json.loads(raw) if raw else {}
        except urllib.error.HTTPError as he:
            raw = he.read().decode("utf-8", errors="ignore")
            try:
                body = json.loads(raw)
            except Exception:
                body = {"message": raw[:200]}
            return he.code, body

    def _run_loop(self):
        try:
            dry_mode = self.dry_run
            if not self.token:
                dry_mode = True
                log_activity("WARN", "No DISCORD_TOKEN found in .env. Operating in DRY RUN mode for safe outreach simulation.")

            me_id = None
            if not dry_mode:
                st, me_data = self._api_request("GET", "/users/@me")
                if st != 200:
                    self.state = "paused"
                    self.activity = f"Auth failed ({st}). Check token."
                    log_activity("ERROR", f"Discord outreach auth failed ({st}): {me_data.get('message', '')}")
                    return
                me_id = me_data.get("id")

            while not self._stop_event.is_set() and self.state == "running":
                # 1. Check Step 2 Replies
                if not dry_mode and self.auto_step2 and me_id:
                    self._check_and_send_step2(me_id)

                # 2. Check Daily Limit
                sent_today = get_dc_outreach_count_today()
                if sent_today >= self.daily_limit:
                    now = datetime.now(timezone.utc)
                    secs_until_midnight = ((24 - now.hour - 1) * 3600) + ((60 - now.minute - 1) * 60) + (60 - now.second) + 300
                    hrs = secs_until_midnight // 3600
                    mins = (secs_until_midnight % 3600) // 60
                    self.activity = f"Daily DM cap reached ({sent_today}/{self.daily_limit}). Resting {hrs}h {mins}m."
                    if not self._sleep_with_cancel(secs_until_midnight):
                        break
                    continue

                # 3. Fetch next eligible users
                candidates = get_discord_outreach_eligible_users(limit=3)
                if not candidates:
                    self.activity = "No eligible Discord leads remaining. Waiting 10 mins..."
                    if not self._sleep_with_cancel(600):
                        break
                    continue

                for user in candidates:
                    if self._stop_event.is_set() or self.state != "running":
                        break
                    if get_dc_outreach_count_today() >= self.daily_limit:
                        break

                    uid = user["user_id"]
                    uname = user.get("username", uid)
                    msg1 = discord_outreach_generator.generate_step1_icebreaker(user)

                    if dry_mode:
                        self.activity = f"[DRY RUN] Synthesized Step 1 DM for @{uname}"
                        record_dc_outreach(
                            user_id=uid,
                            username=uname,
                            display_name=user.get("display_name", ""),
                            server_name=user.get("server_name", ""),
                            intent_tags=user.get("intent_tags", ""),
                            message_1=msg1,
                            status="dry_run",
                            mode="dry_run",
                        )
                        log_activity("INFO", f"[DRY RUN] Would DM Discord @{uname}: \"{msg1}\"")
                        if not self._sleep_with_cancel(random.randint(15, 30)):
                            break
                        continue

                    # Live Step 1: Open DM channel & send message
                    self.activity = f"Sending Step 1 icebreaker to @{uname}..."
                    ch_status, ch_data = self._api_request("POST", "/users/@me/channels", {"recipient_id": str(uid)})
                    if ch_status in (401, 403) or "captcha_key" in ch_data:
                        err = f"🛑 Circuit Breaker: Discord returned {ch_status} / Captcha ({ch_data.get('message', '')}). Pausing."
                        log_activity("ERROR", err)
                        record_dc_outreach(uid, uname, user.get("display_name", ""), user.get("server_name", ""), user.get("intent_tags", ""), msg1, "circuit_breaker", "live", error_message=str(ch_data)[:120])
                        self.state = "paused"
                        self.activity = "CIRCUIT BREAKER: Verification/Captcha triggered. Paused."
                        return

                    if ch_status != 200 or not ch_data.get("id"):
                        record_dc_outreach(uid, uname, user.get("display_name", ""), user.get("server_name", ""), user.get("intent_tags", ""), msg1, "failed", "live", error_message=f"Open DM {ch_status}: {ch_data.get('message', '')}")
                        time.sleep(random.uniform(5.0, 10.0))
                        continue

                    dm_channel_id = ch_data["id"]
                    msg_status, msg_data = self._api_request("POST", f"/channels/{dm_channel_id}/messages", {"content": msg1})

                    if msg_status == 200:
                        record_dc_outreach(
                            user_id=uid,
                            username=uname,
                            display_name=user.get("display_name", ""),
                            server_name=user.get("server_name", ""),
                            intent_tags=user.get("intent_tags", ""),
                            message_1=msg1,
                            status="sent_step1",
                            mode="live",
                            dm_channel_id=dm_channel_id,
                        )
                        cnt = get_dc_outreach_count_today()
                        log_activity("SUCCESS", f"✅ Sent Discord Step 1 DM to @{uname} ({cnt}/{self.daily_limit} today)")
                        delay = random.randint(self.min_delay, self.max_delay)
                        self.activity = f"Cooldown: waiting {delay // 60}m {delay % 60}s before next Discord DM..."
                        if not self._sleep_with_cancel(delay):
                            break
                    elif msg_data.get("code") == 50007:
                        record_dc_outreach(uid, uname, user.get("display_name", ""), user.get("server_name", ""), user.get("intent_tags", ""), msg1, "privacy_restricted", "live", dm_channel_id=dm_channel_id, error_message="50007 DMs closed")
                        log_activity("INFO", f"Skipped Discord @{uname} (DMs disabled by user privacy 50007)")
                        time.sleep(random.uniform(4.0, 8.0))
                    elif "captcha_key" in msg_data or msg_status in (401, 403):
                        err = f"🛑 Circuit Breaker: Captcha or account check ({msg_status}). Pausing Discord outreach."
                        log_activity("ERROR", err)
                        record_dc_outreach(uid, uname, user.get("display_name", ""), user.get("server_name", ""), user.get("intent_tags", ""), msg1, "circuit_breaker", "live", dm_channel_id=dm_channel_id, error_message=str(msg_data)[:120])
                        self.state = "paused"
                        self.activity = "CIRCUIT BREAKER: Captcha/Lock detected. Paused."
                        return
                    elif msg_status == 429:
                        retry = float(msg_data.get("retry_after", 60))
                        if retry > 180:
                            self.state = "paused"
                            self.activity = f"Paused due to Discord 429 ({retry}s)"
                            return
                        if not self._sleep_with_cancel(retry + 10):
                            break
                    else:
                        record_dc_outreach(uid, uname, user.get("display_name", ""), user.get("server_name", ""), user.get("intent_tags", ""), msg1, "failed", "live", dm_channel_id=dm_channel_id, error_message=f"{msg_status}: {msg_data.get('message', '')}")
                        time.sleep(random.uniform(5.0, 10.0))

        except Exception as e:
            log_activity("ERROR", f"Discord outreach loop error: {str(e)[:150]}")
            self.activity = f"Error: {str(e)[:60]}"
        finally:
            if self.state != "paused":
                self.state = "stopped"
                self.activity = "Idle"

    def _check_and_send_step2(self, me_id: str):
        awaiting = get_dc_awaiting_reply_users(limit=15)
        for row in awaiting:
            if self._stop_event.is_set() or self.state != "running":
                break
            ch_id = row.get("dm_channel_id")
            if not ch_id:
                continue
            st, msgs = self._api_request("GET", f"/channels/{ch_id}/messages?limit=5")
            if st == 200 and isinstance(msgs, list):
                has_reply = any(m.get("author", {}).get("id") != me_id for m in msgs)
                if has_reply:
                    msg2 = discord_outreach_generator.generate_step2_invite(row)
                    m_st, _ = self._api_request("POST", f"/channels/{ch_id}/messages", {"content": msg2})
                    if m_st == 200:
                        update_dc_outreach_step2(row["user_id"], msg2, status="sent_step2")
                        log_activity("SUCCESS", f"🔗 Discord @{row.get('username')} replied! Delivered Step 2 invite link.")
                        time.sleep(random.uniform(15.0, 30.0))


discord_outreach_instance = DiscordOutreachEngine()

