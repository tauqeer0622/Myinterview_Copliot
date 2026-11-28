"""
Interactive Telegram Authentication Helper
==========================================
Run this script to authenticate your Telegram account once via official MTProto API.
Once authenticated, the session is preserved locally in `tg_session.session`
and future background scraping will run automatically without prompting!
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
    SESSION_FILE,
)

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


async def main():
    print("=" * 65)
    print("✈️  TELEGRAM MTPROTO ACCOUNT AUTHENTICATION")
    print("=" * 65)

    api_id = TELEGRAM_API_ID
    api_hash = TELEGRAM_API_HASH
    phone = TELEGRAM_PHONE

    if not api_id or not api_hash:
        print("\nMissing API ID or API Hash in .env file.")
        print("Obtain them free from: https://my.telegram.org -> API development tools\n")
        api_id = input("Enter your Telegram API ID: ").strip()
        api_hash = input("Enter your Telegram API Hash: ").strip()

    if not phone:
        phone = input("Enter your phone number (with country code, e.g. +1... or +91...): ").strip()

    print(f"\nConnecting to Telegram gateway using session '{SESSION_FILE}'...")
    client = TelegramClient(SESSION_FILE, int(api_id), str(api_hash))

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

    await client.start(phone=phone, password=prompt_2fa_password)

    me = await client.get_me()
    print("\n" + "=" * 65)
    print("✅ AUTHENTICATION SUCCESSFUL!")
    print(f"Logged in as: {me.first_name} {me.last_name or ''} (@{getattr(me, 'username', 'N/A')})")
    print(f"User ID: {me.id} | Phone: {getattr(me, 'phone', 'N/A')}")
    print(f"Session stored at: {SESSION_FILE}.session")
    print("=" * 65 + "\n")

    await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())

