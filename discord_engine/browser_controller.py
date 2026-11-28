import os
import re
import asyncio
import logging
from typing import List, Dict, Any, Optional
from playwright.async_api import async_playwright, Page, BrowserContext

from .config import get_discord_config, DiscordConfig
from .database import save_lead, record_channel_scan, log_activity

logger = logging.getLogger("discord_engine.browser")

USER_DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "browser_data", "discord_profile")

class DiscordBrowserController:
    def __init__(self, config: Optional[DiscordConfig] = None):
        self.config = config or get_discord_config()
        self.playwright = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
        self._lock = asyncio.Lock()

    async def start(self, headless: Optional[bool] = None):
        async with self._lock:
            if self.context:
                return
            
            is_headless = headless if headless is not None else self.config.headless
            os.makedirs(USER_DATA_DIR, exist_ok=True)
            
            self.playwright = await async_playwright().start()
            self.context = await self.playwright.chromium.launch_persistent_context(
                user_data_dir=USER_DATA_DIR,
                headless=is_headless,
                viewport={"width": 1280, "height": 800},
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                    "--disable-infobars"
                ]
            )
            self.page = self.context.pages[0] if self.context.pages else await self.context.new_page()
            log_activity("INFO", f"Discord browser controller started (headless={is_headless})")

    async def stop(self):
        async with self._lock:
            if self.context:
                await self.context.close()
                self.context = None
                self.page = None
            if self.playwright:
                await self.playwright.stop()
                self.playwright = None
            log_activity("INFO", "Discord browser controller closed.")

    async def open_login_browser(self):
        """Open visible browser window allowing user to log into their Discord account."""
        await self.start(headless=False)
        await self.page.goto("https://discord.com/app", timeout=60000)
        log_activity("INFO", "Opened visible Discord login window. Please authenticate in Chrome.")
        print("\n" + "="*60)
        print("  DISCORD LOGIN WINDOW OPENED")
        print("  Log in with your credentials or QR code in the browser window.")
        print("  Session will be stored permanently in browser_data/discord_profile")
        print("="*60 + "\n")

    async def is_logged_in(self) -> bool:
        if not self.page:
            return False
        try:
            # If logged in, discord URL contains /channels/ or sidebar tree exists
            current_url = self.page.url
            if "/channels/" in current_url:
                return True
            server_list = await self.page.query_selector('nav[aria-label="Servers sidebar"], [aria-label="Direct Messages"]')
            return server_list is not None
        except Exception:
            return False

    def classify_intent(self, text: str) -> str:
        """Classify message text into intent categories."""
        lower = text.lower()
        for intent, keywords in self.config.intent_keywords.items():
            if any(k in lower for k in keywords):
                return intent
        return "general"

    async def scrape_channel(self, server_name: str, channel_name: str) -> Dict[str, Any]:
        """Navigate to specific server and channel, extract recent messages and classify leads."""
        if not self.page:
            await self.start()

        log_activity("INFO", f"Navigating to {server_name} -> #{channel_name}")
        leads_found = 0
        messages_scraped = 0

        try:
            if "/channels/" not in self.page.url:
                await self.page.goto("https://discord.com/app", timeout=60000)
                await asyncio.sleep(3.0)

            # Check if login is needed
            if not await self.is_logged_in():
                log_activity("WARNING", "Discord not logged in. Run 'login_discord.bat' first.")
                return {"success": False, "error": "Not logged in to Discord"}

            # Dismiss potential modal / banner
            await self.page.keyboard.press("Escape")
            await asyncio.sleep(0.5)

            # 1. Click Server in Left Sidebar
            server_locator = self.page.get_by_role("treeitem", name=re.compile(server_name, re.IGNORECASE)).first
            if await server_locator.count() > 0:
                await server_locator.click(timeout=8000)
                await asyncio.sleep(2.0)
            else:
                log_activity("WARNING", f"Server '{server_name}' not found in user sidebar. Make sure account has joined it.")
                return {"success": False, "error": f"Server '{server_name}' not found"}

            # 2. Click Target Channel
            channel_locator = self.page.get_by_role("link", name=re.compile(channel_name, re.IGNORECASE)).first
            if await channel_locator.count() > 0:
                await channel_locator.click(timeout=8000)
                await asyncio.sleep(3.0)
            else:
                log_activity("WARNING", f"Channel '#{channel_name}' not found in '{server_name}'.")
                return {"success": False, "error": f"Channel '#{channel_name}' not found"}

            # 3. Smooth scroll up to reveal prior discussion messages
            for _ in range(4):
                await self.page.mouse.wheel(0, -900)
                await asyncio.sleep(1.2)

            # 4. Extract message elements
            message_els = await self.page.query_selector_all('li[id^="chat-messages-"]')
            limit = min(len(message_els), self.config.max_messages_per_channel)
            target_slice = message_els[-limit:] if message_els else []

            for msg in target_slice:
                try:
                    # Author
                    author_el = await msg.query_selector('span[class*="username"], span[id^="message-username-"]')
                    author_name = (await author_el.inner_text()).strip() if author_el else "Unknown"

                    # Content
                    content_el = await msg.query_selector('div[id^="message-content-"]')
                    content = (await content_el.inner_text()).strip() if content_el else ""

                    if not content or len(content) < 5:
                        continue

                    messages_scraped += 1

                    # Extract any links
                    link_nodes = await msg.query_selector_all('a[href]')
                    extracted_links = []
                    for lk in link_nodes:
                        href = await lk.get_attribute("href")
                        if href and href.startswith("http") and "discord" not in href:
                            extracted_links.append(href)

                    # Intent classification
                    intent = self.classify_intent(content)
                    
                    # Save to DB
                    saved = save_lead(
                        username=author_name,
                        display_name=author_name,
                        server_name=server_name,
                        channel_name=channel_name,
                        content=content,
                        intent_tag=intent,
                        links=extracted_links
                    )
                    if saved:
                        leads_found += 1
                except Exception as inner_e:
                    continue

            record_channel_scan(server_name, channel_name, messages_scraped, leads_found)
            log_activity("INFO", f"Scraped #{channel_name} on {server_name}: {messages_scraped} msgs, {leads_found} new leads saved.")
            return {
                "success": True,
                "server": server_name,
                "channel": channel_name,
                "messages_scraped": messages_scraped,
                "leads_found": leads_found
            }

        except Exception as e:
            logger.error(f"Error scraping {server_name}/#{channel_name}: {e}")
            log_activity("ERROR", f"Failed scraping {server_name}/#{channel_name}: {str(e)}")
            return {"success": False, "error": str(e)}

