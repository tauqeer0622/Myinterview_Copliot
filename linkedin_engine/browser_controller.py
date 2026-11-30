import os
import re
import time
import random
import urllib.parse
import threading
import subprocess
from typing import Dict, Any, Optional, List
from playwright.sync_api import sync_playwright

from .config import config
from .database import (
    add_log, record_comment,
    is_post_commented, is_author_recently_commented, save_scanned_post,
    record_outreach_action, update_lead_status, is_profile_actioned,
    save_lead, get_outreach_counts_today
)
from .comment_generator import generator


class LinkedInBrowserController:
    """
    Playwright-powered stealth browser controller for autonomous LinkedIn discussion engagement.
    Features persistent Google Chrome profiles, natural reading dwell emulation,
    human typing simulation, strict layoff/grief filtering, and checkpoint circuit breakers.
    """

    def __init__(self):
        self._playwright = None
        self.context = None
        self.page = None
        self.is_running = False
        self._thread_id = None
        self._lock = threading.RLock()

    def _cleanup_profile_locks(self, data_dir: Optional[str] = None):
        if not data_dir:
            data_dir = config.browser_data_dir
            if not os.path.isabs(data_dir):
                data_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), data_dir)
        data_dir_normalized = os.path.abspath(data_dir).replace('/', '\\')

        if not os.path.exists(data_dir_normalized):
            return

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
                            time.sleep(0.1)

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

                self.is_running = True
                add_log("INFO", f"LinkedIn browser controller launched (headless={use_headless})")
                return True

            except Exception as e:
                add_log("ERROR", f"Failed to start LinkedIn browser: {str(e)[:150]}")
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
        if not self.ensure_active():
            return False
        try:
            curr_url = self.page.url
            if "/feed" in curr_url or "/in/" in curr_url or "/mynetwork" in curr_url:
                return True

            nav_bar = self.page.query_selector('nav.global-nav, input.search-global-typeahead__input, div.feed-identity-module')
            sign_in_btn = self.page.query_selector('a.nav__button-secondary, a[href*="/login"], a[href*="/signup"]')

            if nav_bar and not sign_in_btn:
                return True

            cookies = self.context.cookies()
            if any(c.get("name") == "li_at" and c.get("value") for c in cookies):
                return True

            return False
        except Exception as e:
            add_log("WARN", f"LinkedIn login check notice: {str(e)[:80]}")
            return False

    def check_for_checkpoint(self) -> Optional[str]:
        """Checks if LinkedIn presented an identity checkpoint, captcha, or PIN prompt."""
        try:
            curr_url = (self.page.url or "").lower()
            if any(chk in curr_url for chk in ["checkpoint", "challenge", "login-submit", "security-check"]):
                return f"LinkedIn security checkpoint detected at {curr_url}"

            page_text = self.page.inner_text("body").lower()[:2000]
            if any(phrase in page_text for phrase in [
                "quick security check", "verify your identity", "enter the code",
                "let's do a quick security check", "unusual activity"
            ]):
                return "LinkedIn security checkpoint prompt active on page"
        except Exception:
            pass
        return None

    def scan_discussions(
        self,
        keywords: List[str],
        max_results: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Scans LinkedIn for active discussions matching career and interview preparation topics.
        Supports both direct keyword search posts and the main feed.
        """
        with self._lock:
            if not self.ensure_active():
                return []
            if not self.is_logged_in():
                add_log("WARN", "Not logged into LinkedIn. Cannot scan discussions.")
                return []

            active_kw = random.choice(keywords) if keywords else "interview preparation"
            encoded_kw = urllib.parse.quote_plus(active_kw)
            search_url = f"https://www.linkedin.com/search/results/content/?keywords={encoded_kw}&sortBy=%22date_posted%22"

            scanned_items = []
            seen_ids = set()

            try:
                add_log("INFO", f"Scanning LinkedIn posts for '{active_kw}'...")
                self.page.goto(search_url, timeout=40000, wait_until="domcontentloaded")
                time.sleep(random.uniform(3.5, 5.0))

                # Check security challenge
                chk = self.check_for_checkpoint()
                if chk:
                    add_log("ERROR", f"🛑 CIRCUIT BREAKER: {chk}. Pausing engine.")
                    return []

                # Organic scroll down to trigger hydration
                for _ in range(3):
                    self.page.mouse.wheel(0, 600)
                    time.sleep(random.uniform(1.8, 2.8))

                post_elements = self.page.query_selector_all('div.feed-shared-update-v2, div[data-urn*="activity"]')
                for el in post_elements[:15]:
                    if len(scanned_items) >= max_results:
                        break

                    urn = el.get_attribute("data-urn") or ""
                    if not urn or urn in seen_ids:
                        continue

                    # Extract author
                    author = ""
                    author_el = el.query_selector('.update-components-actor__name, .feed-shared-actor__name, span.update-components-actor__title')
                    if author_el:
                        author = author_el.inner_text().strip().split("\n")[0]
                    if not author:
                        author = "LinkedIn Member"

                    # Author cooldown check (7 days)
                    if is_author_recently_commented(author, days=config.author_cooldown_days):
                        continue

                    # Extract post description / content
                    content = ""
                    desc_el = el.query_selector('.feed-shared-update-v2__description, .update-components-text, span.break-words')
                    if desc_el:
                        content = desc_el.inner_text().strip()

                    full_lower = f"{author} {content}".lower()

                    # Sensitivity & Layoff Guard: discard any post with sensitive or grief terms
                    if any(neg in full_lower for neg in config.negative_keywords):
                        continue

                    # Keyword match check
                    matched_kw = None
                    for kw in (keywords or config.target_keywords):
                        if kw.lower() in full_lower:
                            matched_kw = kw
                            break

                    if not matched_kw:
                        matched_kw = active_kw

                    canonical_url = f"https://www.linkedin.com/feed/update/{urn}/" if urn.startswith("urn:li:activity:") else self.page.url

                    if is_post_commented(urn, canonical_url):
                        continue

                    item = {
                        "post_id": urn,
                        "author": author,
                        "content": content[:350],
                        "matched_keyword": matched_kw,
                        "url": canonical_url
                    }
                    seen_ids.add(urn)
                    scanned_items.append(item)
                    save_scanned_post(urn, author, content[:300], matched_kw, canonical_url)

            except Exception as e:
                add_log("WARN", f"Error scanning LinkedIn discussions: {str(e)[:120]}")

            return scanned_items

    def harvest_candidates_from_search(
        self,
        role: str = "",
        signal: str = "",
        max_results: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Autonomously discovers relevant candidates directly from LinkedIn's native People Search.
        Runs once or twice a day when queue is low (<5 leads), harvesting 10 candidates per search.
        Requires zero manual profile URLs from the user!
        """
        with self._lock:
            if not self.ensure_active():
                return []
            if not self.is_logged_in():
                add_log("WARN", "Not logged into LinkedIn. Cannot perform in-browser candidate discovery.")
                return []

            active_role = role or random.choice(config.target_roles or ["Software Engineer"])
            active_signal = signal or random.choice(config.target_signals or ["open to work"])
            query = f"{active_role} {active_signal}"
            encoded = urllib.parse.quote_plus(query)
            search_url = f"https://www.linkedin.com/search/results/people/?keywords={encoded}&origin=GLOBAL_SEARCH_HEADER"

            harvested = []
            try:
                add_log("INFO", f"🔍 Auto-discovering candidates on LinkedIn: '{query}'...")
                self.page.goto(search_url, timeout=40000, wait_until="domcontentloaded")
                time.sleep(random.uniform(3.5, 5.0))

                chk = self.check_for_checkpoint()
                if chk:
                    add_log("ERROR", f"🛑 CIRCUIT BREAKER: {chk}. Pausing search.")
                    return []

                # Gentle organic scrolling to trigger results hydration
                for _ in range(3):
                    self.page.mouse.wheel(0, random.randint(300, 600))
                    time.sleep(random.uniform(1.2, 2.2))

                # Extract candidate entity cards
                card_selectors = [
                    'li.reusable-search__entity-result-list__list-item',
                    'div.entity-result',
                    'div[data-chameleon-result-urn]'
                ]
                cards = []
                for sel in card_selectors:
                    found = self.page.query_selector_all(sel)
                    if found:
                        cards = found
                        break

                for card in cards[:max_results]:
                    try:
                        # Extract profile link
                        link_el = card.query_selector('a.app-aware-link[href*="/in/"], span.entity-result__title-text a')
                        if not link_el:
                            continue
                        raw_href = link_el.get_attribute("href") or ""
                        if "/in/" not in raw_href:
                            continue

                        clean_url = raw_href.split("?")[0].rstrip("/") + "/"

                        name_el = card.query_selector('span.entity-result__title-text a span[aria-hidden="true"], span.entity-result__title-text a')
                        name = name_el.inner_text().strip().split("\n")[0] if name_el else ""
                        if not name or "LinkedIn Member" in name:
                            continue

                        headline_el = card.query_selector('div.entity-result__primary-subtitle')
                        headline = headline_el.inner_text().strip() if headline_el else active_role

                        loc_el = card.query_selector('div.entity-result__secondary-subtitle')
                        location = loc_el.inner_text().strip() if loc_el else ""

                        candidate_data = {
                            "profile_url": clean_url,
                            "name": name,
                            "headline": headline,
                            "location": location,
                            "keyword": active_role,
                            "source": "linkedin_search"
                        }
                        harvested.append(candidate_data)

                        save_lead(
                            profile_url=clean_url,
                            name=name,
                            headline=headline,
                            location=location,
                            keyword=active_role,
                            source="linkedin_search"
                        )

                    except Exception:
                        continue

                add_log("INFO", f"🎯 Auto-discovery finished: Harvested {len(harvested)} fresh candidate leads from LinkedIn.")

            except Exception as e:
                add_log("WARN", f"Error during LinkedIn candidate auto-discovery: {str(e)[:120]}")

            return harvested

    def post_comment_to_discussion(
        self,
        post_data: Dict[str, Any],
        comment_text: str,
        dry_run: bool = True
    ) -> Dict[str, Any]:
        """
        Places a professional, authentic career advice comment under a matched LinkedIn post.
        Emulates realistic reading dwell (35-65s) and human typing with checkpoint safety.
        """
        post_id = post_data.get("post_id", "unknown")
        author = post_data.get("author", "LinkedIn Professional")
        post_text = post_data.get("content", "")
        keyword = post_data.get("matched_keyword", "interview prep")
        nav_url = post_data.get("url")

        if dry_run:
            msg = f"[DRY RUN] Would comment on LinkedIn post by {author}: '{comment_text[:60]}...'"
            add_log("INFO", msg)
            record_comment(
                post_id=post_id,
                post_url=nav_url,
                post_author=author,
                post_text=post_text,
                comment_text=comment_text,
                matched_keyword=keyword,
                mode="dry_run",
                status="success"
            )
            return {"success": True, "mode": "dry_run", "message": msg}

        with self._lock:
            if not self.ensure_active():
                err = "Could not activate LinkedIn browser controller"
                add_log("ERROR", err)
                record_comment(post_id, nav_url, author, post_text, comment_text, keyword, "live", "failed", err)
                return {"success": False, "message": err}

            if not self.is_logged_in():
                err = "Not logged into LinkedIn. Please run login_linkedin.bat first."
                add_log("ERROR", err)
                record_comment(post_id, nav_url, author, post_text, comment_text, keyword, "live", "failed", err)
                return {"success": False, "message": err, "error_type": "NOT_LOGGED_IN"}

            try:
                # Check for security challenge before proceeding
                chk = self.check_for_checkpoint()
                if chk:
                    add_log("ERROR", f"🛑 CIRCUIT BREAKER: {chk}. Aborting comment.")
                    record_comment(post_id, nav_url, author, post_text, comment_text, keyword, "live", "checkpoint_triggered", chk)
                    return {"success": False, "message": chk, "error_type": "SECURITY_CHECKPOINT"}

                add_log("INFO", f"Navigating to discussion: {nav_url}")
                self.page.goto(nav_url, timeout=40000, wait_until="domcontentloaded")
                time.sleep(random.uniform(3.0, 5.0))

                # Verify post is available
                try:
                    pre_body = (self.page.inner_text("body") or "").lower()[:2500]
                    if any(b in pre_body for b in ["this post cannot be displayed", "page not found", "this content isn't available"]):
                        err = f"LinkedIn post unavailable at {nav_url}"
                        add_log("WARN", err)
                        record_comment(post_id, nav_url, author, post_text, comment_text, keyword, "live", "failed", err)
                        return {"success": False, "message": err, "error_type": "POST_UNAVAILABLE"}
                except Exception:
                    pass

                # Human Reading Dwell Emulation (35s - 65s with natural micro-scrolls)
                dwell_time = random.uniform(config.min_read_dwell_seconds, config.max_read_dwell_seconds)
                add_log("INFO", f"Simulating reading post by {author} before commenting (dwell ~{int(dwell_time)}s)...")
                stages = [
                    (dwell_time * 0.25, 0),
                    (dwell_time * 0.30, random.randint(180, 280)),
                    (dwell_time * 0.25, random.randint(100, 180)),
                    (dwell_time * 0.20, -random.randint(60, 120))
                ]
                for st_t, wheel_y in stages:
                    time.sleep(st_t)
                    if wheel_y != 0:
                        try:
                            self.page.mouse.wheel(0, wheel_y)
                        except Exception:
                            pass

                # Check for checkpoint after navigation
                chk = self.check_for_checkpoint()
                if chk:
                    add_log("ERROR", f"🛑 CIRCUIT BREAKER: {chk}. Pausing engine.")
                    record_comment(post_id, nav_url, author, post_text, comment_text, keyword, "live", "checkpoint_triggered", chk)
                    return {"success": False, "message": chk, "error_type": "SECURITY_CHECKPOINT"}

                # Step A: Click comment toggle button if comment box is collapsed
                comment_toggle_selectors = [
                    'button[aria-label*="Comment" i]',
                    'button.comment-button',
                    'button:has-text("Comment")'
                ]
                for sel in comment_toggle_selectors:
                    btn = self.page.query_selector(sel)
                    if btn and btn.is_visible():
                        btn.click()
                        time.sleep(random.uniform(1.2, 2.2))
                        break

                # Step B: Locate rich editor textbox
                editor_selectors = [
                    'div.ql-editor[contenteditable="true"]',
                    'div[role="textbox"][contenteditable="true"]',
                    'div[aria-placeholder*="comment" i]',
                    'div.editor-content div[role="textbox"]'
                ]

                editor = None
                for sel in editor_selectors:
                    el = self.page.query_selector(sel)
                    if el and el.is_visible():
                        editor = el
                        break

                if not editor:
                    err = f"Could not find comment text editor on {nav_url}"
                    add_log("ERROR", err)
                    record_comment(post_id, nav_url, author, post_text, comment_text, keyword, "live", "failed", err)
                    return {"success": False, "message": err, "error_type": "EDITOR_NOT_FOUND"}

                editor.click()
                time.sleep(0.5)

                # Humanized typing emulation
                for ch in comment_text:
                    self.page.keyboard.type(ch)
                    time.sleep(random.uniform(0.018, 0.045))

                time.sleep(random.uniform(1.5, 2.5))

                # Step C: Locate and click Post button
                submit_selectors = [
                    'button.comments-comment-box__submit-button:not([disabled])',
                    'button[type="submit"]:has-text("Comment")',
                    'button.comments-comment-box__submit-button',
                    'button:has-text("Post"):not([disabled])'
                ]

                submit_btn = None
                for sel in submit_selectors:
                    btn = self.page.query_selector(sel)
                    if btn and btn.is_visible() and btn.get_attribute("disabled") is None:
                        submit_btn = btn
                        break

                if not submit_btn:
                    err = f"Could not find active submit button on {nav_url}"
                    add_log("ERROR", err)
                    record_comment(post_id, nav_url, author, post_text, comment_text, keyword, "live", "failed", err)
                    return {"success": False, "message": err, "error_type": "BUTTON_NOT_FOUND"}

                add_log("INFO", f"Submitting comment on LinkedIn post by {author}...")
                submit_btn.click()
                time.sleep(random.uniform(3.5, 5.5))

                # Step D: Confirm comment placement & check error toasts
                page_text_after = self.page.inner_text("body").lower()[:3500]
                if any(err_word in page_text_after for err_word in [
                    "unable to post comment", "action blocked", "restriction", "try again later"
                ]):
                    err = "Action restricted by LinkedIn. Pausing engine immediately."
                    add_log("ERROR", f"🛑 CIRCUIT BREAKER: {err}")
                    record_comment(post_id, nav_url, author, post_text, comment_text, keyword, "live", "action_restricted", err)
                    return {"success": False, "message": err, "error_type": "ACTION_RESTRICTED"}

                snippet = comment_text[:25].strip()
                in_dom = False
                for _ in range(3):
                    try:
                        if snippet and snippet in (self.page.inner_text("body") or ""):
                            in_dom = True
                            break
                    except Exception:
                        pass
                    time.sleep(1.5)

                if not in_dom:
                    err = f"LinkedIn comment submission could not be verified in DOM on {nav_url}"
                    add_log("WARN", err)
                    record_comment(post_id, nav_url, author, post_text, comment_text, keyword, "live", "failed", err)
                    return {"success": False, "message": err, "error_type": "UNVERIFIED_SUBMISSION"}

                add_log("SUCCESS", f"✅ Successfully posted comment on LinkedIn post by {author}!")
                record_comment(post_id, nav_url, author, post_text, comment_text, keyword, "live", "success")
                return {"success": True, "post_url": nav_url, "comment_text": comment_text}

            except Exception as ex:
                err = f"Exception placing comment on LinkedIn: {str(ex)[:150]}"
                add_log("ERROR", err)
                record_comment(post_id, nav_url, author, post_text, comment_text, keyword, "live", "failed", err)
                return {"success": False, "message": err}

    def outreach_to_candidate(
        self,
        profile_url: str,
        candidate_name: str = "",
        headline: str = "",
        dry_run: bool = True
    ) -> Dict[str, Any]:
        """
        Executes a safe candidate outreach action on LinkedIn:
        1. Emulates realistic reading dwell (20-45s) and human presence.
        2. Detects relationship:
           - 1st-degree connection -> Clicks 'Message' and delivers warm 1-on-1 direct DM.
           - 2nd/3rd-degree connection -> Clicks 'Connect', adds personalized note (<=180 chars).
        3. Enforces circuit breakers on weekly invitation limits or security challenges.
        """
        clean_url = profile_url.strip().split("?")[0].rstrip("/") + "/"

        # Check circuit breaker before touching browser
        chk = self.check_for_checkpoint()
        if chk:
            add_log("ERROR", f"🛑 CIRCUIT BREAKER: {chk}. Pausing outreach.")
            return {"success": False, "message": chk, "error_type": "SECURITY_CHECKPOINT"}

        if dry_run:
            should_add_note = getattr(config, "include_note", False)
            note_sample = generator.generate_connection_note(candidate_name, headline) if should_add_note else "(No note - direct invite)"
            dm_sample = generator.generate_direct_dm(candidate_name, headline)
            msg = f"[DRY RUN] Would evaluate {clean_url} ({candidate_name}): Connection: '{note_sample[:50]}' | DM: '{dm_sample[:50]}...'"
            add_log("INFO", msg)
            record_outreach_action(
                profile_url=clean_url,
                candidate_name=candidate_name,
                action_type="evaluated",
                message_text=note_sample,
                status="success",
                mode="dry_run"
            )
            update_lead_status(clean_url, outreach_status="dry_run_evaluated")
            return {"success": True, "mode": "dry_run", "message": msg}

        with self._lock:
            if not self.ensure_active():
                err = "Could not activate LinkedIn browser controller"
                add_log("ERROR", err)
                record_outreach_action(clean_url, candidate_name, "error", "", "failed", "live", err)
                return {"success": False, "message": err}

            if not self.is_logged_in():
                err = "Not logged into LinkedIn. Please run login_linkedin.bat first."
                add_log("ERROR", err)
                record_outreach_action(clean_url, candidate_name, "error", "", "failed", "live", err)
                return {"success": False, "message": err, "error_type": "NOT_LOGGED_IN"}

            try:
                add_log("INFO", f"Visiting candidate profile: {clean_url}")
                self.page.goto(clean_url, timeout=40000, wait_until="domcontentloaded")
                time.sleep(random.uniform(3.0, 5.0))

                # Check for security challenge after navigation
                chk = self.check_for_checkpoint()
                if chk:
                    add_log("ERROR", f"🛑 CIRCUIT BREAKER: {chk}. Pausing outreach immediately.")
                    record_outreach_action(clean_url, candidate_name, "checkpoint", "", "checkpoint_triggered", "live", chk)
                    return {"success": False, "message": chk, "error_type": "SECURITY_CHECKPOINT"}

                # Human Reading Dwell Emulation (20s - 45s with gentle scroll)
                dwell_time = random.uniform(config.outreach_dwell_min_seconds, config.outreach_dwell_max_seconds)
                add_log("INFO", f"Simulating reviewing {candidate_name}'s profile (dwell ~{int(dwell_time)}s)...")
                time.sleep(dwell_time * 0.4)
                try:
                    self.page.mouse.wheel(0, random.randint(250, 450))
                except Exception:
                    pass
                time.sleep(dwell_time * 0.6)

                # Extract live candidate name and headline from page
                parsed_headline = headline
                try:
                    name_el = self.page.query_selector('h1.inline, h1.text-heading-xlarge, div.ph5 h1')
                    if name_el:
                        parsed_name = name_el.inner_text().strip().split("\n")[0]
                        if parsed_name:
                            candidate_name = parsed_name
                    headline_el = self.page.query_selector('div.text-body-medium.break-words, div.ph5 div.text-body-medium')
                    if headline_el:
                        parsed_headline = headline_el.inner_text().strip()
                except Exception:
                    pass

                # ────────── OPEN-TO-WORK & EMPLOYED DISQUALIFIER SHIELD ──────────
                # Strictly target candidates actively seeking opportunities / #OpenToWork.
                # Skip currently employed professionals who lack an open-to-work signal.
                page_top_text = ""
                try:
                    main_el = self.page.query_selector("main")
                    if main_el:
                        page_top_text = main_el.inner_text().lower()[:3000]
                except Exception:
                    pass

                combined_check_text = (headline + " " + parsed_headline + " " + page_top_text).lower()

                has_open_badge = False
                try:
                    badge_el = self.page.query_selector('img[title*="Open to work" i], img[alt*="Open to work" i], div.pv-top-card-profile-picture--show-open-to-work, section:has-text("Open to work"), [data-view-name*="open_to_work"]')
                    if badge_el and badge_el.is_visible():
                        has_open_badge = True
                except Exception:
                    pass

                job_seeker_signals = [
                    "open to work", "#opentowork", "open for opportunit", "open to opportunit",
                    "seeking opportunit", "looking for opportunit", "actively seeking",
                    "actively looking", "looking for roles", "immediate joiner", "available for",
                    "available immediately", "seeking new roles", "in transition", "aspiring software",
                    "fresher seeking", "job seeker"
                ]
                has_text_signal = any(sig in combined_check_text for sig in job_seeker_signals)

                if not has_open_badge and not has_text_signal:
                    msg = f"Candidate {candidate_name} is currently employed or lacks an explicit 'Open to Work' signal. Skipping."
                    add_log("INFO", f"⏭️ SKIPPED: {msg}")
                    update_lead_status(clean_url, outreach_status="skipped_employed")
                    return {"success": False, "action": "skipped_employed", "message": msg}

                # ────────── SENIORITY & >3 YoE DISQUALIFIER SHIELD ──────────
                # Strictly target early-career / juniors / freshers / mid-level <= 3 YoE.
                # Exclude Senior, Lead, Principal, Architect, Director, Manager, or explicit >3 YoE.
                title_to_check = f"{headline} {parsed_headline}".lower()
                senior_title_patterns = [
                    r'\bsenior\b', r'\bsr\.?\b', r'\blead\b', r'\bprincipal\b', r'\bstaff\b',
                    r'\barchitect\b', r'\bdirector\b', r'\bmanager\b', r'\bvp\b', r'\bhead of\b',
                    r'\bchief\b', r'\bcto\b'
                ]
                has_senior_title = any(re.search(pat, title_to_check, re.IGNORECASE) for pat in senior_title_patterns)

                # Check for explicit >3 YoE claims in headline (e.g. "5+ years of experience", "4+ yoe", "5 yrs exp")
                yoe_patterns = [
                    r'\b(?:[4-9]|\d{2,})\+?\s*(?:years?|yrs?|yoe)\s+(?:of\s+)?(?:experience|exp|in\s+software|as\s+a)\b',
                    r'\b(?:[4-9]|\d{2,})\+?\s*(?:yoe|yrs?\s+exp)\b'
                ]
                has_high_yoe = any(re.search(pat, title_to_check, re.IGNORECASE) for pat in yoe_patterns)

                if has_senior_title or has_high_yoe:
                    msg = f"Candidate {candidate_name} has >3 YoE or senior title ({parsed_headline}). Skipping."
                    add_log("INFO", f"⏭️ SKIPPED: {msg}")
                    update_lead_status(clean_url, outreach_status="skipped_senior")
                    return {"success": False, "action": "skipped_senior", "message": msg}

                # Detect connection status from action buttons
                pending_btn = self.page.query_selector('main button:has-text("Pending"), main button[aria-label*="Pending" i], main span:has-text("Pending")')
                if pending_btn and pending_btn.is_visible():
                    msg = f"Connection request to {candidate_name} is already pending."
                    add_log("INFO", msg)
                    update_lead_status(clean_url, outreach_status="connect_sent", connection_status="pending")
                    return {"success": True, "action": "already_pending", "message": msg}

                # Check if 1st-degree connection (Direct Message button available in main profile card)
                is_1st_degree = False
                dist_badge = self.page.query_selector('main span.dist-value, main span:has-text("1st")')
                if dist_badge and "1st" in dist_badge.inner_text():
                    is_1st_degree = True

                # Dismiss any stray Premium InMail prompt if one was already open
                try:
                    premium_close = self.page.query_selector('div[role="dialog"]:has-text("with Premium") button[aria-label="Dismiss"], div.artdeco-modal:has-text("with Premium") button[aria-label="Dismiss"]')
                    if premium_close and premium_close.is_visible():
                        premium_close.click()
                        time.sleep(1.0)
                except Exception:
                    pass

                message_btn = None
                message_selectors = [
                    'main div.pvs-profile-actions button[aria-label^="Message "]',
                    'main div.pvs-profile-actions a[href*="/messaging/thread/"]',
                    'main div.pvs-profile-actions button:has-text("Message")',
                    'main section:has(h1) button[aria-label^="Message "]',
                    'main section:has(h1) button:has-text("Message")'
                ]
                for m_sel in message_selectors:
                    m_el = self.page.query_selector(m_sel)
                    if m_el and m_el.is_visible():
                        message_btn = m_el
                        break

                if is_1st_degree and message_btn and message_btn.is_visible():
                    counts = get_outreach_counts_today()
                    if counts.get("dms_today", 0) >= config.daily_dm_limit:
                        msg = f"Daily DM limit reached ({counts.get('dms_today', 0)}/{config.daily_dm_limit}). Skipping DM for {candidate_name}."
                        add_log("INFO", f"🛑 {msg}")
                        return {"success": False, "action": "daily_limit_reached", "message": msg}

                    # ────────── SCENARIO A: 1st Degree -> DIRECT DM ──────────
                    dm_text = generator.generate_direct_dm(candidate_name, headline)
                    add_log("INFO", f"Candidate {candidate_name} is a 1st-degree connection. Delivering direct DM...")

                    message_btn.click()
                    time.sleep(random.uniform(2.5, 4.0))

                    chat_box_selectors = [
                        'div.msg-form__contenteditable[contenteditable="true"]',
                        'div[role="textbox"][aria-label*="Write a message" i]',
                        'div[role="textbox"][contenteditable="true"]'
                    ]
                    chat_box = None
                    for sel in chat_box_selectors:
                        el = self.page.query_selector(sel)
                        if el and el.is_visible():
                            chat_box = el
                            break

                    if not chat_box:
                        err = f"Could not open message compose box for {candidate_name}"
                        add_log("WARN", err)
                        record_outreach_action(clean_url, candidate_name, "direct_dm", dm_text, "failed", "live", err)
                        return {"success": False, "message": err}

                    chat_box.click()
                    time.sleep(0.5)

                    for ch in dm_text:
                        self.page.keyboard.type(ch)
                        time.sleep(random.uniform(0.02, 0.045))

                    time.sleep(random.uniform(1.5, 2.5))

                    send_btn = self.page.query_selector('button.msg-form__send-button:not([disabled]), button[type="submit"]:has-text("Send")')
                    if send_btn and send_btn.is_visible():
                        send_btn.click()
                        time.sleep(random.uniform(2.5, 4.0))
                    else:
                        self.page.keyboard.press("Control+Enter")
                        time.sleep(random.uniform(2.0, 3.5))

                    add_log("SUCCESS", f"✅ Successfully delivered direct DM to {candidate_name}!")
                    record_outreach_action(clean_url, candidate_name, "direct_dm", dm_text, "success", "live")
                    update_lead_status(clean_url, outreach_status="dm_sent", connection_status="1st", dm_sent=dm_text)
                    return {"success": True, "action": "direct_dm", "candidate": candidate_name, "message": dm_text}

                # ────────── SCENARIO B: 2nd/3rd Degree -> CONNECT + NOTE ──────────
                counts = get_outreach_counts_today()
                if counts.get("connects_today", 0) >= config.daily_connect_limit:
                    msg = f"Daily connection limit reached ({counts.get('connects_today', 0)}/{config.daily_connect_limit}). Skipping connection request for {candidate_name}."
                    add_log("INFO", f"🛑 {msg}")
                    return {"success": False, "action": "daily_limit_reached", "message": msg}

                # STRICT SCOPING: All buttons MUST belong strictly to the candidate's top card in <main>.
                # We NEVER select buttons from <aside> (sidebar "People also viewed" / recommendations)!
                
                # Scroll back to the top of the profile to ensure action buttons are fully in view
                try:
                    self.page.evaluate("() => window.scrollTo(0, 0)")
                    time.sleep(1.0)
                except Exception:
                    pass

                connect_clicked = False

                # 1. First, check if there is a direct visible "Connect" button in the candidate's top card
                direct_connect_locators = [
                    self.page.locator('main section:has(h1) button:has-text("Connect")'),
                    self.page.locator('main div.pvs-profile-actions button:has-text("Connect")'),
                    self.page.locator('main section:has(h1) button[aria-label*="Connect with" i]'),
                    self.page.locator('main section:has(h1) button[aria-label*="Invite" i]'),
                    self.page.locator('div.pv-top-card button:has-text("Connect")'),
                    self.page.locator('div.pv-top-card button[aria-label*="Connect with" i]'),
                ]
                for d_loc in direct_connect_locators:
                    try:
                        if d_loc.count() > 0 and d_loc.first.is_visible():
                            d_loc.first.click()
                            connect_clicked = True
                            add_log("INFO", f"Clicked direct Connect button on {candidate_name}'s profile card.")
                            break
                    except Exception:
                        continue

                # 2. If NO direct Connect button, open the 'More' actions dropdown and click 'Connect'
                if not connect_clicked:
                    # Open the profile card More dropdown (avoiding the global top navigation More button)
                    more_opened = self.page.evaluate("""() => {
                        const btn = Array.from(document.querySelectorAll('button')).find(b => (b.innerText || '').trim() === 'More' && b.getBoundingClientRect().top > 80 && b.getBoundingClientRect().left < 650);
                        if (btn) {
                            btn.click();
                            return true;
                        }
                        return false;
                    }""")
                    time.sleep(1.2)

                    # Click Connect menu item inside the dropdown
                    connect_locators = [
                        self.page.locator('a[role="menuitem"]:has-text("Connect")'),
                        self.page.locator('[role="menuitem"]:has-text("Connect")'),
                        self.page.locator('.artdeco-dropdown__content a:has-text("Connect")'),
                        self.page.locator('.artdeco-dropdown__content [role="button"]:has-text("Connect")'),
                    ]
                    for cl in connect_locators:
                        try:
                            if cl.count() > 0 and cl.first.is_visible():
                                cl.first.click()
                                connect_clicked = True
                                add_log("INFO", f"Clicked Connect inside More dropdown for {candidate_name}.")
                                break
                        except Exception:
                            continue

                if not connect_clicked:
                    msg = f"Candidate {candidate_name} has restricted connection requests (Follow only)."
                    add_log("INFO", msg)
                    update_lead_status(clean_url, outreach_status="unreachable", connection_status="follow_only")
                    return {"success": False, "action": "unreachable", "message": msg}

                should_add_note = getattr(config, "include_note", False)
                note_text = ""
                if should_add_note:
                    add_log("INFO", f"Sending connection request with personalized note to {candidate_name}...")
                else:
                    add_log("INFO", f"Sending connection request (direct invite, no note) to {candidate_name}...")
                time.sleep(random.uniform(1.8, 2.5))

                # Step C: Check for 'How do you know [Name]?' prompt or email requirements
                for _ in range(5):
                    # Check for "How do you know [Name]?" prompt
                    hdyk = self.page.locator('button:has-text("Other"), [role="radio"]:has-text("Other")').first
                    try:
                        if hdyk.is_visible():
                            add_log("INFO", f"Resolving 'How do you know' prompt for {candidate_name}...")
                            hdyk.click()
                            time.sleep(0.8)
                            connect_next = self.page.locator('div[role="dialog"] button:has-text("Connect"), .artdeco-modal button:has-text("Connect")').first
                            if connect_next.is_visible():
                                connect_next.click()
                                time.sleep(1.8)
                    except Exception:
                        pass

                    # Check for email requirement
                    try:
                        email_req = self.page.locator('input[type="email"], input[name="email"], div[role="dialog"]:has-text("email to connect")').first
                        if email_req.is_visible():
                            add_log("INFO", f"Candidate {candidate_name} requires email address to connect. Skipping.")
                            close_btn = self.page.locator('button[aria-label="Dismiss"], button[aria-label="Close"]').first
                            if close_btn.is_visible():
                                close_btn.click()
                            update_lead_status(clean_url, outreach_status="unreachable", connection_status="email_required")
                            return {"success": False, "action": "unreachable", "message": "Email address required to connect"}
                    except Exception:
                        pass
                    time.sleep(0.5)

                # Step D: Handle note vs direct invite
                if should_add_note:
                    add_note_clicked = False
                    for _ in range(6):
                        an_locators = [
                            self.page.locator('a:has-text("Add a note")'),
                            self.page.locator('button:has-text("Add a note")'),
                            self.page.locator('[aria-label*="Add a note" i]'),
                        ]
                        for an in an_locators:
                            try:
                                if an.count() > 0 and an.first.is_visible():
                                    an.first.click()
                                    add_note_clicked = True
                                    add_log("INFO", f"Clicked 'Add a note' for {candidate_name}.")
                                    break
                            except Exception:
                                continue
                        if add_note_clicked:
                            break
                        time.sleep(0.5)

                    if add_note_clicked:
                        note_text = generator.generate_connection_note(candidate_name, headline)
                        note_editor = None
                        for _ in range(8):
                            ed_candidates = [
                                self.page.locator('div.tiptap.ProseMirror'),
                                self.page.locator('div.ProseMirror'),
                                self.page.locator('div[contenteditable="true"]'),
                                self.page.locator('textarea#custom-message'),
                                self.page.locator('textarea[name="message"]'),
                                self.page.locator('textarea'),
                            ]
                            for ed in ed_candidates:
                                try:
                                    if ed.count() > 0 and ed.first.is_visible():
                                        note_editor = ed.first
                                        break
                                except Exception:
                                    continue
                            if note_editor:
                                break
                            time.sleep(0.4)

                        if note_editor and note_editor.is_visible():
                            note_editor.click()
                            time.sleep(0.3)
                            for ch in note_text:
                                self.page.keyboard.type(ch)
                                time.sleep(random.uniform(0.012, 0.035))
                            time.sleep(random.uniform(0.8, 1.4))
                            add_log("INFO", f"Entered personalized invitation note for {candidate_name} ({len(note_text)} chars).")
                        else:
                            add_log("WARN", f"Note editor not accessible. Proceeding without note.")
                            should_add_note = False
                    else:
                        add_log("INFO", f"'Add a note' not available or note quota exhausted. Sending connection request without note.")
                        should_add_note = False

                # Step E: Click primary Send / Send without a note button
                send_clicked = False
                if not should_add_note:
                    # Look for 'Send without a note' or direct 'Send'
                    direct_send_locators = [
                        self.page.locator('button:has-text("Send without a note")'),
                        self.page.locator('button[aria-label*="Send without a note" i]'),
                        self.page.locator('.artdeco-modal button:has-text("Send without a note")'),
                        self.page.locator('.artdeco-modal__actionbar button:has-text("Send without a note")'),
                        self.page.locator('.artdeco-modal__actionbar button.artdeco-button--primary'),
                        self.page.locator('button.artdeco-button--primary:has-text("Send")'),
                        self.page.locator('button:has-text("Send"):not(:has-text("with note"))'),
                        self.page.locator('button[aria-label*="Send invitation" i]'),
                    ]
                    for s_loc in direct_send_locators:
                        try:
                            if s_loc.count() > 0 and s_loc.first.is_visible():
                                s_loc.first.click()
                                send_clicked = True
                                add_log("INFO", f"Clicked 'Send without a note' button for {candidate_name}.")
                                break
                        except Exception:
                            continue
                else:
                    send_locators = [
                        self.page.locator('button:has-text("Send"):not(:has-text("without"))'),
                        self.page.locator('button.artdeco-button--primary:has-text("Send")'),
                        self.page.locator('button[aria-label*="Send invitation" i]'),
                    ]
                    for s_loc in send_locators:
                        try:
                            if s_loc.count() > 0 and s_loc.first.is_visible():
                                s_loc.first.click()
                                send_clicked = True
                                add_log("INFO", f"Clicked Send invitation button for {candidate_name}.")
                                break
                        except Exception:
                            continue

                time.sleep(random.uniform(1.0, 2.0))
                if not send_clicked:
                    fallback_send = self.page.locator('.artdeco-modal__actionbar button.artdeco-button--primary, .artdeco-modal button:has-text("Send")').first
                    try:
                        if fallback_send.is_visible():
                            add_log("INFO", f"Clicking fallback modal Send button for {candidate_name}...")
                            fallback_send.click(force=True)
                            send_clicked = True
                    except Exception:
                        pass

                time.sleep(random.uniform(3.0, 4.5))

                # Step G: Confirm delivery & check for weekly limits
                page_text_after = self.page.inner_text("body").lower()[:3000]
                if any(phrase in page_text_after for phrase in [
                    "weekly invitation limit", "reached the limit", "unable to send invitation", "try again next week"
                ]):
                    err = "🛑 WEEKLY INVITATION LIMIT REACHED. Triggering Circuit Breaker to protect account."
                    add_log("ERROR", err)
                    record_outreach_action(clean_url, candidate_name, "connection_request", note_text if note_text else "(No note - direct invite)", "rate_limited", "live", err)
                    update_lead_status(clean_url, outreach_status="rate_limited")
                    return {"success": False, "action": "rate_limited", "error_type": "WEEKLY_LIMIT_REACHED", "message": err}

                # Verify profile button switched to "Pending"
                invitation_confirmed = False
                for _ in range(6):
                    p_loc = self.page.locator('main button:has-text("Pending"), main span:has-text("Pending")').first
                    try:
                        if p_loc.is_visible():
                            invitation_confirmed = True
                            break
                    except Exception:
                        pass
                    time.sleep(0.5)

                if not invitation_confirmed:
                    # Check if modal closed cleanly as secondary confirmation
                    modal_closed = not self.page.locator('.artdeco-modal').first.is_visible()
                    if modal_closed:
                        invitation_confirmed = True

                if not invitation_confirmed:
                    err = f"Invitation confirmation not verified for {candidate_name}"
                    add_log("WARN", err)
                    return {"success": False, "message": err}

                if note_text:
                    add_log("SUCCESS", f"✅ Confirmed: Successfully sent connection request + personalized note to {candidate_name}!")
                else:
                    add_log("SUCCESS", f"✅ Confirmed: Successfully sent connection request (direct invite, no note) to {candidate_name}!")

                record_outreach_action(clean_url, candidate_name, "connection_request", note_text if note_text else "(No note - direct invite)", "success", "live")
                update_lead_status(clean_url, outreach_status="connect_sent", connection_status="2nd_or_3rd", note_sent=note_text if note_text else None)
                return {"success": True, "action": "connection_request", "candidate": candidate_name, "note": note_text}

            except Exception as ex:
                err = f"Exception during outreach to {candidate_name}: {str(ex)[:150]}"
                add_log("ERROR", err)
                record_outreach_action(clean_url, candidate_name, "outreach", "", "failed", "live", err)
                return {"success": False, "message": err}


controller = LinkedInBrowserController()

