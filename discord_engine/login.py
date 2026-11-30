import os
import asyncio
from .browser_controller import DiscordBrowserController

async def main():
    profile_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "discord_engine", "browser_data")
    print("=" * 60)
    print("  Discord Persistent Login Helper")
    print("  This opens a real browser for you to log into Discord.")
    print("  Once logged in, cookies & credentials stay saved in:")
    print(f"  {profile_dir}")
    print("=" * 60)
    
    controller = DiscordBrowserController()
    await controller.open_login_browser()
    
    print("\nPress Ctrl+C in this terminal when you have finished logging in.")
    try:
        while True:
            await asyncio.sleep(2)
            if await controller.is_logged_in():
                print(">> Detected active Discord login! You can close this window now.")
                break
    except KeyboardInterrupt:
        pass
    finally:
        await controller.stop()
        print("Login helper finished.")

if __name__ == "__main__":
    asyncio.run(main())

