"""
Telegram Channel & Group Member Harvester for Tech & Coding Leads
===================================================================
High-speed, safe Telegram member discovery tool.
Supports:
  - Public & private supergroups / chat groups (full participant scrape)
  - Broadcast channels (scrapes linked discussion group & active commenters)
  - Automatic Admin & Moderator exclusion (skips creators, admins, and bot accounts)
  - Intent classification (mock interview, resume review, OA help, job hunting, LeetCode)
  - Safe cursor pacing & FloodWait auto-recovery
  - Local SQLite storage + CSV export
"""

import os
import re
import csv
import sys
import asyncio
import logging
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from telethon import TelegramClient
from telethon.errors import FloodWaitError
from telegram_engine import patch_telethon
from telethon.tl.functions.channels import GetFullChannelRequest
from telethon.tl.types import (
    Channel,
    Chat,
    PeerUser,
    ChannelParticipantAdmin,
    ChannelParticipantCreator,
)

from telegram_engine.config import (
    TELEGRAM_API_ID,
    TELEGRAM_API_HASH,
    TELEGRAM_PHONE,
    SESSION_FILE,
    CSV_PATH,
    TARGETS_FILE,
    INTENT_KEYWORDS,
    MAX_MEMBERS_PER_CHANNEL,
    MAX_POSTS_TO_SCAN,
    PACING_SLEEP,
)
from telegram_engine.database import (
    init_db,
    upsert_users_batch,
    update_channel_status,
    log_message,
)

logger = logging.getLogger("telegram_engine.scraper")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)

ADMIN_TITLE_REGEX = re.compile(
    r"\b(admin|administrator|mod|moderator|owner|co-owner|founder|co-founder|staff|lead|core\s*team|community\s*manager|management|manager|officer|head|support|bot)\b",
    re.IGNORECASE,
)


def classify_text_intent(text: str) -> str:
    """Classify message text into high-value conversion intent tags."""
    if not text:
        return ""
    text_lower = text.lower()
    matched = []
    for tag, keywords in INTENT_KEYWORDS.items():
        if any(kw in text_lower for kw in keywords):
            matched.append(tag)
    return ",".join(matched)


def flush_users_to_storage(users_batch: List[Dict[str, Any]], output_csv: str) -> int:
    """Commit a batch of users directly to SQLite and append to CSV in real time."""
    if not users_batch:
        return 0
    saved = upsert_users_batch(users_batch)
    try:
        file_exists = os.path.isfile(output_csv)
        with open(output_csv, mode="a" if file_exists else "w", newline="", encoding="utf-8") as f:
            fieldnames = ["user_id", "username", "first_name", "last_name", "phone", "source_channel", "intent_tags", "last_message", "scraped_at"]
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            if not file_exists:
                writer.writeheader()
            for u in users_batch:
                writer.writerow(u)
    except Exception as exc:
        logger.debug("CSV write note: %s", exc)
    return saved


def is_admin_participant(participant, user=None) -> bool:
    """Check if participant holds an admin role or staff rank."""
    if isinstance(participant, (ChannelParticipantCreator, ChannelParticipantAdmin)):
        return True

    if getattr(participant, "admin_rights", None) is not None:
        return True

    rank = getattr(participant, "rank", "") or ""
    if rank and ADMIN_TITLE_REGEX.search(rank):
        return True

    if user:
        username = getattr(user, "username", "") or ""
        first_name = getattr(user, "first_name", "") or ""
        if ADMIN_TITLE_REGEX.search(username) or ADMIN_TITLE_REGEX.search(first_name):
            return True

    return False


def get_telegram_client(session_path: str = SESSION_FILE) -> TelegramClient:
    """Initialize Telethon TelegramClient using configured credentials."""
    api_id = TELEGRAM_API_ID
    api_hash = TELEGRAM_API_HASH

    if not api_id or not api_hash:
        raise ValueError(
            "TELEGRAM_API_ID and TELEGRAM_API_HASH are missing from .env! "
            "Please add them or run login_telegram.bat"
        )

    return TelegramClient(session_path, int(api_id), str(api_hash))


