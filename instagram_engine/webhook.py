"""
Instagram Official Meta Messenger API Webhook & 1-Fixed-Keyword Auto-DM Engine
================================================================================
Implements 100% Free, Official, Infinite-Contact Auto-DM delivery:
- Listens to Meta Webhook notifications for comments on Reels & Posts.
- Locks strictly onto the 1 Single Fixed Keyword (default: 'COPILOT').
- Checks for whole-word exact matching (no false triggers from substrings).
- Prevents double-DMs by tracking processed comment IDs in SQLite.
- Dispatches clickable link DM via Meta Send API (POST /me/messages).
- Optionally posts a randomized public comment reply to boost the Instagram algorithm.
"""

import re
import random
import logging
import aiohttp
from typing import Dict, Any, Optional, Tuple

from .config import config
from .database import (
    add_log,
    is_comment_already_processed,
    record_auto_dm,
    get_auto_dms_count_today,
    get_recent_auto_dms,
)

logger = logging.getLogger("instagram_engine.webhook")


class InstagramWebhookHandler:
    def __init__(self):
        self.api_version = "v27.0"
        self.graph_base = f"https://graph.facebook.com/{self.api_version}"

    def verify_challenge(self, mode: Optional[str], token: Optional[str], challenge: Optional[str]) -> Optional[str]:
        """Validates Meta's webhook subscription verification handshake."""
        expected_token = config.webhook_verify_token
        if mode == "subscribe" and token == expected_token:
            add_log("INFO", "Meta Webhook verification handshake successful.")
            return challenge
        add_log("WARN", f"Meta Webhook verification failed. Received token: '{token}'")
        return None

    def matches_fixed_keyword(self, comment_text: str) -> bool:
        """Checks if the comment contains the 1 fixed keyword as a standalone token."""
        if not comment_text:
            return False
        kw = config.fixed_keyword.strip()
        pattern = r"\b" + re.escape(kw) + r"\b"
        return bool(re.search(pattern, comment_text, re.IGNORECASE))

    async def send_meta_dm(self, user_id: str, message_text: str, comment_id: Optional[str] = None) -> Tuple[bool, Optional[str]]:
        """Sends an automated Direct Message to the user using Meta's Private Reply API (by comment_id) or Send API."""
        if not config.page_access_token:
            return False, "INSTAGRAM_PAGE_ACCESS_TOKEN is not configured in .env"

        url = f"{self.graph_base}/me/messages"
        headers = {"Authorization": f"Bearer {config.page_access_token}"}
        recipient = {"comment_id": comment_id} if comment_id else {"id": user_id}
        payload = {
            "recipient": recipient,
            "message": {"text": message_text.replace("\\n", "\n")},
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload, headers=headers, timeout=10) as resp:
                    resp_json = await resp.json()
                    if resp.status == 200:
                        return True, None
                    error_msg = resp_json.get("error", {}).get("message", str(resp_json))
                    return False, f"Meta API Error ({resp.status}): {error_msg}"
        except Exception as exc:
            return False, f"Network exception: {str(exc)}"

    async def send_public_reply(self, comment_id: str) -> Tuple[bool, Optional[str]]:
        """Posts a randomized public reply under the comment to increase engagement."""
        if not config.public_reply_enabled or not config.public_replies:
            return False, "Public reply disabled"
        if not config.page_access_token:
            return False, "PAGE_ACCESS_TOKEN missing"

        reply_text = random.choice(config.public_replies)
        url = f"{self.graph_base}/{comment_id}/replies"
        headers = {"Authorization": f"Bearer {config.page_access_token}"}
        payload = {"message": reply_text}

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload, headers=headers, timeout=10) as resp:
                    if resp.status == 200:
                        return True, None
                    resp_json = await resp.json()
                    error_msg = resp_json.get("error", {}).get("message", str(resp_json))
                    return False, f"Reply API Error: {error_msg}"
        except Exception as exc:
            return False, f"Reply exception: {str(exc)}"

    async def process_payload(self, data: Dict[str, Any], force_dry_run: bool = False) -> Dict[str, Any]:
        """Processes an incoming Meta Webhook notification event."""
        processed_count = 0
        matched_count = 0
        results = []

        entries = data.get("entry", [])
        for entry in entries:
            changes = entry.get("changes", [])
            for change in changes:
                field = change.get("field")
                if field != "comments":
                    continue

                value = change.get("value", {})
                comment_id = str(value.get("id", ""))
                comment_text = value.get("text", "").strip()
                user_info = value.get("from", {})
                user_id = str(user_info.get("id", ""))
                username = user_info.get("username", "")
                media_info = value.get("media", {})
                media_id = str(media_info.get("id", ""))

                if not comment_id or not user_id:
                    continue

                processed_count += 1

                # 1. Deduplication guard: ignore already answered comments
                if is_comment_already_processed(comment_id):
                    add_log("DEBUG", f"Skipping already-processed comment ID: {comment_id}")
                    continue

                # 2. Strict keyword match against the 1 Fixed Keyword
                if not self.matches_fixed_keyword(comment_text):
                    add_log("DEBUG", f"Comment '{comment_text[:40]}' on media {media_id} did not match keyword '{config.fixed_keyword}'.")
                    continue

                matched_count += 1
                dm_text = config.auto_dm_text

                # 3. Dry Run / Missing Token Handling
                if force_dry_run or config.dry_run or not config.page_access_token:
                    status = "dry_run"
                    err = "Simulated test dry-run" if force_dry_run else "Dry-run mode active (or Page Access Token missing)"
                    record_auto_dm(
                        comment_id=comment_id,
                        user_id=user_id,
                        username=username,
                        media_id=media_id,
                        comment_text=comment_text,
                        dm_text=dm_text,
                        status=status,
                        error_message=err,
                    )
                    log_msg = f"[DRY RUN] Auto-DM matched '{config.fixed_keyword}' from @{username or user_id} on Reel {media_id}. Would send DM."
                    add_log("INFO", log_msg)
                    results.append({"comment_id": comment_id, "username": username, "status": "dry_run"})
                    continue

                # 4. Live Meta Graph API Dispatch (uses comment_id Private Reply API)
                success, err_msg = await self.send_meta_dm(user_id, dm_text, comment_id=comment_id)
                if success:
                    record_auto_dm(
                        comment_id=comment_id,
                        user_id=user_id,
                        username=username,
                        media_id=media_id,
                        comment_text=comment_text,
                        dm_text=dm_text,
                        status="sent",
                    )
                    add_log("SUCCESS", f"✅ Sent official Auto-DM to @{username or user_id} for keyword '{config.fixed_keyword}'!")
                    results.append({"comment_id": comment_id, "username": username, "status": "sent"})

                    # Send public comment reply to boost algorithm
                    if config.public_reply_enabled:
                        await self.send_public_reply(comment_id)
                else:
                    is_ineligible = err_msg and ("invalid for a private reply" in err_msg.lower() or "(#100)" in err_msg)
                    db_status = "not_eligible" if is_ineligible else "failed"
                    log_lvl = "WARN" if is_ineligible else "ERROR"
                    record_auto_dm(
                        comment_id=comment_id,
                        user_id=user_id,
                        username=username,
                        media_id=media_id,
                        comment_text=comment_text,
                        dm_text=dm_text,
                        status=db_status,
                        error_message=err_msg,
                    )
                    add_log(log_lvl, f"{'⚠️ Comment not eligible for private reply' if is_ineligible else '❌ Failed to dispatch Meta DM'} for @{username or user_id}: {err_msg}")
                    results.append({"comment_id": comment_id, "username": username, "status": db_status, "error": err_msg})

        return {
            "processed": processed_count,
            "matched": matched_count,
            "results": results,
            "keyword": config.fixed_keyword,
        }

    async def test_simulate(self, comment_text: str, username: str = "test_user") -> Dict[str, Any]:
        """Simulates a test comment to verify keyword matching and DM generation."""
        import time
        sim_id = f"sim_comment_{int(time.time())}"
        mock_payload = {
            "entry": [
                {
                    "changes": [
                        {
                            "field": "comments",
                            "value": {
                                "id": sim_id,
                                "text": comment_text,
                                "from": {"id": "sim_user_9999", "username": username},
                                "media": {"id": "sim_reel_8888", "media_product_type": "REELS"},
                            },
                        }
                    ]
                }
            ]
        }
        return await self.process_payload(mock_payload, force_dry_run=True)


webhook_handler = InstagramWebhookHandler()
