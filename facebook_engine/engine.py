import os
import glob
import time
import random
import threading
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List

from .config import config
from .database import (
    add_log, get_stats, get_posts_today_count,
    get_comments_today_count, has_image_been_posted,
    is_post_commented
)
from .browser_controller import controller
from .comment_generator import generator


class FacebookEngine:
    """
    Autonomous orchestration engine for Facebook career & interview discussion engagement:
    1. Discovers and comments on active job search & interview prep discussions matching keywords.
    2. Focuses exclusively on discussion comments (standalone posts disabled/optional).
    3. Enforces strict human-cadence delays, persistent SQLite quotas, and anti-ban circuit breakers.
    """

    def __init__(self):
        self.state: str = "stopped"  # stopped | running | paused
        self.activity: str = "Idle"
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self.posts_today: int = get_posts_today_count()
        self.comments_today: int = get_comments_today_count()
        self.last_action_time: Optional[float] = None

    def get_status(self) -> Dict[str, Any]:
        """Returns real-time status of the Facebook automation engine."""
        self.posts_today = get_posts_today_count()
        self.comments_today = get_comments_today_count()
        is_enabled = getattr(config, "enabled", False)
        return {
            "state": self.state if is_enabled else "disabled",
            "activity": self.activity if is_enabled else "Disabled (Account banned by Meta Real Name Policy)",
            "enabled": is_enabled,
            "posts_today": 0,
            "comments_today": self.comments_today,
            "daily_post_limit": 0,
            "daily_comment_limit": config.daily_comment_limit,
            "target_groups": config.target_groups,
            "target_keywords": config.target_keywords,
            "engine_mode": "comments",
            "warmup_mode": config.warmup_mode,
            "dry_run": config.dry_run,
            "attach_image": config.attach_image,
            "browser_active": controller.is_alive(),
        }

    def start(self):
        """Starts the background Facebook automation loop."""
        if not getattr(config, "enabled", False):
            add_log("WARN", "Facebook engine is disabled in .env (account banned/restricted). Start aborted for safety.")
            return
        if self.state == "running":
            return
        self._stop_event.clear()
        self.state = "running"
        self.activity = "Starting"
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="FacebookEngineWorker")
        self._thread.start()
        add_log("INFO", "Facebook Copilot growth engine worker thread launched.")

    def stop(self):
        """Stops the Facebook automation engine cleanly."""
        was_running = (self.state == "running")
        self.state = "stopped"
        self.activity = "Stopping"
        self._stop_event.set()
        controller.stop()
        self.activity = "Idle"
        if was_running:
            add_log("INFO", "Facebook Copilot growth engine stopped.")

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
        Evaluates configured 24H scheduled rest windows (e.g. 8H rest in two 4H blocks).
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
        target_group: str,
        post_text: str,
        author: str,
        keyword: str,
        dry_run: Optional[bool] = None
    ) -> Dict[str, Any]:
        """Manually triggers a contextual comment under a discussion."""
        is_dry = config.dry_run if dry_run is None else dry_run

        comments_today = get_comments_today_count()
        if comments_today >= config.daily_comment_limit and not is_dry:
            warn = f"Daily comment limit reached ({comments_today}/{config.daily_comment_limit}). Blocked for safety."
            add_log("WARN", f"🛡️ {warn}")
            return {"success": False, "message": warn, "error_type": "DAILY_LIMIT_REACHED"}

        active_target = target_group or "feed"
        scanned = []
        if not is_dry:
            scanned = controller.scan_group_discussions(
                target_group=active_target,
                keywords=[keyword] if keyword else config.target_keywords,
                max_results=1
            )

        if scanned:
            target_post = scanned[0]
            real_author = target_post["author"]
            real_text = target_post["content"]
            real_kw = target_post["matched_keyword"]
            add_log("INFO", f"Live discussion matched: '{real_text[:60]}...' by {real_author}")
            comment_text = generator.generate(real_text, real_author, real_kw)
            post_data = target_post
        elif is_dry:
            comment_text = generator.generate(post_text, author, keyword)
            post_data = {
                "post_id": f"manual_{int(time.time())}",
                "author": author,
                "content": post_text,
                "matched_keyword": keyword,
                "element_index": 0,
                "url": target_group
            }
        else:
            msg = "No suitable discussion matched keyword filters on target feed/group. Comment skipped to avoid irrelevant or unmoderated posts."
            add_log("WARN", f"⚠️ {msg}")
            if self.state != "running":
                controller.stop()
            return {"success": False, "message": msg, "error_type": "NO_MATCHING_POSTS"}

        res = controller.post_comment_to_discussion(
            target_group=target_group,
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
        """Main autonomous worker loop: comments on group & search discussions."""
        add_log("INFO", f"Facebook Copilot engine started (mode={config.engine_mode}). Destinations: {config.target_groups}")
        add_log("INFO", "🛡️ Meta Real Identity Check: Ensure your active Facebook personal profile uses a real individual human name and has 2FA enabled, as required by Meta's Real Identity Policy.")

        while not self._stop_event.is_set():
            try:
                # 1. 24H Scheduled Rest Windows (e.g. two 4H blocks = 8H total rest)
                rest_check = self._check_scheduled_rest()
                if rest_check:
                    secs_to_sleep, block_tag = rest_check
                    h_sleep = secs_to_sleep // 3600
                    m_sleep = (secs_to_sleep % 3600) // 60
                    self.activity = f"Scheduled rest window ({block_tag}). Resting {h_sleep}h {m_sleep}m..."
                    add_log("INFO", f"🌙 Scheduled 4H rest window ({block_tag}) active. Engine resting {h_sleep}h {m_sleep}m.")
                    if not self._sleep_with_cancel(secs_to_sleep):
                        break
                    continue

                comments_today = get_comments_today_count()
                if comments_today < config.daily_comment_limit:
                    cycle_comments_placed = 0
                    destinations = list(config.target_groups)

                    # Dynamic search rotation across career keywords
                    search_keywords = list(config.target_keywords)
                    random.shuffle(search_keywords)
                    active_searches = search_keywords[:3] if destinations == ["feed"] else [None]

                    for grp in destinations:
                        if self._stop_event.is_set():
                            break
                        if get_comments_today_count() >= config.daily_comment_limit:
                            break

                        for search_kw in active_searches:
                            if self._stop_event.is_set():
                                break
                            if get_comments_today_count() >= config.daily_comment_limit:
                                break

                            scan_target = f"search:{search_kw}" if search_kw else grp
                            kw_list = [search_kw] if search_kw else config.target_keywords
                            self.activity = f"Scanning {grp} for discussions ({search_kw or config.target_keywords[:2]})..."
                            discussions = controller.scan_group_discussions(
                                target_group=scan_target,
                                keywords=kw_list,
                                max_results=3
                            )

                            for post in discussions:
                                if self._stop_event.is_set():
                                    break
                                if get_comments_today_count() >= config.daily_comment_limit:
                                    break

                                p_author = post["author"]
                                p_url = post.get("url")
                                p_id = post.get("post_id", "")

                                # Pre-flight check: Skip if already commented
                                if is_post_commented(p_id, p_url):
                                    add_log("INFO", f"Skipping Facebook post by {p_author} - already commented.")
                                    continue

                                p_text = post["content"]
                                p_kw = post["matched_keyword"]

                                self.activity = f"Generating reply for {p_author}..."
                                reply_text = generator.generate(p_text, p_author, p_kw)

                                is_dry = config.dry_run
                                self.activity = f"Commenting on post by {p_author} ({'DRY RUN' if is_dry else 'LIVE'})..."
                                res = controller.post_comment_to_discussion(
                                    target_group=grp,
                                    post_data=post,
                                    comment_text=reply_text,
                                    dry_run=is_dry
                                )

                                # Circuit breaker check
                                if res.get("error_type") in ("RATE_LIMITED", "ACCOUNT_BLOCKED") and config.circuit_breaker_enabled:
                                    self.state = "paused"
                                    self.activity = "Circuit Breaker Active: Commenting restricted on Facebook. Paused immediately."
                                    add_log("ERROR", "🛑 CIRCUIT BREAKER TRIGGERED: Commenting restricted. Engine paused.")
                                    break

                                if res.get("error_type") == "NOT_LOGGED_IN":
                                    self.state = "paused"
                                    self.activity = "Authentication required. Please run login_facebook.bat."
                                    add_log("ERROR", "🛑 Login required. Engine paused.")
                                    break

                                if res.get("success"):
                                    cycle_comments_placed += 1
                                    self.comments_today = get_comments_today_count()
                                    self.last_action_time = time.time()
                                    add_log("SUCCESS", f"Facebook comment placed for {p_author}! ({self.comments_today}/{config.daily_comment_limit} today)")

                                    # Pacing delay between comments
                                    delay = random.randint(config.min_delay_seconds, config.max_delay_seconds)
                                    self.activity = f"Cooldown: waiting {delay}s ({delay//60}m) before next discussion"
                                    add_log("INFO", f"Human pacing delay: sleeping {delay}s before next comment.")
                                    if not self._sleep_with_cancel(delay):
                                        break
                                else:
                                    self._sleep_with_cancel(random.randint(6, 12))

                            if self.state == "paused":
                                break
                            if cycle_comments_placed > 0:
                                break

                            # Pacing between search queries to avoid triggering anti-bot classifiers
                            if not discussions:
                                search_pause = random.randint(45, 90)
                                self.activity = f"No discussions on '{search_kw}'. Waiting {search_pause}s..."
                                if not self._sleep_with_cancel(search_pause):
                                    break

                        if self.state == "paused":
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
                    self.activity = f"Daily comment quota fulfilled ({c_today}/{config.daily_comment_limit}). Resting {hrs}h {mins}m until next UTC day."
                    add_log("INFO", f"Daily comment quota fulfilled. Resting {hrs}h {mins}m.")
                    self._sleep_with_cancel(seconds_until_midnight)
                    continue

                # Session Batch Rest (After placing e.g. 4 comments, rest for ~40m)
                if cycle_comments_placed >= getattr(config, "session_comments_limit", 4):
                    session_cooldown = random.randint(config.session_cooldown_seconds, config.session_cooldown_seconds + 300)
                    mins = session_cooldown // 60
                    self.activity = f"Session break: resting {mins}m after {cycle_comments_placed} comments..."
                    add_log("INFO", f"Human session rest active ({cycle_comments_placed} comments placed). Sleeping {mins} mins.")
                    cycle_comments_placed = 0
                    if not self._sleep_with_cancel(session_cooldown):
                        break

                # Rest between discovery sweeps
                if cycle_comments_placed > 0:
                    sweep_rest = random.randint(180, 300)
                    self.activity = f"Resting between discussion discovery sweeps ({sweep_rest//60}m)..."
                else:
                    sweep_rest = random.randint(60, 90)
                    self.activity = f"No fresh discussions in cycle. Retrying with new keywords in {sweep_rest}s..."

                if not self._sleep_with_cancel(sweep_rest):
                    break

            except Exception as e:
                add_log("ERROR", f"Unhandled error in Facebook loop: {str(e)[:150]}")
                self.activity = f"Error: {str(e)[:50]}"
                if not self._sleep_with_cancel(60):
                    break

        self.activity = "Idle"
        if self.state != "paused":
            self.state = "stopped"


engine = FacebookEngine()
