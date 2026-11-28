import os
import re
import time
import random
import hashlib
import threading
import subprocess
import urllib.parse
from typing import Dict, Any, Optional, List
from playwright.sync_api import sync_playwright

from .config import config
from .database import (
    add_log, record_post, record_comment,
    is_post_commented, is_author_recently_commented, save_scanned_post,
    normalize_fb_url, extract_fb_post_id
)


class FacebookBrowserController:
    """
    Playwright-powered stealth visual browser controller for autonomous Facebook posting & discussion commenting.
    Supports persistent user sessions, Facebook Group & search discussions,
    human typing emulation, dwell times, and checkpoint / restriction detection.
    """

    def __init__(self):
        self._playwright = None
        self.context = None
        self.page = None
        self.is_running = False
        self._thread_id = None
        self._lock = threading.RLock()

    def _cleanup_profile_locks(self, data_dir: Optional[str] = None):
        """
        Forcefully terminates any orphaned Chrome processes locking the profile
        and clears residual lock files to prevent 'ProcessSingleton' collision errors.
        """
        if not data_dir:
            data_dir = config.browser_data_dir
            if not os.path.isabs(data_dir):
                data_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), data_dir)
        data_dir_normalized = os.path.abspath(data_dir).replace('/', '\\')

        if not os.path.exists(data_dir_normalized):
            return

        if os.name == "nt":
            escaped_dir = data_dir_normalized.replace("'", "''")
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

        # Remove lock files
        lock_files = ["lockfile", "SingletonLock", "SingletonCookie", "SingletonSocket"]
        dirs_to_check = [data_dir_normalized, os.path.join(data_dir_normalized, "Default")]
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
        """Returns True if the browser context and page are active and responsive."""
        if not self.is_running or not self.context or not self.page:
            return False
        if self._thread_id != threading.get_ident():
            return False
        try:
            return not self.page.is_closed()
        except Exception:
            return False

    def ensure_active(self, headless: Optional[bool] = None) -> bool:
        """Ensures an active browser context exists, restarting if closed."""
        with self._lock:
            if not self.is_alive():
                self.stop()
                return self.start(headless=headless)
            return True

    def start(self, headless: Optional[bool] = None) -> bool:
        """Launches Playwright with stealth flags and persistent browser profile."""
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
                ]
                chrome_path = next((p for p in chrome_candidates if os.path.exists(p)), None)

                launch_args = [
                    "--disable-blink-features=AutomationControlled",
                    "--no-default-browser-check",
                    "--disable-infobars",
                    "--disable-notifications",
                    "--disable-popup-blocking",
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
                add_log("INFO", f"Facebook browser launched (headless={use_headless}, executable={'Chrome' if chrome_path else 'Bundled'})")
                return True

            except Exception as e:
                add_log("ERROR", f"Failed to start Facebook browser: {str(e)[:150]}")
                self.stop()
                return False

    def _dismiss_cookie_and_privacy_banners(self):
        """Dismisses Facebook cookie consents, login popups, and notification modals."""
        try:
            dismiss_selectors = [
                'button[data-cookiebanner="accept_button"]',
                'div[aria-label*="Allow all cookies" i]',
                'div[aria-label*="Decline optional cookies" i]',
                'div[aria-label*="Close" i][role="button"]',
                'button:has-text("Allow essential and optional cookies")',
                'button:has-text("Only allow essential cookies")',
                'div[role="dialog"] button:has-text("Close")',
                'div[aria-label*="Not now" i]',
                'button:has-text("Not now")'
            ]
            for sel in dismiss_selectors:
                el = self.page.query_selector(sel)
                if el and el.is_visible():
                    el.click()
                    time.sleep(0.8)
                    break
        except Exception:
            pass

    def _human_type(self, text: str):
        """Emulates natural typing cadence with realistic micro-pauses."""
        for char in text:
            self.page.keyboard.type(char)
            if char in ('.', '!', '?', ',', '\n') and random.random() < 0.25:
                time.sleep(random.uniform(0.18, 0.40))
            else:
                time.sleep(random.uniform(0.025, 0.085))

    def stop(self):
        """Stops the browser controller cleanly."""
        with self._lock:
            try:
                if self.page and not self.page.is_closed():
                    self.page.close()
            except Exception:
                pass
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
        """Checks if the Facebook session is authenticated via cookies and active UI."""
        if not self.ensure_active():
            return False
        try:
            # 1. Primary check: c_user cookie is Facebook's definitive authenticated user token
            cookies = self.context.cookies()
            if any(c.get("name") == "c_user" and c.get("value") for c in cookies):
                return True

            curr_url = (self.page.url or "").lower()
            if "/login" in curr_url or "checkpoint" in curr_url:
                return False

            # Check if login input fields exist on page
            email_field = self.page.query_selector('input[name="email"], input[id="email"]')
            pass_field = self.page.query_selector('input[name="pass"], input[id="pass"]')
            if email_field and pass_field and email_field.is_visible() and pass_field.is_visible():
                return False

            # Check for authentic logged-in profile indicators (exclude generic navigation)
            logged_in_indicators = [
                'div[aria-label*="Your profile" i]',
                'div[aria-label*="Account controls and settings" i]',
                'a[href*="/me/"]',
                'div[aria-label*="Account" i][role="button"]'
            ]
            for ind in logged_in_indicators:
                el = self.page.query_selector(ind)
                if el and el.is_visible():
                    return True

            return False
        except Exception as e:
            add_log("WARN", f"Session check notice: {str(e)[:80]}")
            return False

    def scan_group_discussions(
        self,
        target_group: str,
        keywords: List[str],
        max_results: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Scans Facebook for active discussions matching career and interview keywords.
        Supports Facebook Groups, public keyword search (search/posts/?q=...), and feeds.
        """
        clean_target = target_group.strip()
        is_feed_or_search = (
            clean_target.lower() in ("feed", "home", "profile", "", "search")
            or clean_target.lower().startswith("search:")
            or clean_target.lower().startswith("kw:")
        )

        with self._lock:
            if not self.ensure_active():
                return []
            if not self.is_logged_in():
                add_log("WARN", "Not logged into Facebook. Cannot scan discussions.")
                return []

            active_kw = None
            is_search = False
            if is_feed_or_search:
                if clean_target.lower().startswith("search:"):
                    active_kw = clean_target.split(":", 1)[1].strip()
                elif clean_target.lower().startswith("kw:"):
                    active_kw = clean_target.split(":", 1)[1].strip()
                elif keywords:
                    active_kw = random.choice(keywords)
                else:
                    active_kw = "interview preparation"
                nav_url = f"https://www.facebook.com/search/posts/?q={urllib.parse.quote_plus(active_kw)}"
                is_search = True
            elif clean_target.startswith("http://") or clean_target.startswith("https://"):
                nav_url = clean_target
                is_search = "search/posts" in nav_url
            else:
                nav_url = f"https://www.facebook.com/groups/{clean_target}"
                is_search = False

            try:
                curr_url = self.page.url.rstrip("/")
                if nav_url.rstrip("/") not in curr_url:
                    log_target = f"search for '{active_kw}'" if is_search else nav_url
                    add_log("INFO", f"Navigating to scan discussions: {log_target}")
                    self.page.goto(nav_url, timeout=35000, wait_until="domcontentloaded")
                    time.sleep(random.uniform(3.0, 5.0))
                    self._dismiss_cookie_and_privacy_banners()

                # Try applying "Recent posts" filter on Facebook search sidebar if available
                if is_search:
                    try:
                        for recent_sel in [
                            'input[type="checkbox"][aria-label*="Recent" i]',
                            'div[role="switch"][aria-label*="Recent" i]',
                            'div[role="radio"]:has-text("Recent")',
                            'span:has-text("Recent posts")',
                            'span:has-text("Most recent")'
                        ]:
                            r_btn = self.page.query_selector(recent_sel)
                            if r_btn and r_btn.is_visible():
                                r_btn.click()
                                time.sleep(random.uniform(2.5, 3.5))
                                break
                    except Exception:
                        pass

                scanned_items = []
                seen_snippets = set()

                post_selectors = [
                    'div[role="article"]',
                    'div[role="feed"] > div',
                    'div[data-pagelet*="FeedUnit"]',
                ]

                # Scroll to load posts
                for _ in range(2):
                    self.page.mouse.wheel(0, 600)
                    time.sleep(random.uniform(1.5, 2.5))

                articles = self.page.query_selector_all(", ".join(post_selectors))
                for idx, art in enumerate(articles[:15]):
                    if len(scanned_items) >= max_results:
                        break
                    parsed = self._extract_discussion_post(art, idx, nav_url, keywords)
                    if parsed and parsed["snippet"] not in seen_snippets:
                        seen_snippets.add(parsed["snippet"])
                        scanned_items.append(parsed)
                        save_scanned_post(
                            post_id=parsed["post_id"],
                            author=parsed["author"],
                            content=parsed["content"],
                            matched_keyword=parsed["matched_keyword"],
                            url=parsed["url"],
                            target_group=target_group
                        )

                return scanned_items

            except Exception as e:
                add_log("ERROR", f"Error scanning discussions: {str(e)[:120]}")
                return []

    def _extract_discussion_post(
        self,
        element,
        idx: int,
        parent_url: str,
        keywords: List[str]
    ) -> Optional[Dict[str, Any]]:
        try:
            # Cleanly extract text and author strictly from the post body, ignoring comments and replies
            parsed_dom = None
            try:
                parsed_dom = element.evaluate("""(el) => {
                    // Clone element so we can safely strip comment blocks and child articles
                    const clone = el.cloneNode(true);
                    
                    // Strip all comments, replies, comment lists, forms, and toolbars from the clone
                    const commentSelectors = [
                        'ul', '[role="article"]', '[aria-label*="Comment" i]', '[aria-label*="reply" i]',
                        'form', '[role="toolbar"]', 'div[data-visualcompletion*="ignore"]',
                        'div[aria-label*="Actions for this comment" i]'
                    ];
                    for (const sel of commentSelectors) {
                        clone.querySelectorAll(sel).forEach(node => node.remove());
                    }

                    // Extract author strictly from header links before any comment section
                    let author = "Candidate";
                    const headerLinks = Array.from(clone.querySelectorAll('h2 a[role="link"], h3 a[role="link"], h4 a[role="link"], div[data-ad-rendering-role="profile_name"] a, h2 strong, h3 strong'));
                    for (const a of headerLinks) {
                        const t = (a.innerText || '').trim();
                        if (t && !['follow', 'share', 'comment', 'like', 'facebook', 'search', 'sponsored'].some(s => t.toLowerCase().includes(s))) {
                            author = t.split('·')[0].split('>')[0].split('›')[0].split('\\n')[0].trim();
                            break;
                        }
                    }

                    // Prefer dedicated message container if present
                    const msgEl = clone.querySelector('div[data-ad-preview="message"], div[data-ad-comet-preview="message"]');
                    let body = "";
                    if (msgEl) {
                        body = (msgEl.innerText || '').trim();
                    } else {
                        // Extract lines, filtering out UI keywords
                        const rawLines = (clone.innerText || '').split('\\n');
                        const cleanLines = rawLines.map(l => l.trim()).filter(l => l && !['facebook', 'like', 'comment', 'share', 'send', 'sponsored'].includes(l.toLowerCase()));
                        body = cleanLines.join('\\n').trim();
                    }

                    return { author, body };
                }""")
            except Exception:
                pass

            if parsed_dom and parsed_dom.get("body"):
                text = parsed_dom["body"]
                raw_author = parsed_dom.get("author", "Candidate")
            else:
                raw_text = element.inner_text().strip()
                if not raw_text or len(raw_text) < 25:
                    return None
                clean_lines = [l.strip() for l in raw_text.split("\n") if l.strip() and l.strip().lower() not in ("facebook", "like", "comment", "share", "send", "sponsored")]
                text = "\n".join(clean_lines).strip()
                raw_author = "Candidate"

            if not text or len(text) < 25:
                return None

            text_lower = text.lower()

            # Non-English script filter (avoid dropping English tech advice onto regional groups like Hindi/Marathi/Arabic)
            non_ascii = sum(1 for c in text if ord(c) > 127)
            if len(text) > 0 and (non_ascii / len(text)) > 0.25:
                return None

            # 1. Unjoined Group Guardrail: Skip posts inside unjoined groups (these trigger 'Declined' / 'Pending' comment status)
            is_unjoined_group = False
            for join_sel in [
                'span:has-text("Join")',
                'div[aria-label*="Join" i][role="button"]',
                'div[role="button"]:has-text("Join")',
                'a:has-text("Join")'
            ]:
                j_el = element.query_selector(join_sel)
                if j_el and j_el.is_visible():
                    j_txt = (j_el.inner_text() or "").strip().lower()
                    if j_txt in ("join", "join group", "+ join"):
                        is_unjoined_group = True
                        break
            if is_unjoined_group:
                add_log("DEBUG", "Skipping unjoined group post (prevents 'Declined'/'Pending' comment status).")
                return None

            # Skip Facebook Search UI banners and suggestions
            if any(ui_txt in text_lower for ui_txt in ["including results for", "search instead for", "people also search"]):
                return None

            # 2. Extract author cleanly (prioritize poster name over group title)
            author = raw_author if raw_author != "Candidate" else "Candidate"
            if author == "Candidate":
                header_author = element.query_selector("h2 a[role='link'], h3 a[role='link'], h4 a[role='link'], h2 strong, h3 strong")
                if header_author:
                    ht = (header_author.inner_text() or "").strip()
                    if ht and not any(skip in ht.lower() for skip in ["follow", "share", "comment", "like", "facebook", "search", "sponsored"]):
                        author = ht.split("·")[0].split(">")[0].split("›")[0].split("\n")[0].strip()

            if len(author) > 40 or any(sym in author for sym in ["·", "•", "http", "www."]):
                lines = [l.strip() for l in text.split("\n") if l.strip()]
                author = lines[0] if lines else "Candidate"

            author_lower = author.lower()
            if any(banner in author_lower for banner in ["including results", "search instead", "people also", "filters", "recent posts"]):
                return None

            # Non-ASCII author name filter
            if author and (sum(1 for c in author if ord(c) > 127) / len(author)) > 0.25:
                return None

            # 3. Skip our own account posts
            if any(self_id in author_lower for self_id in ["copilot", "myinterview", "myinterviewcopilot"]):
                return None

            # 4. Filter out mega media and blacklist accounts
            if any(b in author_lower for b in config.mega_blacklist):
                return None

            # 5. Skip verified mega accounts (blue checkmarks)
            if config.skip_verified_accounts:
                is_verified = False
                for v_sel in [
                    'svg[aria-label*="verified" i]',
                    'span[aria-label*="verified" i]',
                    'div[aria-label*="verified" i]',
                    'svg[aria-label="Verified account"]'
                ]:
                    if element.query_selector(v_sel):
                        is_verified = True
                        break
                if is_verified:
                    return None

            # 6. Negative keywords & Non-Tech Domain Shield (eliminates Filmmakers, Actors, HSE/Oilfield, Medical)
            non_tech_domains = [
                "filmmaker", "filmmaking", "cinema", "movie", "actress", "actor", "bollywood", "hollywood",
                "hse ", "safety officer", "nebosh", "iosh", "civil engineer", "mechanical engineer",
                "electrical engineer", "oilfield", "nursing", "medical", "usmle", "doctor", "pharmacy",
                "upsc", "ias ", "ssc ", "govt job", "sarkari", "real estate", "makeup", "astrology"
            ]
            combined_lower = f"{author_lower} {text_lower}"
            if any(neg in text_lower for neg in config.negative_keywords):
                return None
            if any(dom in combined_lower for dom in non_tech_domains):
                return None

            # 7. Strict Software Engineering & Tech Interview Verification
            # Requires explicit software/coding signal to prevent replying to general/non-tech interviews
            tech_signals = [
                "coding interview", "leetcode", "system design", "algorithms", "data structures",
                "dsa", "software engineer", "software engineering", "software developer",
                "frontend", "backend", "fullstack", "full-stack", "full stack", "faang",
                "mock interview", "star method", "tech interview", "technical interview",
                "python", "java", "javascript", "typescript", "react", "node.js", "golang",
                "sde", "swe", "devops", "kubernetes", "aws", "cloud engineer", "programming"
            ]
            has_tech_context = any(
                re.search(rf"\b{re.escape(term)}\b", combined_lower)
                for term in tech_signals
            )
            if not has_tech_context:
                return None

            # 8. Check positive target keywords
            matched_kw = None
            for kw in (keywords or config.target_keywords):
                if kw.lower() in text_lower or has_tech_context:
                    matched_kw = kw
                    break

            if not matched_kw:
                return None

            # 8b. Post Freshness Guardrail: Strictly skip stale posts older than 48 hours (months, weeks, years)
            try:
                is_stale_post = element.evaluate("""(el) => {
                    const anchors = Array.from(el.querySelectorAll('a[href]'));
                    for (const a of anchors) {
                        const txt = (a.innerText || '').trim();
                        const aria = (a.getAttribute('aria-label') || '').trim();
                        const combined = (txt + ' ' + aria).toLowerCase();
                        // Match explicit past months (e.g. '6 September', 'August 14', etc.)
                        if (combined.match(/\\b(january|february|march|april|may|june|july|august|september|october|november|december)\\b/)) {
                            return true;
                        }
                        if (combined.match(/\\d{1,2}\\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\\b/)) {
                            return true;
                        }
                        // Match posts older than 3 days (e.g. '3w', '2mo', '1y', '4 days')
                        if (combined.match(/\\b(\\d+)\\s*(?:w|mo|yr|weeks?|months?|years?)\\b/)) {
                            return true;
                        }
                        const daysMatch = combined.match(/\\b(\\d+)\\s*(?:d|days?)\\b/);
                        if (daysMatch && parseInt(daysMatch[1]) > 2) {
                            return true;
                        }
                    }
                    return false;
                }""")
                if is_stale_post:
                    return None
            except Exception:
                pass

            # 9. Engagement filtering: Skip mega viral posts
            likes_count = 0
            comments_count = 0
            try:
                for span in element.query_selector_all('span[role="toolbar"] span, div[role="button"] span, span[dir="auto"]'):
                    st = (span.inner_text() or "").strip().lower()
                    if "comment" in st:
                        num_part = st.split("comment")[0].strip()
                        if "k" in num_part:
                            comments_count = int(float(num_part.replace("k", "")) * 1000)
                        elif num_part.isdigit():
                            comments_count = int(num_part)
                    elif "k" in st and len(st) <= 6:
                        clean_k = st.replace("k", "").strip()
                        try:
                            likes_count = max(likes_count, int(float(clean_k) * 1000))
                        except Exception:
                            pass
                    elif st.isdigit() and len(st) <= 5:
                        likes_count = max(likes_count, int(st))
            except Exception:
                pass

            if config.max_post_likes and likes_count > config.max_post_likes:
                return None
            if config.max_post_comments and comments_count > config.max_post_comments:
                return None

            # 10. Ensure accessible comment button is present
            c_btn = element.query_selector('div[aria-label*="comment" i][role="button"], div[role="button"]:has-text("Comment"), span:has-text("Comment")')
            if not c_btn:
                return None

            # 11. Extract canonical permalink via in-DOM JavaScript evaluation
            post_url = None
            try:
                post_url = element.evaluate("""(el) => {
                    const anchors = Array.from(el.querySelectorAll('a[href]'));
                    
                    // 1. Direct permalink patterns
                    for (const a of anchors) {
                        const h = a.href || '';
                        if (h.includes('/search/') || h.includes('/hashtag/') || h.includes('/notifications') || h.includes('/friends') || h.includes('/people/')) continue;
                        if (h.includes('/posts/') || h.includes('/permalink/') || h.includes('story_fbid=') || h.includes('fbid=') || h.includes('/photo.php') || h.includes('/photo/') || h.includes('/videos/') || h.includes('/reel/')) {
                            return h.split('&__cft__')[0].split('?__cft__')[0].split('&__tn__')[0];
                        }
                    }
                    
                    // 2. Timestamp links (relative time, dates, or aria-labels)
                    const timeRegex = /(\\d+\\s*[smhd]|just now|yesterday|hr|min|day|week|month|year|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)/i;
                    for (const a of anchors) {
                        const h = a.href || '';
                        if (h.includes('/search/') || h.includes('/hashtag/') || h.includes('/user/')) continue;
                        
                        const txt = (a.innerText || '').trim();
                        const aria = (a.getAttribute('aria-label') || '').trim();
                        
                        if ((timeRegex.test(txt) || timeRegex.test(aria)) && h.startsWith('http') && !h.includes('#')) {
                            return h.split('&__cft__')[0].split('?__cft__')[0].split('&__tn__')[0];
                        }
                    }

                    // 3. Fallback: Check for header timestamp anchor inside author container
                    const headerAnchors = Array.from(el.querySelectorAll('h2 a[href], h3 a[href], h4 a[href], div[role="header"] a[href]'));
                    for (const a of headerAnchors) {
                        const h = a.href || '';
                        if (h.includes('/posts/') || h.includes('/permalink/') || h.includes('story_fbid=')) {
                            return h.split('&__cft__')[0].split('?__cft__')[0].split('&__tn__')[0];
                        }
                    }
                    
                    return null;
                }""")
            except Exception:
                pass

            # Only fallback to parent_url if parent_url is a direct group or page (NEVER a search URL)
            if not post_url and parent_url and "/search/" not in parent_url and parent_url != "feed":
                post_url = parent_url

            # Normalize URL to strip ephemeral query params
            if post_url:
                post_url = normalize_fb_url(post_url)

            # Extract canonical Facebook post ID from permalink URL
            canonical_post_id = extract_fb_post_id(post_url)
            if canonical_post_id:
                post_id = f"fb_{canonical_post_id}"
            else:
                # Fallback to stable content hash (independent of volatile author tag)
                post_id = hashlib.md5(text[:120].strip().encode()).hexdigest()[:16]

            # 12. In-DOM Self-Comment Guard: Skip if our own profile already commented on this post
            try:
                already_commented = element.evaluate("""(el) => {
                    const text = (el.innerText || '').toLowerCase();
                    if (text.includes('copilot interview') || text.includes('myinterview copilot')) {
                        return true;
                    }
                    const commentLinks = Array.from(el.querySelectorAll('ul li a, div[role="article"] a, span[dir="auto"] strong'));
                    for (const a of commentLinks) {
                        const t = (a.innerText || '').toLowerCase();
                        if (t.includes('copilot') || t.includes('myinterview')) {
                            return true;
                        }
                    }
                    return false;
                }""")
                if already_commented:
                    return None
            except Exception:
                pass

            # 13. Database check: Skip if post ID, canonical URL, or content snippet was already commented
            if is_post_commented(post_id, post_url, post_snippet=text[:100]):
                return None

            if is_author_recently_commented(author, hours=24):
                return None

            return {
                "post_id": post_id,
                "author": author,
                "content": text[:800],
                "snippet": text[:100],
                "matched_keyword": matched_kw,
                "url": post_url,
                "element_index": idx
            }
        except Exception:
            return None

    def post_comment_to_discussion(
        self,
        target_group: str,
        post_data: Dict[str, Any],
        comment_text: str,
        image_path: Optional[str] = None,
        dry_run: bool = False
    ) -> Dict[str, Any]:
        """
        Posts an authentic, insightful career advice comment under a matched Facebook discussion.
        Supports human typing cadence, optional cheat sheet attachment, and anti-ban checks.
        """
        post_id = post_data.get("post_id", "unknown")
        author = post_data.get("author", "Candidate")
        post_text = post_data.get("content", "")
        keyword = post_data.get("matched_keyword", "interview preparation")
        nav_url = post_data.get("url")

        if dry_run:
            msg = f"[DRY RUN] Would comment on Facebook post by {author}: '{comment_text[:60]}...'"
            add_log("INFO", msg)
            record_comment(
                post_id=post_id,
                post_url=nav_url,
                post_author=author,
                post_text=post_text,
                comment_text=comment_text,
                target_group=target_group,
                matched_keyword=keyword,
                image_path=image_path,
                mode="dry_run",
                status="success"
            )
            return {"success": True, "mode": "dry_run", "message": msg}

        with self._lock:
            if not self.ensure_active():
                err = "Could not activate Facebook browser controller"
                add_log("ERROR", err)
                record_comment(post_id, nav_url, author, post_text, comment_text, target_group, keyword, image_path, "live", "failed", err)
                return {"success": False, "message": err}

            if not self.is_logged_in():
                err = "Not logged into Facebook."
                add_log("ERROR", err)
                record_comment(post_id, nav_url, author, post_text, comment_text, target_group, keyword, image_path, "live", "failed", err)
                return {"success": False, "message": err, "error_type": "NOT_LOGGED_IN"}

            try:
                # Direct navigation if specific permalink exists (including photo, video, and reel permalinks)
                if nav_url and nav_url.startswith("http") and any(sub in nav_url for sub in ['/posts/', '/permalink/', 'story_fbid=', 'fbid=', '/photo.php', '/photo/', '/videos/', '/reel/']):
                    add_log("INFO", f"Navigating to discussion: {nav_url}")
                    self.page.goto(nav_url, timeout=35000, wait_until="domcontentloaded")
                    time.sleep(random.uniform(3.0, 4.5))
                    self._dismiss_cookie_and_privacy_banners()

                    # Group Membership Guardrail on navigated permalink page
                    if "/groups/" in nav_url:
                        join_btn = self.page.query_selector('div[aria-label="Join group" i][role="button"], span:text-is("Join group")')
                        if join_btn and join_btn.is_visible():
                            warn = f"Skipping unjoined Facebook group ({nav_url}) to prevent Pending/Declined comment."
                            add_log("INFO", f"🛡️ {warn}")
                            record_comment(post_id, nav_url, author, post_text, comment_text, target_group, keyword, image_path, "live", "skipped_unjoined", warn)
                            return {"success": False, "message": warn, "skipped": True}
                elif not nav_url or "/search/" in (nav_url or ""):
                    # In search feed, attempt to click into the post card or comment trigger to open dialog
                    try:
                        open_triggers = self.page.query_selector_all('div[role="feed"] div[role="article"] div[aria-label*="comment" i][role="button"], div[role="article"] div[role="button"]:has-text("Comment")')
                        if open_triggers:
                            open_triggers[0].click()
                            time.sleep(random.uniform(2.0, 3.0))
                    except Exception:
                        pass

                # Simulate realistic human reading dwell (25-40s with natural micro-scrolls)
                add_log("INFO", f"Simulating reading post by {author} before commenting (dwell ~30s)...")
                dwell_stages = [
                    (random.uniform(5.0, 8.0), 0),
                    (random.uniform(6.0, 9.0), random.randint(180, 300)),
                    (random.uniform(5.0, 8.0), random.randint(120, 220)),
                    (random.uniform(4.0, 7.0), -random.randint(60, 120)),
                    (random.uniform(3.0, 5.0), 0)
                ]
                for dwell_t, wheel_y in dwell_stages:
                    time.sleep(dwell_t)
                    if wheel_y != 0:
                        try:
                            self.page.mouse.wheel(0, wheel_y)
                        except Exception:
                            pass

                # Organic Engagement: Like post 60% of the time
                if random.random() < 0.60:
                    try:
                        like_btn = self.page.query_selector('div[aria-label*="Like" i][role="button"], div[role="button"]:has-text("Like")')
                        if like_btn and like_btn.is_visible():
                            aria_l = (like_btn.get_attribute("aria-label") or "").lower()
                            if "unlike" not in aria_l and "remove" not in aria_l:
                                like_btn.click()
                                time.sleep(random.uniform(1.0, 1.8))
                    except Exception:
                        pass

                # ── SELF-COMMENT & DUPLICATION GUARD (IN-DOM DEEP INSPECTION) ──
                # Check whether our account ('CoPilot Interview', 'myinterview') has already placed a comment
                try:
                    already_commented = self.page.evaluate("""() => {
                        const pageText = (document.body.innerText || '').toLowerCase();
                        if (pageText.includes('copilot interview') || pageText.includes('myinterview copilot')) {
                            return true;
                        }
                        const links = Array.from(document.querySelectorAll('a[role="link"], span[dir="auto"] strong, div[aria-label*="Comment by" i]'));
                        for (const l of links) {
                            const t = (l.innerText || '').toLowerCase();
                            if (t.includes('copilot interview') || t.includes('myinterview copilot')) {
                                return true;
                            }
                        }
                        return false;
                    }""")
                    if already_commented:
                        warn = f"Discussion already contains a comment from 'CoPilot Interview'. Skipping to prevent duplicate."
                        add_log("INFO", f"🛡️ {warn}")
                        canonical_url = nav_url if nav_url and nav_url.startswith("http") else post_data.get("url")
                        record_comment(post_id, canonical_url, author, post_text, comment_text, target_group, keyword, image_path, "live", "success", "already_commented")
                        return {"success": False, "skipped": True, "reason": "already_commented", "message": warn}
                except Exception:
                    pass

                # Locate comment button
                btn_comment = self.page.query_selector('div[aria-label*="comment" i][role="button"], div[role="button"]:has-text("Comment")')
                if btn_comment and btn_comment.is_visible():
                    btn_comment.click()
                    time.sleep(random.uniform(2.0, 3.0))

                # Locate comment textbox
                active_handle = self.page.evaluate_handle("""() => {
                    const el = document.activeElement;
                    if (el && (el.getAttribute('role') === 'textbox' || el.getAttribute('contenteditable') === 'true')) {
                        return el;
                    }
                    return document.querySelector('div[role="dialog"] div[role="textbox"], div[aria-label*="Comment as" i][role="textbox"], div[role="textbox"][contenteditable="true"]');
                }""")
                comment_box = active_handle.as_element() if active_handle else None

                if not comment_box:
                    err = f"Could not locate comment text box under post by {author}"
                    add_log("WARN", err)
                    record_comment(post_id, nav_url, author, post_text, comment_text, target_group, keyword, image_path, "live", "failed", err)
                    return {"success": False, "message": err, "error_type": "COMMENT_BOX_NOT_FOUND"}

                # In-DOM Duplicate Check
                has_existing_comment = False
                for c_el in self.page.query_selector_all('div[role="article"], div[aria-label*="Comment by" i]'):
                    c_txt = (c_el.inner_text() or "").lower()
                    if "myinterview copilot" in c_txt or "interview copilot" in c_txt:
                        has_existing_comment = True
                        break

                if has_existing_comment:
                    warn = f"Already commented under post by {author}. Skipping duplicate."
                    add_log("INFO", f"🛡️ {warn}")
                    return {"success": False, "message": warn, "skipped": True}

                # Focus and type comment
                add_log("INFO", f"Typing comment for discussion by {author}...")
                comment_box.click(force=True)
                time.sleep(random.uniform(0.6, 1.2))
                self._human_type(comment_text)
                time.sleep(random.uniform(1.5, 2.5))

                # Optional image attachment
                cont_handle = comment_box.evaluate_handle('el => el.closest("form") || el.closest("div[role=\'dialog\']") || el.parentElement.parentElement.parentElement')
                cont_el = cont_handle.as_element() if cont_handle else None

                if image_path and os.path.exists(image_path) and config.attach_image and cont_el:
                    file_input = cont_el.query_selector('input[type="file"]')
                    if file_input:
                        try:
                            file_input.set_input_files(os.path.abspath(image_path))
                            time.sleep(random.uniform(4.0, 5.5))
                        except Exception:
                            pass

                # Submit comment
                post_btn = None
                if cont_el:
                    post_btn = cont_el.query_selector('div[aria-label*="Post comment" i][role="button"], div[aria-label="Post comment"], div[aria-label*="Send" i][role="button"]')
                if not post_btn:
                    post_btn = self.page.query_selector('div[aria-label*="Post comment" i][role="button"], div[aria-label="Post comment"]')

                if post_btn and post_btn.is_visible():
                    post_btn.click(force=True)
                    time.sleep(random.uniform(4.0, 5.5))
                else:
                    try:
                        comment_box.press("Enter")
                    except Exception:
                        self.page.keyboard.press("Enter")
                    time.sleep(random.uniform(4.0, 5.5))

                # Check restrictions
                body_snippet = self.page.inner_text("body").lower()[:3000]
                if (
                    "temporarily blocked" in body_snippet
                    or "limit how often you can post" in body_snippet
                    or "temporarily restricted" in body_snippet
                    or "misuse of this feature" in body_snippet
                ):
                    warn = "Facebook temporary commenting restriction detected."
                    add_log("ERROR", f"🛑 {warn}")
                    record_comment(post_id, nav_url, author, post_text, comment_text, target_group, keyword, image_path, "live", "rate_limited", warn)
                    return {"success": False, "message": warn, "error_type": "RATE_LIMITED"}

                # Extract direct comment permalink (with comment_id) or post permalink for audit traceability
                resolved_comment_url = None
                try:
                    time.sleep(2.0)
                    resolved_comment_url = self.page.evaluate("""() => {
                        // 1. Check newly placed comment anchors containing comment_id
                        const commentAnchors = Array.from(document.querySelectorAll('a[href*="comment_id="]'));
                        for (const a of commentAnchors.reverse()) {
                            const h = a.href || '';
                            if (h && !h.includes('/people/') && !h.includes('profile.php') && !h.includes('notif_id=')) {
                                if (h.includes('/posts/') || h.includes('/permalink') || h.includes('story_fbid=') || h.includes('/photo')) {
                                    return h.split('&__cft__')[0].split('?__cft__')[0];
                                }
                            }
                        }

                        // 2. Check for post permalink in open dialog or feed article
                        const postContainers = Array.from(document.querySelectorAll('div[role="dialog"], div[role="article"], div[data-pagelet*="FeedUnit"]'));
                        for (const cont of postContainers) {
                            for (const a of Array.from(cont.querySelectorAll('a[href]'))) {
                                const h = a.href || '';
                                if (h.includes('/search/') || h.includes('/hashtag/') || h.includes('/notifications') || h.includes('/friends') || h.includes('/people/')) continue;
                                if (h.includes('/posts/') || h.includes('/permalink/') || h.includes('story_fbid=') || h.includes('fbid=') || h.includes('/photo.php') || h.includes('/photo/')) {
                                    return h.split('&__cft__')[0].split('?__cft__')[0].split('&__tn__')[0];
                                }
                            }
                        }
                        return null;
                    }""")
                except Exception:
                    pass

                # Fallback: prefer direct resolved comment URL, then scanned post URL, then nav_url
                final_url = resolved_comment_url or post_data.get("url")
                if not final_url and nav_url and "/search/" not in nav_url and nav_url != "feed":
                    final_url = nav_url

                if final_url:
                    final_url = normalize_fb_url(final_url)

                # Verify whether Facebook placed the comment in Pending Approval or auto-Declined it
                moderation_status = "unknown"
                try:
                    moderation_status = self.page.evaluate("""(snippet) => {
                        const snippetLower = (snippet || '').toLowerCase();
                        const articles = Array.from(document.querySelectorAll('div[role="article"], div[aria-label*="Comment by" i], ul li'));
                        for (const el of articles.reverse()) {
                            const txt = (el.innerText || '').toLowerCase();
                            if (snippetLower && txt.includes(snippetLower)) {
                                if (txt.includes('pending') || txt.includes('waiting for approval') || txt.includes('admin approval')) {
                                    return 'pending_approval';
                                }
                                if (txt.includes('declined') || txt.includes('removed') || txt.includes("wasn't posted")) {
                                    return 'declined';
                                }
                                return 'live_published';
                            }
                        }
                        const toasts = Array.from(document.querySelectorAll('[role="alert"], div[data-visualcompletion="ignore-dynamic"]'));
                        for (const t of toasts) {
                            const tTxt = (t.innerText || '').toLowerCase();
                            if (tTxt.includes('pending')) return 'pending_approval';
                            if (tTxt.includes('declined') || tTxt.includes("couldn't post") || tTxt.includes('violates')) return 'declined';
                        }
                        return 'unknown';
                    }""", comment_text[:35])
                except Exception:
                    pass

                # Resolve canonical post ID from final resolved URL to permanently update post_id
                final_pid = extract_fb_post_id(final_url)
                if final_pid:
                    post_id = f"fb_{final_pid}"

                if moderation_status == "pending_approval":
                    warn = f"Comment placed into 'Pending Approval' queue by {author}'s group moderation."
                    add_log("WARN", f"⏳ {warn}")
                    record_comment(post_id, final_url, author, post_text, comment_text, target_group, keyword, image_path, "live", "pending_approval", warn)
                    return {"success": False, "status": "pending_approval", "post_id": post_id, "url": final_url, "message": warn}

                if moderation_status == "declined":
                    warn = f"Comment automatically declined by group Admin Assist / moderation under {author}'s post."
                    add_log("WARN", f"❌ {warn}")
                    record_comment(post_id, final_url, author, post_text, comment_text, target_group, keyword, image_path, "live", "declined", warn)
                    return {"success": False, "status": "declined", "post_id": post_id, "url": final_url, "message": warn}

                add_log("SUCCESS", f"✅ Successfully commented on Facebook post by {author}!")
                record_comment(post_id, final_url, author, post_text, comment_text, target_group, keyword, image_path, "live", "success")
                return {"success": True, "post_id": post_id, "url": final_url}

            except Exception as ex:
                err = f"Exception during Facebook commenting: {str(ex)[:150]}"
                add_log("ERROR", err)
                record_comment(post_id, nav_url, author, post_text, comment_text, target_group, keyword, image_path, "live", "failed", err)
                return {"success": False, "message": err}


controller = FacebookBrowserController()

