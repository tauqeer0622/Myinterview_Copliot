import os
import time
import random
import threading
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List

from .config import config
from .database import (
    add_log, get_stats, get_comments_today_count,
    is_post_commented, is_author_recently_commented,
    get_outreach_counts_today, get_pending_leads
)
from .browser_controller import controller
from .comment_generator import generator
from .scraper import scraper


class LinkedInEngine:
    """
    Autonomous orchestration engine for LinkedIn career & interview discussion engagement:
    1. Discovers and comments on active job search & interview prep posts matching keywords.
    2. Uses the 50-message curated career advice pool (zero token burn, anti-repetition protection, optional LLM).
    3. Enforces strict human-cadence delays (6-12 min pacing), conservative daily limit (8/day),
       author cooldown (7 days), and checkpoint circuit breakers.
    """

    def __init__(self):
        self.state: str = "stopped"  # stopped | running | paused
        self.activity: str = "Idle"
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self.comments_today: int = get_comments_today_count()
        self.last_action_time: Optional[float] = None

    def get_status(self) -> Dict[str, Any]:
        """Returns real-time status of the LinkedIn automation engine."""
        self.comments_today = get_comments_today_count()
        outreach_counts = get_outreach_counts_today()
        return {
            "state": self.state,
            "activity": self.activity,
            "engine_mode": getattr(config, "engine_mode", "outreach"),
            "comments_today": self.comments_today,
            "daily_comment_limit": config.daily_comment_limit,
            "connects_today": outreach_counts.get("connects_today", 0),
            "daily_connect_limit": config.daily_connect_limit,
            "dms_today": outreach_counts.get("dms_today", 0),
            "daily_dm_limit": config.daily_dm_limit,
            "total_actions_today": outreach_counts.get("total_actions_today", 0),
            "target_roles": config.target_roles,
            "warmup_mode": config.warmup_mode,
            "dry_run": config.dry_run,
            "browser_active": controller.is_alive(),
        }

    def start(self):
        """Starts the background LinkedIn automation loop."""
        if self.state == "running":
            return
        self._stop_event.clear()
        self.state = "running"
        self.activity = "Starting"
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="LinkedInEngineWorker")
        self._thread.start()
        add_log("INFO", "LinkedIn Copilot growth engine worker launched.")

    def stop(self):
        """Stops the LinkedIn automation engine cleanly."""
        was_running = (self.state == "running")
        self.state = "stopped"
        self.activity = "Stopping"
        self._stop_event.set()
        controller.stop()
        self.activity = "Idle"
        if was_running:
            add_log("INFO", "LinkedIn Copilot growth engine stopped.")

    def _sleep_with_cancel(self, seconds: float) -> bool:
        """Sleeps in small increments, returning False if cancelled."""
        steps = int(seconds * 2)
        for _ in range(steps):
            if self._stop_event.is_set():
                return False
            time.sleep(0.5)
        return True

    def _check_scheduled_rest(self) -> Optional[tuple]:
        """
        Evaluates configured 24H scheduled rest windows.
        Returns (seconds_to_sleep, block_label) if resting, else None.
        """
        if not getattr(config, "rest_schedule_enabled", False):
            return None
        now = datetime.now()
        curr_min = now.hour * 60 + now.minute
        for b in getattr(config, "rest_blocks", []):
            try:
                s_str, e_str = b.split("-")
                sh, sm = map(int, s_str.split(":"))
                eh, em = map(int, e_str.split(":"))
                s_min = sh * 60 + sm
                e_min = eh * 60 + em
                if s_min <= curr_min < e_min:
                    mins_left = e_min - curr_min
                    secs = mins_left * 60 - now.second + random.randint(15, 60)
                    return (max(60, secs), b)
                elif s_min > e_min:
                    if curr_min >= s_min or curr_min < e_min:
                        mins_left = (1440 - curr_min) + e_min if curr_min >= s_min else e_min - curr_min
                        secs = mins_left * 60 - now.second + random.randint(15, 60)
                        return (max(60, secs), b)
            except Exception:
                pass
        return None

    def comment_single_discussion(
        self,
        post_text: str,
        author: str,
        keyword: str,
        dry_run: Optional[bool] = None
    ) -> Dict[str, Any]:
        """Manually triggers a contextual comment under a LinkedIn post."""
        is_dry = config.dry_run if dry_run is None else dry_run

        comments_today = get_comments_today_count()
        if comments_today >= config.daily_comment_limit and not is_dry:
            warn = f"Daily LinkedIn comment limit reached ({comments_today}/{config.daily_comment_limit}). Blocked for safety."
            add_log("WARN", f"🛡️ {warn}")
            return {"success": False, "message": warn, "error_type": "DAILY_LIMIT_REACHED"}

        scanned = []
        if not is_dry:
            scanned = controller.scan_discussions(
                keywords=[keyword] if keyword else config.target_keywords,
                max_results=1
            )

        if scanned:
            target_post = scanned[0]
            real_author = target_post["author"]
            real_text = target_post["content"]
            real_kw = target_post["matched_keyword"]
            add_log("INFO", f"Live LinkedIn discussion matched: '{real_text[:60]}...' by {real_author}")
            comment_text = generator.generate(real_text, real_author, real_kw)
            post_data = target_post
        elif is_dry:
            comment_text = generator.generate(post_text, author, keyword)
            post_data = {
                "post_id": f"urn:li:activity:manual_{int(time.time())}",
                "author": author,
                "content": post_text,
                "matched_keyword": keyword,
                "url": "https://www.linkedin.com/feed/"
            }
        else:
            msg = "No suitable LinkedIn discussion matched keyword filters. Comment skipped."
            add_log("WARN", f"⚠️ {msg}")
            if self.state != "running":
                controller.stop()
            return {"success": False, "message": msg, "error_type": "NO_MATCHING_POSTS"}

        res = controller.post_comment_to_discussion(
            post_data=post_data,
            comment_text=comment_text,
            dry_run=is_dry
        )
        if res.get("success"):
            self.comments_today = get_comments_today_count()
            self.last_action_time = time.time()
        if self.state != "running":
            controller.stop()
        return res

    def _run_loop(self):
        """Main autonomous worker loop: routes to outreach or discussion commenting based on engine_mode."""
        if getattr(config, "engine_mode", "outreach") == "outreach":
            self._run_outreach_loop()
            return

        add_log("INFO", f"LinkedIn Copilot growth engine started (daily limit: {config.daily_comment_limit}).")

        while not self._stop_event.is_set():
            try:
                # 1. Check Working-Hours Rest Windows
                rest_check = self._check_scheduled_rest()
                if rest_check:
                    secs_to_sleep, block_tag = rest_check
                    h_sleep = secs_to_sleep // 3600
                    m_sleep = (secs_to_sleep % 3600) // 60
                    self.activity = f"Scheduled rest window ({block_tag}). Resting {h_sleep}h {m_sleep}m..."
                    add_log("INFO", f"🌙 Scheduled rest window ({block_tag}) active. LinkedIn engine resting {h_sleep}h {m_sleep}m.")
                    if not self._sleep_with_cancel(secs_to_sleep):
                        break
                    continue

                comments_today = get_comments_today_count()
                if comments_today < config.daily_comment_limit:
                    cycle_comments_placed = 0

                    kw_pool = list(config.target_keywords)
                    random.shuffle(kw_pool)
                    active_keywords = kw_pool[:3]

                    for kw in active_keywords:
                        if self._stop_event.is_set():
                            break
                        if get_comments_today_count() >= config.daily_comment_limit:
                            break

                        self.activity = f"Scanning LinkedIn discussions for '{kw}'..."
                        discussions = controller.scan_discussions(
                            keywords=[kw],
                            max_results=3
                        )

                        seen_authors_in_cycle = set()
                        for post in discussions:
                            if self._stop_event.is_set():
                                break
                            if get_comments_today_count() >= config.daily_comment_limit:
                                break

                            p_author = post["author"]
                            p_text = post["content"]
                            p_kw = post["matched_keyword"]

                            # Deduplicate authors within the same cycle
                            clean_author = (p_author or "").strip().lower()
                            if clean_author in seen_authors_in_cycle:
                                continue
                            seen_authors_in_cycle.add(clean_author)

                            # Organic reading simulation: read 25% without replying
                            if random.random() < 0.25:
                                dwell_pause = random.randint(20, 35)
                                self.activity = f"Simulating reading post by {p_author} ({dwell_pause}s)..."
                                self._sleep_with_cancel(dwell_pause)
                                continue

                            self.activity = f"Generating reply for {p_author}..."
                            reply_text = generator.generate(p_text, p_author, p_kw)

                            is_dry = config.dry_run
                            self.activity = f"Commenting on post by {p_author} ({'DRY RUN' if is_dry else 'LIVE'})..."
                            res = controller.post_comment_to_discussion(
                                post_data=post,
                                comment_text=reply_text,
                                dry_run=is_dry
                            )

                            # Circuit breaker check
                            if res.get("error_type") in ("SECURITY_CHECKPOINT", "ACTION_RESTRICTED") and config.circuit_breaker_enabled:
                                self.state = "paused"
                                self.activity = f"Circuit Breaker Active: {res.get('message', 'Security checkpoint detected')}. Paused immediately."
                                add_log("ERROR", f"🛑 CIRCUIT BREAKER TRIGGERED: {res.get('message')}. Engine paused.")
                                break

                            if res.get("error_type") == "NOT_LOGGED_IN":
                                self.state = "paused"
                                self.activity = "Authentication required. Please run login_linkedin.bat."
                                add_log("ERROR", "🛑 LinkedIn login required. Engine paused.")
                                break

                            if res.get("success"):
                                cycle_comments_placed += 1
                                self.comments_today = get_comments_today_count()
                                self.last_action_time = time.time()
                                add_log("SUCCESS", f"LinkedIn comment placed for {p_author}! ({self.comments_today}/{config.daily_comment_limit} today)")

                                # Human pacing delay between comments (6 to 12 minutes)
                                delay = random.randint(config.min_delay_seconds, config.max_delay_seconds)
                                self.activity = f"Cooldown: waiting {delay}s ({delay//60}m) before next LinkedIn discussion"
                                add_log("INFO", f"Human pacing delay: sleeping {delay}s before next comment.")
                                if not self._sleep_with_cancel(delay):
                                    break
                            else:
                                self._sleep_with_cancel(random.randint(10, 20))

                        if self.state == "paused":
                            break
                        if cycle_comments_placed > 0:
                            break

                    if self.state == "paused":
                        while self.state == "paused" and not self._stop_event.is_set():
                            time.sleep(5)
                        continue

                # Quota rest cycle
                c_today = get_comments_today_count()
                if c_today >= config.daily_comment_limit:
                    now = datetime.now(timezone.utc)
                    seconds_until_midnight = ((24 - now.hour - 1) * 3600) + ((60 - now.minute - 1) * 60) + (60 - now.second) + 300
                    hrs = seconds_until_midnight // 3600
                    mins = (seconds_until_midnight % 3600) // 60
                    self.activity = f"Daily LinkedIn comment quota fulfilled ({c_today}/{config.daily_comment_limit}). Resting {hrs}h {mins}m until next UTC day."
                    add_log("INFO", f"Daily LinkedIn comment quota fulfilled. Resting {hrs}h {mins}m.")
                    self._sleep_with_cancel(seconds_until_midnight)
                    continue

                # Session Batch Rest (After placing 2 comments, rest for ~45m)
                if cycle_comments_placed >= getattr(config, "session_comments_limit", 2):
                    session_cooldown = random.randint(config.session_cooldown_seconds, config.session_cooldown_seconds + 300)
                    mins = session_cooldown // 60
                    self.activity = f"Session break: resting {mins}m after {cycle_comments_placed} comments..."
                    add_log("INFO", f"Human session rest active ({cycle_comments_placed} LinkedIn comments placed). Sleeping {mins} mins.")
                    cycle_comments_placed = 0
                    if not self._sleep_with_cancel(session_cooldown):
                        break

                # Rest between discovery sweeps
                if cycle_comments_placed > 0:
                    sweep_rest = random.randint(240, 420)
                    self.activity = f"Resting between discussion sweeps ({sweep_rest//60}m)..."
                else:
                    sweep_rest = random.randint(90, 150)
                    self.activity = f"No fresh discussions in cycle. Retrying in {sweep_rest}s..."

                if not self._sleep_with_cancel(sweep_rest):
                    break

            except Exception as e:
                add_log("ERROR", f"Unhandled error in LinkedIn loop: {str(e)[:150]}")
                self.activity = f"Error: {str(e)[:50]}"
                if not self._sleep_with_cancel(60):
                    break

        self.activity = "Idle"
        if self.state != "paused":
            self.state = "stopped"

    def _run_outreach_loop(self):
        """
        Main autonomous outreach loop:
        1. Checks working-hours schedule (rests during nights/early mornings).
        2. Evaluates daily action caps (max 15 connects/day, max 25 DMs/day).
        3. Replenishes candidate leads out-of-band via Google X-Ray Dorking if queue is low.
        4. Navigates to candidate profile, detects relationship (1st-degree -> direct DM; 2nd/3rd -> connect + note).
        5. Enforces human pacing (3 to 7 mins delay) and batch cooldowns (35-50 mins after 3 actions).
        """
        add_log("INFO", f"LinkedIn Outreach Engine active (Cap: {config.daily_connect_limit} connects/day, {config.daily_dm_limit} DMs/day, dry_run={config.dry_run}).")

        while not self._stop_event.is_set():
            try:
                # 1. Check Working-Hours Rest Windows
                rest_check = self._check_scheduled_rest()
                if rest_check:
                    secs_to_sleep, block_tag = rest_check
                    h_sleep = secs_to_sleep // 3600
                    m_sleep = (secs_to_sleep % 3600) // 60
                    self.activity = f"Scheduled rest window ({block_tag}). Resting {h_sleep}h {m_sleep}m..."
                    add_log("INFO", f"🌙 Scheduled rest window ({block_tag}) active. Outreach engine resting {h_sleep}h {m_sleep}m.")
                    if not self._sleep_with_cancel(secs_to_sleep):
                        break
                    continue

                # 2. Check Daily Action Budgets
                counts = get_outreach_counts_today()
                connects_today = counts.get("connects_today", 0)
                dms_today = counts.get("dms_today", 0)

                if connects_today >= config.daily_connect_limit and dms_today >= config.daily_dm_limit:
                    now = datetime.now(timezone.utc)
                    secs_until_midnight = ((24 - now.hour - 1) * 3600) + ((60 - now.minute - 1) * 60) + (60 - now.second) + 300
                    hrs = secs_until_midnight // 3600
                    mins = (secs_until_midnight % 3600) // 60
                    self.activity = f"Daily outreach quota fulfilled ({connects_today} connects, {dms_today} DMs). Resting {hrs}h {mins}m until next day."
                    add_log("INFO", f"Daily outreach quota fulfilled ({connects_today}/{config.daily_connect_limit} connects, {dms_today}/{config.daily_dm_limit} DMs). Resting {hrs}h {mins}m.")
                    self._sleep_with_cancel(secs_until_midnight)
                    continue

                # 3. Check Pending Lead Queue
                pending_leads = get_pending_leads(limit=10)
                if not pending_leads:
                    if getattr(config, "auto_harvest", False):
                        self.activity = "Queue empty. Auto-discovering candidate leads..."
                        add_log("INFO", "Queue empty. Initiating candidate discovery...")
                        
                        # 1. Zero-risk out-of-band discovery first (Serper.dev X-Ray or targets.txt)
                        scraper.harvest_candidates(max_leads=20)

                        # 2. Fallback to native in-browser LinkedIn search only if queue is still empty
                        if not get_pending_leads(limit=1) and controller.is_logged_in():
                            controller.harvest_candidates_from_search(max_results=10)

                        pending_leads = get_pending_leads(limit=10)
                    else:
                        # Auto-harvesting is disabled: check targets.txt
                        scraper.ingest_targets_file()
                        pending_leads = get_pending_leads(limit=10)

                    if not pending_leads:
                        self.activity = "Lead queue is empty. Add profile URLs to targets.txt."
                        add_log("INFO", "Lead queue empty and auto-harvesting disabled. Add targets to targets.txt to proceed.")
                        self._sleep_with_cancel(600)
                        continue

                # If connection limit is reached, check if we have any 1st-degree leads to DM
                if connects_today >= config.daily_connect_limit:
                    pending_1st = [l for l in pending_leads if l.get("connection_status") in ("1st", "connected")]
                    if not pending_1st:
                        now = datetime.now(timezone.utc)
                        secs_until_midnight = ((24 - now.hour - 1) * 3600) + ((60 - now.minute - 1) * 60) + (60 - now.second) + 300
                        hrs = secs_until_midnight // 3600
                        mins = (secs_until_midnight % 3600) // 60
                        self.activity = f"Daily connect quota reached ({connects_today}/{config.daily_connect_limit}). Resting {hrs}h {mins}m."
                        add_log("INFO", f"Daily connection quota reached ({connects_today}/{config.daily_connect_limit}). No 1st-degree DMs pending. Resting {hrs}h {mins}m.")
                        self._sleep_with_cancel(secs_until_midnight)
                        continue

                cycle_actions = 0
                for lead in pending_leads:
                    if self._stop_event.is_set():
                        break

                    counts = get_outreach_counts_today()
                    connects_today = counts.get("connects_today", 0)
                    dms_today = counts.get("dms_today", 0)

                    if connects_today >= config.daily_connect_limit and dms_today >= config.daily_dm_limit:
                        break

                    conn_status = lead.get("connection_status", "")
                    if connects_today >= config.daily_connect_limit and conn_status not in ("1st", "connected"):
                        continue

                    profile_url = lead["profile_url"]
                    c_name = lead.get("name") or ""
                    c_headline = lead.get("headline") or ""

                    self.activity = f"Evaluating candidate {c_name or profile_url} ({'DRY RUN' if config.dry_run else 'LIVE'})..."
                    res = controller.outreach_to_candidate(
                        profile_url=profile_url,
                        candidate_name=c_name,
                        headline=c_headline,
                        dry_run=config.dry_run
                    )

                    # Circuit breaker check
                    if res.get("error_type") in ("SECURITY_CHECKPOINT", "WEEKLY_LIMIT_REACHED", "ACTION_RESTRICTED"):
                        self.state = "paused"
                        self.activity = f"Circuit Breaker Active: {res.get('message')}. Paused immediately."
                        add_log("ERROR", f"🛑 CIRCUIT BREAKER TRIGGERED: {res.get('message')}. Engine paused to protect account.")
                        break

                    if res.get("error_type") == "NOT_LOGGED_IN":
                        self.state = "paused"
                        self.activity = "Authentication required. Please run login_linkedin.bat."
                        add_log("ERROR", "🛑 LinkedIn login required. Engine paused.")
                        break

                    if res.get("success"):
                        cycle_actions += 1
                        self.last_action_time = time.time()

                        # Human pacing delay between candidate interactions (3 to 7 mins)
                        delay = random.randint(config.outreach_min_delay_seconds, config.outreach_max_delay_seconds)
                        self.activity = f"Cooldown: waiting {delay}s ({delay//60}m) before next candidate interaction"
                        add_log("INFO", f"Human pacing delay: sleeping {delay}s before next candidate action.")
                        if not self._sleep_with_cancel(delay):
                            break
                    else:
                        self._sleep_with_cancel(random.randint(15, 30))

                    # Session Batch Rest (After 3 actions, rest 30-45 mins)
                    if cycle_actions >= 3:
                        cooldown = random.randint(1800, 2700)
                        mins = cooldown // 60
                        self.activity = f"Session break: resting {mins}m after {cycle_actions} candidate actions..."
                        add_log("INFO", f"Human session rest active. Sleeping {mins} mins.")
                        cycle_actions = 0
                        if not self._sleep_with_cancel(cooldown):
                            break

                if self.state == "paused":
                    while self.state == "paused" and not self._stop_event.is_set():
                        time.sleep(5)
                    continue

                # Short rest between sweeps
                self._sleep_with_cancel(random.randint(60, 120))

            except Exception as e:
                add_log("ERROR", f"Unhandled error in LinkedIn outreach loop: {str(e)[:150]}")
                self.activity = f"Error: {str(e)[:50]}"
                if not self._sleep_with_cancel(60):
                    break

        self.activity = "Idle"
        if self.state != "paused":
            self.state = "stopped"

    def outreach_single_candidate(
        self,
        profile_url: str,
        name: str = "",
        headline: str = "",
        dry_run: Optional[bool] = None
    ) -> Dict[str, Any]:
        """Manually triggers outreach for a single candidate profile."""
        is_dry = config.dry_run if dry_run is None else dry_run
        return controller.outreach_to_candidate(
            profile_url=profile_url,
            candidate_name=name,
            headline=headline,
            dry_run=is_dry
        )


engine = LinkedInEngine()

