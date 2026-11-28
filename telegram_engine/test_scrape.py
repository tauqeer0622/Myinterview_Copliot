"""
Quick CLI Test Runner for Telegram Harvester
=============================================
Usage:
  python -m telegram_engine.test_scrape --target leetcode_daily --limit 100
"""

import sys
import argparse
import asyncio
from telegram_engine.scraper import get_telegram_client, scrape_target
from telegram_engine.config import TELEGRAM_PHONE


async def run_test(target: str, limit: int):
    print("=" * 65)
    print(f"✈️  TEST SCRAPING TELEGRAM TARGET: {target} (Limit: {limit})")
    print("=" * 65)

    client = get_telegram_client()

    async def prompt_2fa_password():
        import getpass
        try:
            from telethon.tl.functions.account import GetPasswordRequest
            pwd_settings = await client(GetPasswordRequest())
            hint = getattr(pwd_settings, "hint", None)
            if hint:
                print(f"\n💡 Telegram Password Hint: '{hint}'")
        except Exception:
            pass
        return getpass.getpass("Enter your Telegram 2FA Cloud Password: ")

    await client.start(phone=TELEGRAM_PHONE, password=prompt_2fa_password)

    users = await scrape_target(client, target, max_members=limit)

    print("\n" + "=" * 65)
    print(f"📊 SUMMARY: Scraped {len(users)} users successfully.")
    print("Sample leads:")
    for u in users[:5]:
        print(f"  • {u.get('username') or u.get('user_id')} - {u.get('first_name')} {u.get('last_name')} | Tag: {u.get('intent_tags')}")
    print("=" * 65)

    await client.disconnect()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Test Telegram Scraper")
    parser.add_argument("--target", "-t", type=str, default="leetcode_daily", help="Telegram username or link")
    parser.add_argument("--limit", "-l", type=int, default=50, help="Max members to scrape")
    args = parser.parse_args()

    asyncio.run(run_test(args.target, args.limit))

