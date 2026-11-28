"""
Interactive Telegram Outreach Account Authentication Helper
==========================================================
Authenticates the dedicated DM outreach session (`tg_outreach_session.session`),
isolating DM outreach from the scraper session to avoid SQLite locks and allow
using a secondary outreach account safely.
"""

import os
import sys
import asyncio
from telethon import TelegramClient
from telegram_engine import patch_telethon
from telegram_engine.config import (
    TELEGRAM_API_ID,
    TELEGRAM_API_HASH,
    TELEGRAM_PHONE,
    OUTREACH_SESSION_FILE,
)

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


async def main():
    print("=" * 65)
    print("✈️  TELEGRAM OUTREACH SESSION AUTHENTICATION")
    print("=" * 65)
    print("Tip: You can log in with a secondary Telegram account here")
    print("so your primary personal account stays 100% isolated.\n")

    api_id = TELEGRAM_API_ID
    api_hash = TELEGRAM_API_HASH

    if not api_id or not api_hash:
        api_id = input("Enter your Telegram API ID: ").strip()
        api_hash = input("Enter your Telegram API Hash: ").strip()

    default_phone = TELEGRAM_PHONE or ""
    prompt_msg = f"Enter phone number [{default_phone}] (press Enter to use same account): " if default_phone else "Enter the outreach Telegram phone number (e.g. +91... or +1...): "
    phone = input(prompt_msg).strip() or default_phone
    print(f"\nConnecting using isolated outreach session '{OUTREACH_SESSION_FILE}'...")
    client = TelegramClient(OUTREACH_SESSION_FILE, int(api_id), str(api_hash))

    await client.start(phone=lambda: phone)
    me = await client.get_me()
    print(f"\n✅ Outreach session authenticated as: {me.first_name} (@{me.username or 'no_username'})")
    print("You can now close this window and start Telegram DM Outreach from the Dashboard.")
    await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())

