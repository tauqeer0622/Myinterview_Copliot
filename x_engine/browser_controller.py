import os
import re
import time
import random
import urllib
import urllib.parse
import subprocess
import threading
from typing import Optional, List, Dict, Any
from playwright.sync_api import sync_playwright

from .config import config
from .database import add_log, add_restricted_user


class XBrowserController:
    """
    Playwright-powered stealth browser controller for X (Twitter).
    Features persistent sessions, GraphQL CreateTweet interception,
    humanized dwell & typing emulation, and Quality Filter avoidance.
    """

    def __init__(self):
        self._playwright = None
        self.browser = None
        self.context = None
        self.page = None
        self.is_running = False
        self._thread_id = None
        self._lock = threading.RLock()

    @classmethod
    def _cleanup_profile_locks(cls, data_dir: str):
        if not os.path.exists(data_dir):
            return

        if os.name == "nt":
            escaped_dir = os.path.abspath(data_dir).replace('/', '\\').replace("'", "''")
            ps_script = (
                f"$target = '{escaped_dir}';\n"
                f"Get-CimInstance Win32_Process | Where-Object {{\n"
                f"    ($_.Name -match '^chrom(e|ium)\\.exe$') -and ($_.CommandLine -like ('*' + $target + '*'))\n"
                f"}} | ForEach-Object {{\n"
                f"    try {{ Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }} catch {{}}\n"
                f"}}"
            )
            try:
                subprocess.run(
                    ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
                    capture_output=True,
                    timeout=8,
                    creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
                )
            except Exception:
                pass

        lock_files = ["lockfile", "SingletonLock", "SingletonCookie", "SingletonSocket"]
        dirs_to_check = [data_dir, os.path.join(data_dir, "Default")]
        for d in dirs_to_check:
            if not os.path.exists(d):
                continue
            for lock_name in lock_files:
                lock_path = os.path.join(d, lock_name)
                if os.path.exists(lock_path):
                    for _ in range(3):
                        try:
                            os.remove(lock_path)
                            break
                        except Exception:
                            time.sleep(0.2)

    def is_alive(self) -> bool:
        if not self.is_running or not self.context or not self.page:
            return False
        if self._thread_id != threading.get_ident():
            return False
        try:
            return not self.page.is_closed()
        except Exception:
            return False

    def ensure_active(self, headless: Optional[bool] = None) -> bool:
        with self._lock:
            if not self.is_alive():
                self.stop()
                return self.start(headless=headless)
            return True

    def start(self, headless: Optional[bool] = None) -> bool:
        with self._lock:
            if self.is_alive():
                return True

            use_headless = config.headless if headless is None else headless
            data_dir = config.browser_data_dir
            if not os.path.isabs(data_dir):
                data_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), data_dir)
            os.makedirs(data_dir, exist_ok=True)

            self._cleanup_profile_locks(data_dir)

            try:
                self._playwright = sync_playwright().start()

                chrome_candidates = [
                    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
                    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                ]
                chrome_path = next((p for p in chrome_candidates if os.path.exists(p)), None)

                launch_args = [
                    "--disable-blink-features=AutomationControlled",
                    "--no-default-browser-check",
                    "--disable-infobars",
                    "--disable-notifications",
                    "--disable-dev-shm-usage",
                    "--no-sandbox"
                ]

                def _try_launch():
                    kwargs = {
                        "user_data_dir": data_dir,
                        "headless": use_headless,
                        "args": launch_args,
                        "viewport": {"width": 1280, "height": 840},
                        "locale": "en-US",
                        "timezone_id": "America/New_York",
                    }
                    if chrome_path:
                        kwargs["executable_path"] = chrome_path
                    return self._playwright.chromium.launch_persistent_context(**kwargs)

                try:
                    self.context = _try_launch()
                except Exception as ex_launch:
                    if "ProcessSingleton" in str(ex_launch) or "Target page, context or browser has been closed" in str(ex_launch):
                        self._cleanup_profile_locks(data_dir)
                        time.sleep(1.5)
                        self.context = _try_launch()
                    else:
                        raise ex_launch

                self.page = self.context.pages[0] if self.context.pages else self.context.new_page()
                self._thread_id = threading.get_ident()

                # Google Account Isolation Guard: strictly abort any requests to Google/YouTube to protect personal accounts
                try:
                    self.context.route("**/*google*/**", lambda route: route.abort())
                    self.context.route("**/*youtube*/**", lambda route: route.abort())
                except Exception:
                    pass

                self.is_running = True
                add_log("INFO", f"X browser controller launched (headless={use_headless})")
                return True

            except Exception as e:
                add_log("ERROR", f"Failed to start X browser controller: {str(e)[:150]}")
                self.stop()
                return False

    def stop(self):
        with self._lock:
            try:
                if self.context:
                    self.context.close()
            except Exception:
                pass
            try:
                if self._playwright:
                    self._playwright.stop()
            except Exception:
                pass
            self.context = None
            self.page = None
            self._playwright = None
            self.is_running = False
            self._thread_id = None

    def is_logged_in(self) -> bool:
        status = self.check_account_status()
        return status.get("logged_in", False)

    def _dismiss_popups_and_modals(self):
        try:
            for sel in [
                'button[data-testid="app-bar-close"]',
                'div[aria-label*="Close" i][role="button"]',
                'button:has-text("Refuse non-essential cookies")',
                'button:has-text("Accept all cookies")',
                'div[data-testid="SheetDialog"] div[role="button"]'
            ]:
                el = self.page.query_selector(sel)
                if el and el.is_visible():
                    el.click()
                    time.sleep(0.5)
        except Exception:
            pass

    def check_account_status(self) -> Dict[str, Any]:
        if not self.ensure_active():
            return {"logged_in": False, "status": "browser_error", "message": "Browser failed to launch"}
        try:
            # 1. Primary check: auth_token cookie is X's definitive authenticated session token
            cookies = self.context.cookies()
            if any(c.get("name") == "auth_token" and c.get("value") for c in cookies):
                return {"logged_in": True, "status": "active", "message": "Account authenticated"}

            curr_url = (self.page.url or "").lower()
            if "/login" in curr_url or "/i/flow/login" in curr_url:
                return {"logged_in": False, "status": "not_logged_in", "message": "Not logged in"}

            page_text = self.page.inner_text("body").lower()
            if "your account is suspended" in page_text:
                return {"logged_in": False, "status": "suspended", "message": "Account is suspended by X"}
            if any(w in page_text for w in ["confirm your identity", "your account has been locked", "suspicious activity"]):
                return {"logged_in": False, "status": "locked", "message": "Verification challenge required"}

            account_btn = self.page.query_selector('[data-testid="SideNav_AccountSwitcher_Button"], [data-testid="AppTabBar_Profile_Link"]')
            if account_btn and account_btn.is_visible():
                return {"logged_in": True, "status": "active", "message": "Account authenticated"}

            return {"logged_in": False, "status": "not_logged_in", "message": "Not logged in"}
        except Exception as e:
            return {"logged_in": False, "status": "check_error", "message": str(e)}

    @staticmethod
    def _parse_metric_count(text_or_label: str) -> int:
        """Parses metric count string ('', '4', '28', '1.2K', '25 replies') into an integer."""
        if not text_or_label:
            return 0
        clean = text_or_label.lower().replace(",", "").strip()
        m = re.search(r'([\d\.]+)\s*([km])?', clean)
        if not m:
            return 0
        val_str, unit = m.groups()
        try:
            val = float(val_str)
            if unit == 'k':
                val *= 1000
            elif unit == 'm':
                val *= 1000000
            return int(val)
        except Exception:
            return 0

    def search_tweets(self, query: str, max_results: int = 10, retry: bool = True) -> List[Dict[str, Any]]:
        """
        Searches X for the query with anti-spam Quality Filter protection.
        Prioritizes Live tab and original posts (-filter:replies),
        enforcing thread density to guarantee maximum reply visibility.
        """
        if not self.ensure_active():
            return []

        results: List[Dict[str, Any]] = []
        effective_query = query
        if config.filter_out_replies and "-filter:replies" not in query:
            effective_query = f"{query} -filter:replies"

        encoded_query = urllib.parse.quote(effective_query)
        prefer_live = config.search_tab == "live"
        primary_url = f"https://x.com/search?q={encoded_query}&f=live" if prefer_live else f"https://x.com/search?q={encoded_query}"
        fallback_url = f"https://x.com/search?q={encoded_query}" if prefer_live else f"https://x.com/search?q={encoded_query}&f=live"
        primary_tab_name = "Live (Latest)" if prefer_live else "Top"
        fallback_tab_name = "Top" if prefer_live else "Live (Latest)"

        try:
            add_log("INFO", f"Scanning X for: '{effective_query}' on {primary_tab_name} tab (density limit: <={config.max_thread_replies} replies)")
            try:
                self.page.goto(primary_url, timeout=35000, wait_until="domcontentloaded")
            except Exception:
                pass
            time.sleep(random.uniform(2.0, 3.5))
            self._dismiss_popups_and_modals()

            # Dynamic tweet rendering wait & scroll
            try:
                self.page.wait_for_selector('article[data-testid="tweet"]', timeout=8000)
            except Exception:
                pass

            for _ in range(2):
                self.page.mouse.wheel(0, 500)
                time.sleep(1.0)

            articles = self.page.query_selector_all('article[data-testid="tweet"]')

            # Handle 0 tweets: Check for Retry button or Fallback tab
            if not articles:
                self._dismiss_popups_and_modals()
                try:
                    retry_btn = self.page.query_selector('button:has-text("Retry"), [role="button"]:has-text("Retry")')
                    if retry_btn:
                        add_log("INFO", "Found X 'Retry' button (rate limit protection active), waiting 15s...")
                        time.sleep(15.0)
                        retry_btn.click()
                        time.sleep(3.5)
                        articles = self.page.query_selector_all('article[data-testid="tweet"]')
                except Exception:
                    pass

                if not articles:
                    add_log("INFO", f"No fresh low-density Live tweets found for '{query}'. Skipping to avoid crowded Top tab spam.")

            for art in articles:
                if len(results) >= max_results:
                    break
                parsed = self._extract_tweet(art, query)
                if parsed:
                    results.append(parsed)

            add_log("INFO", f"Found {len(results)} high-visibility tweets for '{query}'")
            return results
        except Exception as e:
            err_str = str(e)
            add_log("ERROR", f"Search error for '{query}': {err_str[:120]}")
            if retry and any(k in err_str.lower() for k in ["closed", "crashed", "different thread"]):
                self.stop()
                if self.start():
                    return self.search_tweets(query, max_results=max_results, retry=False)
            return []

    def _extract_tweet(self, element, keyword: str) -> Optional[Dict[str, Any]]:
        try:
            # 1. Skip if empty or reply in a sub-thread
            art_text = element.inner_text().strip()
            if not art_text or len(art_text) < 20:
                return None
            if "replying to @" in art_text.lower():
                return None

            # 2. Extract Tweet permalink & tweet ID early
            url = None
            tweet_id = None
            for link in element.query_selector_all('a[href*="/status/"]'):
                href = link.get_attribute("href") or ""
                if "/status/" in href and not any(skip in href for skip in ["/photo/", "/video/", "/analytics"]):
                    tweet_id = href.split("/status/")[1].split("?")[0].split("/")[0]
                    url = f"https://x.com{href.split('?')[0]}" if href.startswith("/") else href.split("?")[0]
                    break

            if not tweet_id:
                return None

            # 3. Extract Author handle & check restrictions
            author = "candidate"
            user_el = element.query_selector('[data-testid="User-Name"]')
            if user_el:
                user_text = user_el.inner_text()
                for part in user_text.split():
                    if part.startswith("@"):
                        author = part.replace("@", "")
                        break

            # Skip restricted / protected accounts
            from .database import is_user_restricted
            if is_user_restricted(author):
                return None

            # Skip job boards, crypto accounts, medical prep, news bots (trigger Probable Spam if replied to)
            author_lower = author.lower()
            spam_magnet_terms = ["jobs", "jobcorner", "btc", "crypto", "usmle", "hindi", "news", "alert", "portal", "hiringbot", "airdrop"]
            if any(term in author_lower for term in spam_magnet_terms):
                return None

            lock_elem = element.query_selector('svg[data-testid="icon-lock"], [aria-label*="Protected"]')
            if lock_elem:
                add_restricted_user(author, reason="protected_account")
                return None

            # Skip verified orgs / official government accounts
            if config.skip_verified_orgs and user_el:
                org_badge = user_el.query_selector('[aria-label*="Government"], [aria-label*="Official"], [aria-label*="State-affiliated"]')
                if org_badge:
                    return None

            # 4. Check reply button state and count
            rep_count = 0
            rep_btn = element.query_selector('button[data-testid="reply"]')
            if rep_btn:
                is_disabled = (
                    rep_btn.get_attribute("disabled") is not None
                    or rep_btn.get_attribute("aria-disabled") == "true"
                )
                if is_disabled:
                    add_restricted_user(author, reason="replies_restricted_on_feed")
                    return None

                rep_text = rep_btn.inner_text().strip() or rep_btn.get_attribute("aria-label") or ""
                rep_count = self._parse_metric_count(rep_text)

            # Density guardrail: Skip crowded threads to prevent spam fold
            if config.max_thread_replies > 0 and rep_count > config.max_thread_replies:
                add_log("INFO", f"Skipped tweet {tweet_id} by @{author}: {rep_count} replies > limit {config.max_thread_replies}")
                return None

            # 5. Like count virality guardrails
            like_count = 0
            like_btn = element.query_selector('button[data-testid="like"]')
            if like_btn:
                like_text = like_btn.inner_text().strip() or like_btn.get_attribute("aria-label") or ""
                like_count = self._parse_metric_count(like_text)

            if config.max_thread_likes > 0 and like_count > config.max_thread_likes:
                add_log("INFO", f"Skipped tweet by @{author}: {like_count} likes > max {config.max_thread_likes}")
                return None
            if config.min_thread_likes > 0 and like_count < config.min_thread_likes:
                add_log("INFO", f"Skipped tweet by @{author}: {like_count} likes < min {config.min_thread_likes}")
                return None

            # 6. Extract clean tweet text & check negative keywords
            text_elem = element.query_selector('[data-testid="tweetText"]')
            tweet_text = text_elem.inner_text().strip() if text_elem else art_text
            text_lower = tweet_text.lower()

            if any(neg in text_lower for neg in config.negative_keywords):
                return None

            # 7. Career & Interview Context Verification
            career_indicators = [
                "interview", "interviews", "coding", "leetcode", "system design", "algorithms",
                "dsa", "behavioral", "software engineer", "software engineering", "swe",
                "frontend", "backend", "fullstack", "hiring", "recruiter", "job search",
                "resume", "cv", "faang", "offer", "rejection", "mock interview",
                "star method", "career", "tech lead", "developer", "internship",
                "entry level", "new grad", "negotiation", "salary", "tech interview",
                "job hunt", "job offer", "workplace", "layoffs", "promotion"
            ]
            has_career_context = any(
                re.search(rf"\b{re.escape(term)}\b", text_lower)
                for term in career_indicators
            ) or any(
                re.search(rf"\b{re.escape(term)}\b", author.lower())
                for term in ["recruiter", "engineer", "dev", "tech", "career"]
            ) or (keyword.lower() in text_lower)

            if not has_career_context:
                add_log("DEBUG", f"Skipped tweet {tweet_id} by @{author}: no career context match")
                return None

            return {
                "tweet_id": tweet_id,
                "author": author,
                "content": tweet_text[:600],
                "url": url,
                "reply_count": rep_count,
                "like_count": like_count,
                "matched_keyword": keyword
            }
        except Exception as e:
            add_log("DEBUG", f"Error extracting tweet: {str(e)[:100]}")
            return None

    def _move_mouse_naturally(self, target_element):
        """Simulate realistic human-like mouse movement with multi-step interpolation."""
        try:
            if not self.page or not target_element:
                return
            box = target_element.bounding_box()
            if not box:
                return
            target_x = box["x"] + box["width"] * random.uniform(0.35, 0.65)
            target_y = box["y"] + box["height"] * random.uniform(0.35, 0.65)
            steps = random.randint(14, 24)
            self.page.mouse.move(target_x, target_y, steps=steps)
            time.sleep(random.uniform(0.12, 0.28))
        except Exception:
            pass

    def _simulate_reading_dwell(self):
        """Simulate realistic human reading dwell (25-40s with natural micro-scrolls)."""
        dwell_stages = [
            (random.uniform(5.0, 8.0), 0),
            (random.uniform(6.0, 9.0), random.randint(100, 220)),
            (random.uniform(5.0, 8.0), random.randint(80, 160)),
            (random.uniform(4.0, 7.0), -random.randint(40, 100)),
            (random.uniform(3.0, 5.0), 0)
        ]
        for dwell_t, wheel_y in dwell_stages:
            time.sleep(dwell_t)
            if wheel_y != 0:
                try:
                    self.page.mouse.wheel(0, wheel_y)
                except Exception:
                    pass

    def post_reply(
        self,
        tweet_id: str,
        tweet_url: str,
        reply_text: str,
        image_path: Optional[str] = None,
        dry_run: bool = True
    ) -> Dict[str, Any]:
        """Posts an organic, insightful career reply on X with human typing and network verification."""
        if dry_run:
            add_log("INFO", f"[DRY RUN] Would reply to {tweet_url}: \"{reply_text[:60]}...\"")
            return {"success": True, "mode": "dry_run", "message": "Dry run simulated successfully", "image_attached": bool(image_path)}

        if not self.ensure_active():
            return {"success": False, "mode": "live", "message": "Browser is not running"}

        try:
            target_url = tweet_url or f"https://x.com/i/web/status/{tweet_id}"
            add_log("INFO", f"Navigating to tweet: {target_url}")
            try:
                self.page.goto(target_url, timeout=35000, wait_until="domcontentloaded")
            except Exception as e_nav:
                add_log("WARN", f"Navigation note for {target_url}: {str(e_nav)[:80]}")
            time.sleep(random.uniform(2.5, 4.0))
            self._dismiss_popups_and_modals()
            self._simulate_reading_dwell()

            # Like the tweet organically to build author engagement handshake (anti-spam signal)
            try:
                like_btn = self.page.query_selector('article button[data-testid="like"]')
                if like_btn:
                    like_btn.click()
                    time.sleep(random.uniform(1.2, 2.0))
            except Exception:
                pass

            # 1. Scroll slightly down so inline composer is mounted into DOM
            try:
                self.page.mouse.wheel(0, 250)
                time.sleep(1.0)
            except Exception:
                pass

            # 2. Check for explicit restriction notices from X
            page_text = (self.page.inner_text("body") or "").lower()
            restricted_phrases = [
                "who can reply? people",
                "who can reply? accounts",
                "who can reply? verified",
                "who can reply? only",
                "replies to this post are restricted",
                "this post has been deleted",
                "this post is unavailable",
                "this account owner limits who can view",
                "you're unable to view this post"
            ]
            if any(p in page_text for p in restricted_phrases):
                err_msg = "Post replies restricted by author or thread closed."
                add_log("INFO", f"Tweet {tweet_id}: {err_msg}")
                if author and author != "candidate":
                    add_restricted_user(author, reason="replies_restricted")
                return {"success": False, "mode": "live", "message": err_msg, "reason": "restricted"}

            # 3. Locate reply box across all possible layouts (inline composer, placeholder, or modal)
            reply_box = self.page.query_selector('[data-testid="tweetTextarea_0"], div[data-testid="inlineComposer"] div[role="textbox"]')

            if not reply_box:
                # Try clicking placeholder "Post your reply"
                placeholder = self.page.query_selector(
                    'div[role="button"]:has-text("Post your reply"), '
                    'div[data-testid="inlineComposer"], '
                    'div[data-testid="tweetTextarea_0_label"]'
                )
                if placeholder:
                    try:
                        self._move_mouse_naturally(placeholder)
                        placeholder.click()
                        time.sleep(1.0)
                        reply_box = self.page.query_selector('[data-testid="tweetTextarea_0"], div[role="textbox"]')
                    except Exception:
                        pass

            if not reply_box:
                # Try clicking speech bubble reply icon on the primary article
                reply_btn = self.page.query_selector('article button[data-testid="reply"]')
                if reply_btn:
                    try:
                        self._move_mouse_naturally(reply_btn)
                        reply_btn.click()
                        time.sleep(1.5)
                        reply_box = self.page.query_selector(
                            'div[role="dialog"] [data-testid="tweetTextarea_0"], '
                            'div[role="dialog"] div[role="textbox"], '
                            '[data-testid="tweetTextarea_0"]'
                        )
                    except Exception:
                        pass

            if not reply_box:
                reply_box = self.page.query_selector('div[role="textbox"]')

            if not reply_box:
                # Check for account suspensions, verification challenges, or restricted replies
                if "your account is suspended" in page_text or "permanently in read-only mode" in page_text:
                    err_msg = "Account is suspended by X. Action rejected."
                    add_log("ERROR", err_msg)
                    return {"success": False, "mode": "live", "message": err_msg, "error_type": "ACCOUNT_SUSPENDED"}

                if any(w in page_text for w in ["confirm that you're the account owner", "verify your identity", "your account has been locked"]):
                    err_msg = "Account verification challenge triggered by X."
                    add_log("ERROR", f"CRITICAL: {err_msg}")
                    return {"success": False, "mode": "live", "message": err_msg, "error_type": "ACCOUNT_CHALLENGE"}

                err_msg = "Could not find reply box (Post replies restricted by author or thread closed)."
                add_log("INFO", f"Tweet {tweet_id}: {err_msg}")
                return {"success": False, "mode": "live", "message": err_msg, "reason": "restricted"}

            # In-DOM Duplicate Verification: check if our account already replied
            has_already_replied = False
            try:
                for art_el in self.page.query_selector_all('article[data-testid="tweet"]'):
                    art_txt = (art_el.inner_text() or "").lower()
                    if "copilot" in art_txt or "myinterview" in art_txt:
                        has_already_replied = True
                        break
            except Exception:
                pass

            if has_already_replied:
                warn_msg = f"Live thread check: already replied to tweet {tweet_id}. Skipping duplicate submission."
                add_log("INFO", f"🛡️ {warn_msg}")
                return {"success": False, "mode": "live", "message": warn_msg, "reason": "already_replied"}

            # Focus and natural typing
            try:
                reply_box.scroll_into_view_if_needed()
                time.sleep(0.3)
            except Exception:
                pass
            self._move_mouse_naturally(reply_box)
            reply_box.click()
            time.sleep(random.uniform(0.6, 1.0))
            try:
                reply_box.focus()
            except Exception:
                pass

            for char in reply_text:
                self.page.keyboard.type(char)
                if char in ('.', ',', '!', '?', ' ') and random.random() < 0.22:
                    time.sleep(random.uniform(0.18, 0.40))
                else:
                    time.sleep(random.uniform(0.035, 0.085))

            time.sleep(random.uniform(1.2, 2.0))

            # Verify editor registered content; if empty, use fallback insert
            try:
                current_val = reply_box.inner_text().strip()
                if not current_val:
                    reply_box.click()
                    self.page.keyboard.insert_text(reply_text)
                    time.sleep(1.0)
            except Exception:
                pass

            # Optional image upload
            image_attached = False
            if image_path and os.path.exists(image_path) and config.attach_image:
                file_input = self.page.query_selector('input[data-testid="fileInput"], input[type="file"]')
                if file_input:
                    try:
                        file_input.set_input_files(os.path.abspath(image_path))
                        time.sleep(random.uniform(3.0, 5.0))
                        image_attached = True
                    except Exception:
                        pass

            # Submit reply button
            submit_btn = self.page.query_selector(
                '[data-testid="tweetButtonInline"], '
                'div[role="dialog"] [data-testid="tweetButton"], '
                '[data-testid="tweetButton"]'
            )

            # Wait briefly for button to enable
            for _ in range(5):
                if submit_btn and not submit_btn.is_disabled():
                    break
                time.sleep(0.5)
                submit_btn = self.page.query_selector(
                    '[data-testid="tweetButtonInline"], '
                    'div[role="dialog"] [data-testid="tweetButton"], '
                    '[data-testid="tweetButton"]'
                )

            # Intercept GraphQL response
            create_tweet_api = {}
            def on_create_tweet_response(res):
                if "CreateTweet" in res.url:
                    create_tweet_api["status"] = res.status
                    try:
                        create_tweet_api["data"] = res.json()
                    except Exception:
                        pass

            self.page.on("response", on_create_tweet_response)

            # Click submit button or use native Control+Enter shortcut
            if submit_btn and not submit_btn.is_disabled():
                self._move_mouse_naturally(submit_btn)
                submit_btn.click()
            else:
                # Native X keyboard shortcut fallback: Control+Enter in text area
                reply_box.focus()
                self.page.keyboard.press("Control+Enter")

            time.sleep(random.uniform(4.0, 6.0))

            try:
                self.page.remove_listener("response", on_create_tweet_response)
            except Exception:
                pass

            # 1. Verify GraphQL API response
            if create_tweet_api and create_tweet_api.get("data"):
                if "errors" in create_tweet_api["data"]:
                    err_msg = create_tweet_api["data"]["errors"][0].get("message", "API Error")
                    add_log("ERROR", f"X API rejected reply: {err_msg}")
                    if "suspended" in err_msg.lower():
                        return {"success": False, "mode": "live", "message": f"Account suspended: {err_msg}", "error_type": "ACCOUNT_SUSPENDED"}
                    return {"success": False, "mode": "live", "message": f"Post rejected by X: {err_msg}"}

            # 2. Check for challenge modals
            page_body_after = self.page.inner_text("body").lower()
            if any(w in page_body_after for w in ["confirm that you're the account owner", "verify your identity", "your account has been locked"]):
                err_msg = "X security verification challenge detected."
                add_log("ERROR", f"CRITICAL: {err_msg}")
                return {"success": False, "mode": "live", "message": err_msg, "error_type": "ACCOUNT_CHALLENGE"}

            # 3. Check for error toast on screen
            toast = self.page.query_selector('[data-testid="toast"], [role="alert"]')
            if toast:
                toast_msg = toast.inner_text().strip()
                if any(w in toast_msg.lower() for w in ["not allowed", "something went wrong", "suspended", "unusual activity"]):
                    add_log("ERROR", f"X error toast: {toast_msg}")
                    return {"success": False, "mode": "live", "message": f"X error: {toast_msg}"}

            # 4. Require positive CreateTweet 200 confirmation (prevent false-positive success)
            if create_tweet_api.get("status") != 200 or not create_tweet_api.get("data"):
                err_msg = f"CreateTweet API confirmation not received (status={create_tweet_api.get('status')})."
                add_log("WARN", err_msg)
                return {"success": False, "mode": "live", "message": err_msg, "error_type": "UNVERIFIED_SUBMISSION"}

            add_log("SUCCESS", f"✅ Successfully posted reply on X to tweet {tweet_id}!")
            return {"success": True, "mode": "live", "image_attached": image_attached}

        except Exception as ex:
            err = f"Exception replying on X: {str(ex)[:150]}"
            add_log("ERROR", err)
            return {"success": False, "mode": "live", "message": err}


browser_controller = XBrowserController()