async def scrape_target(
    client: TelegramClient,
    target: Any,
    output_csv: str = CSV_PATH,
    max_members: int = MAX_MEMBERS_PER_CHANNEL,
) -> List[Dict[str, Any]]:
    """
    Scrapes members from a Telegram group or channel while strictly filtering out admins and bots.
    Accepts either a string URL/username or an already resolved Telethon Entity.
    Stores into both SQLite and CSV.
    """
    if hasattr(target, "id") and hasattr(target, "title"):
        entity = target
        title = getattr(entity, "title", str(entity.id))
        clean_target = getattr(entity, "username", None) or str(entity.id)
    else:
        target_str = str(target).strip()
        clean_target = (
            target_str
            .replace("https://t.me/", "")
            .replace("http://t.me/", "")
            .replace("t.me/", "")
        )
        if not clean_target:
            return []

        msg = f"Resolving target: {clean_target} ..."
        logger.info("🔍 %s", msg)
        log_message("INFO", msg)

        try:
            entity = await client.get_entity(clean_target)
        except Exception as exc:
            err_msg = f"Could not access target '{target}': {exc}"
            logger.error("❌ %s", err_msg)
            log_message("ERROR", err_msg)
            return []

        title = getattr(entity, "title", clean_target)
    entity_id = str(entity.id)
    is_broadcast = getattr(entity, "broadcast", False)
    entity_type = "Broadcast Channel" if is_broadcast else "Supergroup / Group"

    conn_msg = f"Connected to '{title}' (Type: {entity_type})"
    logger.info("✅ %s", conn_msg)
    log_message("INFO", conn_msg)

    users_scraped: List[Dict[str, Any]] = []
    batch_buffer: List[Dict[str, Any]] = []
    skipped_admins = 0
    skipped_bots = 0

    # Mark as in_progress in database checkpoint
    update_channel_status(entity_id, title, clean_target, entity_type, 0, "in_progress")

    # =========================================================================
    # CASE A: Supergroup / Chat Group (Full Direct Participant Scrape)
    # =========================================================================
    if not is_broadcast:
        logger.info("⚡ Scraping participant roster from supergroup...")
        try:
            async for participant in client.iter_participants(entity):
                if max_members and max_members > 0 and len(users_scraped) >= max_members:
                    break

                user = getattr(participant, "user", None) or participant
                if getattr(user, "bot", False):
                    skipped_bots += 1
                    continue
                if getattr(user, "is_self", False):
                    continue
                if is_admin_participant(participant, user):
                    skipped_admins += 1
                    continue

                user_id = str(user.id)
                username = f"@{user.username}" if user.username else ""
                first_name = getattr(user, "first_name", "") or ""
                last_name = getattr(user, "last_name", "") or ""
                phone = getattr(user, "phone", "") or ""

                record = {
                    "user_id": user_id,
                    "username": username,
                    "first_name": first_name,
                    "last_name": last_name,
                    "phone": phone,
                    "source_channel": title,
                    "intent_tags": "community_member",
                    "last_message": "",
                    "scraped_at": datetime.now(timezone.utc).isoformat(),
                }
                users_scraped.append(record)
                batch_buffer.append(record)

                if len(batch_buffer) >= 200:
                    flush_users_to_storage(batch_buffer, output_csv)
                    batch_buffer.clear()
                    update_channel_status(entity_id, title, clean_target, entity_type, len(users_scraped), "in_progress")
                    logger.info("  ↳ Gathered & saved %d members so far (%d admins filtered)...", len(users_scraped), skipped_admins)
                    await asyncio.sleep(PACING_SLEEP)

        except FloodWaitError as fwe:
            wait_msg = f"Telegram rate limit hit. Sleeping {fwe.seconds + 2}s..."
            logger.warning("⏳ %s", wait_msg)
            log_message("WARNING", wait_msg)
            await asyncio.sleep(fwe.seconds + 2)
        except Exception as exc:
            logger.error("Error fetching participants: %s", exc)

    # =========================================================================
    # CASE B: Broadcast Channel (Inspect Linked Discussion Group & Recent Comments)
    # =========================================================================
    else:
        logger.info("📢 Target is a Broadcast Channel. Querying linked discussion group...")
        linked_chat = None
        try:
            full_channel = await client(GetFullChannelRequest(entity))
            linked_chat_id = full_channel.full_chat.linked_chat_id
            if linked_chat_id:
                linked_chat = await client.get_entity(linked_chat_id)
                logger.info("🔗 Found linked Discussion Group: '%s'", getattr(linked_chat, "title", linked_chat_id))
        except Exception as exc:
            logger.debug("No linked discussion group: %s", exc)

        # Scrape discussion group participants
        if linked_chat:
            logger.info("⚡ Scraping members from linked discussion group...")
            try:
                async for participant in client.iter_participants(linked_chat):
                    if max_members and max_members > 0 and len(users_scraped) >= max_members:
                        break
                    user = getattr(participant, "user", None) or participant
                    if getattr(user, "bot", False) or getattr(user, "is_self", False):
                        continue
                    if is_admin_participant(participant, user):
                        skipped_admins += 1
                        continue

                    record = {
                        "user_id": str(user.id),
                        "username": f"@{user.username}" if user.username else "",
                        "first_name": getattr(user, "first_name", "") or "",
                        "last_name": getattr(user, "last_name", "") or "",
                        "phone": getattr(user, "phone", "") or "",
                        "source_channel": title,
                        "intent_tags": "discussion_group_member",
                        "last_message": "",
                        "scraped_at": datetime.now(timezone.utc).isoformat(),
                    }
                    users_scraped.append(record)
                    batch_buffer.append(record)

                    if len(batch_buffer) >= 200:
                        flush_users_to_storage(batch_buffer, output_csv)
                        batch_buffer.clear()
                        update_channel_status(entity_id, title, clean_target, entity_type, len(users_scraped), "in_progress")
                        await asyncio.sleep(PACING_SLEEP)
            except Exception as exc:
                logger.warning("Could not scrape linked chat participants: %s", exc)

        # Scrape active commenters from recent 200 posts
        logger.info("💬 Scraping active commenters from recent channel broadcasts...")
        seen_ids = {u["user_id"] for u in users_scraped}
        try:
            async for msg in client.iter_messages(entity, limit=min(MAX_POSTS_TO_SCAN, 300)):
                from_id = getattr(msg, "from_id", None)
                if not from_id or not isinstance(from_id, PeerUser):
                    continue

                sender_id = str(from_id.user_id)
                if sender_id in seen_ids:
                    continue

                sender = getattr(msg, "sender", None)
                if not sender:
                    try:
                        sender = await msg.get_sender()
                    except Exception:
                        sender = None

                if not sender or getattr(sender, "bot", False) or getattr(sender, "is_self", False):
                    continue

                if is_admin_participant(None, sender):
                    skipped_admins += 1
                    continue

                text_content = getattr(msg, "text", "") or ""
                intent = classify_text_intent(text_content)
                if not intent:
                    intent = "active_commenter"

                seen_ids.add(sender_id)
                record = {
                    "user_id": sender_id,
                    "username": f"@{sender.username}" if getattr(sender, 'username', None) else "",
                    "first_name": getattr(sender, "first_name", "") or "",
                    "last_name": getattr(sender, "last_name", "") or "",
                    "phone": getattr(sender, "phone", "") or "",
                    "source_channel": title,
                    "intent_tags": intent,
                    "last_message": text_content[:200],
                    "scraped_at": datetime.now(timezone.utc).isoformat(),
                }
                users_scraped.append(record)
                batch_buffer.append(record)

                if len(batch_buffer) >= 200:
                    flush_users_to_storage(batch_buffer, output_csv)
                    batch_buffer.clear()
                    update_channel_status(entity_id, title, clean_target, entity_type, len(users_scraped), "in_progress")
        except Exception as exc:
            logger.warning("Error fetching comments: %s", exc)

    # Flush any remaining in buffer
    if batch_buffer:
        flush_users_to_storage(batch_buffer, output_csv)
        batch_buffer.clear()

    logger.info("🎉 Scraping complete for '%s'!", title)
    logger.info("   • Valid Members: %d | Admins Excluded: %d | Bots Excluded: %d", len(users_scraped), skipped_admins, skipped_bots)

    final_status = "completed" if users_scraped else "completed_empty"
    update_channel_status(entity_id, title, clean_target, entity_type, len(users_scraped), final_status)
    db_msg = f"Saved {len(users_scraped)} users from '{title}' to SQLite & CSV (Status: {final_status})"
    logger.info("💾 %s", db_msg)
    log_message("INFO", db_msg)
    return users_scraped


async def get_joined_dialogs(client: TelegramClient) -> List[Any]:
    """Retrieve all groups and channels the logged in account is a member of."""
    dialogs = []
    logger.info("Scanning joined groups & channels...")
    async for d in client.iter_dialogs():
        if d.is_group or d.is_channel:
            dialogs.append(d)
    return dialogs


async def main():
    import argparse
    parser = argparse.ArgumentParser(description="Telegram Member & Lead Harvester")
    parser.add_argument("--auto", "-a", action="store_true", help="Auto-scrape ALL groups and channels your account has joined")
    parser.add_argument("--targets", "-t", type=str, help="Comma-separated Telegram usernames or links")
    parser.add_argument("--limit", "-l", type=int, default=MAX_MEMBERS_PER_CHANNEL, help="Max members per target (default: 10000)")
    parser.add_argument("--delay", "-d", type=float, default=2.5, help="Delay in seconds between targets (default: 2.5s)")
    args = parser.parse_args()

    print("=" * 65)
    print("✈️  TELEGRAM COMMUNITY MEMBER & LEAD HARVESTER")
    print("=" * 65)

    client = get_telegram_client()
    print(f"Connecting to Telegram gateway (Phone: {TELEGRAM_PHONE or 'prompting'})...")

    async def prompt_2fa_password():
        import getpass
        try:
            from telethon.tl.functions.account import GetPasswordRequest
            pwd_settings = await client(GetPasswordRequest())
            hint = getattr(pwd_settings, "hint", None)
            if hint:
                print(f"\n💡 Telegram Password Hint from your account: '{hint}'")
        except Exception:
            pass

        print("\n" + "=" * 65)
        print("🔒 TELEGRAM TWO-STEP VERIFICATION (2FA CLOUD PASSWORD)")
        print("=" * 65)
        print("This is the Cloud Password enabled on your Telegram account.")
        print("If you don't know or forgot this password:")
        print("  1. Open Telegram on your phone (where you are logged in).")
        print("  2. Go to: Settings -> Privacy and Security -> Two-Step Verification")
        print("  3. You can view your hint, change the password, or tap 'Turn Off'!")
        print("=" * 65)
        return getpass.getpass("Enter your Telegram 2FA Cloud Password: ")

    await client.start(phone=TELEGRAM_PHONE, password=prompt_2fa_password)
    me = await client.get_me()
    print(f"✅ Authenticated as: {me.first_name} {me.last_name or ''} (@{getattr(me, 'username', 'N/A')})")

    targets = []

    if args.targets:
        targets = [t.strip() for t in args.targets.split(",") if t.strip()]

    elif args.auto:
        dialogs = await get_joined_dialogs(client)
        targets = [d.entity for d in dialogs]
        print(f"\n⚡ Auto-Mode: Found {len(targets)} joined communities in your Telegram account!")

    else:
        print("\n" + "=" * 65)
        print("🎯 CHOOSE SCRAPING MODE:")
        print("=" * 65)
        print("1. [Auto-Scrape ALL Joined Channels & Groups] (From your Telegram account)")
        print("2. [Scrape All 50 Target Communities] (From telegram_engine/targets.txt)")
        print("3. [Maximum 1,000,000+ Scale Mode] (Joined Communities + All 50 Targets)")
        print("4. [Enter Specific Channel or Group Links]")
        print("=" * 65)
        choice = input("Enter your choice (1, 2, 3, or 4 - default: 3): ").strip() or "3"

        if choice == "1":
            dialogs = await get_joined_dialogs(client)
            if not dialogs:
                print("❌ No joined groups or channels found in this account.")
                await client.disconnect()
                return

            print(f"\n✅ Found {len(dialogs)} joined groups/channels in your Telegram account:")
            for idx, d in enumerate(dialogs, 1):
                chat_type = "Broadcast Channel" if getattr(d.entity, "broadcast", False) else "Group"
                print(f"  {idx:2d}. {d.title} ({chat_type})")

            confirm = input(f"\nScrape all {len(dialogs)} communities? (Y/n): ").strip().lower()
            if confirm == "n":
                indexes = input("Enter comma-separated numbers to scrape (e.g. 1, 3, 5): ").strip()
                chosen_idx = [int(i.strip()) - 1 for i in indexes.split(",") if i.strip().isdigit()]
                targets = [dialogs[i].entity for i in chosen_idx if 0 <= i < len(dialogs)]
            else:
                targets = [d.entity for d in dialogs]

        elif choice == "2":
            if os.path.isfile(TARGETS_FILE):
                with open(TARGETS_FILE, "r", encoding="utf-8") as f:
                    targets = [line.strip() for line in f if line.strip() and not line.strip().startswith("#")]
                print(f"📄 Loaded {len(targets)} targets from {TARGETS_FILE}")
            else:
                print(f"❌ Targets file not found: {TARGETS_FILE}")

        elif choice == "3":
            dialogs = await get_joined_dialogs(client)
            targets = [d.entity for d in dialogs]
            if os.path.isfile(TARGETS_FILE):
                with open(TARGETS_FILE, "r", encoding="utf-8") as f:
                    file_targets = [line.strip() for line in f if line.strip() and not line.strip().startswith("#")]
                seen_unames = {getattr(d.entity, 'username', '').lower() for d in dialogs if getattr(d.entity, 'username', '')}
                for ft in file_targets:
                    clean = ft.replace('https://t.me/', '').replace('http://t.me/', '').replace('t.me/', '').lower()
                    if clean not in seen_unames:
                        targets.append(ft)
            print(f"🚀 Combined Scale Mode: Loaded {len(targets)} communities total!")

        else:
            raw_input = input("\nEnter Telegram links or usernames (comma-separated): ").strip()
            targets = [t.strip() for t in raw_input.split(",") if t.strip()]

    if not targets:
        print("No targets selected. Exiting.")
        await client.disconnect()
        return

    print(f"\n🚀 Beginning harvest of {len(targets)} communities...")
    total_harvested = 0

    for idx, target in enumerate(targets, 1):
        target_display = target if isinstance(target, str) else getattr(target, "title", str(target))
        print(f"\n[{idx}/{len(targets)}] Scraping: {target_display}")
        try:
            target_arg = target if isinstance(target, str) else getattr(target, "username", None) or target.id
            scraped = await scrape_target(client, str(target_arg), max_members=args.limit)
            total_harvested += len(scraped)
        except Exception as exc:
            logger.error("Failed to scrape '%s': %s", target_display, exc)

        if idx < len(targets):
            await asyncio.sleep(args.delay)

    print("\n" + "=" * 65)
    print("🎉 HARVEST COMPLETE!")
    print(f"   • Communities Processed: {len(targets)}")
    print(f"   • Total Leads Gathered:   {total_harvested}")
    print(f"   • Local SQLite Database:  telegram_engine/telegram_data.db")
    print(f"   • Exported CSV File:      telegram_engine/scraped_telegram_users.csv")
    print("=" * 65 + "\n")

    await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())

