import time
import random
import threading
from datetime import datetime, timezone
from typing import Optional, Dict, Any

try:
    from .config import config
    from .database import (
        is_tweet_processed, save_post, update_post_status,
        save_comment, get_daily_comment_count, add_log,
        is_user_restricted, has_replied_to_author_recently,
        get_consecutive_image_comments_count,
        get_pending_drafts, get_pending_draft_count,
        get_draft_by_id, update_comment_status,
        mark_draft_approved, get_approved_drafts
    )
    from .comment_generator import generator
    from .browser_controller import browser_controller
    from .media_manager import get_media_image_to_post
except (ImportError, ValueError):
    from config import config
    from database import (
        is_tweet_processed, save_post, update_post_status,
        save_comment, get_daily_comment_count, add_log,
        is_user_restricted, has_replied_to_author_recently,
        get_consecutive_image_comments_count,
        get_pending_drafts, get_pending_draft_count,
        get_draft_by_id, update_comment_status,
        mark_draft_approved, get_approved_drafts
    )
    from comment_generator import generator
    from browser_controller import browser_controller
    from media_manager import get_media_image_to_post


class AutomationEngine:
    def __init__(self):
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self.state = "stopped"  # "stopped", "running", "paused"
        self.current_activity = "Idle"
        self.last_run_time: Optional[float] = None

    def get_status(self) -> Dict[str, Any]:
        return {
            "state": self.state,
            "activity": self.current_activity,
            "dry_run": config.dry_run,
            "require_approval": getattr(config, "require_approval", True),
            "pending_drafts": get_pending_draft_count(),
            "daily_limit": config.daily_comment_limit,
            "comments_today": get_daily_comment_count(),
            "browser_active": browser_controller.is_running
        }

    def start(self):
        if self.state == "running":
            return
        self._stop_event.clear()
        self._wake_event.clear()
        self.state = "running"
        self.current_activity = "Initializing X Copilot engine..."
        add_log("INFO", "X Copilot automation engine started")
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self):
        if self.state == "stopped":
            return
        self.current_activity = "Stopping..."
        self._stop_event.set()
        self._wake_event.set()
        add_log("INFO", "X Copilot automation engine stopping...")
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=4.0)
        self.state = "stopped"
        self.current_activity = "Idle (Stopped)"
        add_log("INFO", "X Copilot automation engine stopped")

    def wake(self):
        """Wakes up the engine from pacing sleeps to immediately process approved drafts."""
        self._wake_event.set()

    def approve_draft(self, comment_id: int, edited_text: Optional[str] = None) -> Dict[str, Any]:
        """Marks draft as approved in database and triggers background worker to post it."""
        ok = mark_draft_approved(comment_id, edited_text)
        if not ok:
            return {"success": False, "message": f"Draft #{comment_id} not found or already processed."}

        add_log("INFO", f"✅ Draft #{comment_id} approved by user. Queued for background posting to X.")
        if self.state != "running":
            self.start()
        else:
            self.wake()
        return {"success": True, "message": f"Draft #{comment_id} approved! Posting in background..."}

    def dismiss_draft(self, comment_id: int) -> Dict[str, Any]:
        """Dismisses/rejects a pending draft so it won't be posted."""
        draft = get_draft_by_id(comment_id)
        if not draft:
            return {"success": False, "message": f"Draft #{comment_id} not found."}
        update_comment_status(comment_id, status="dismissed")
        if draft.get("tweet_id"):
            update_post_status(draft["tweet_id"], status="dismissed")
        add_log("INFO", f"Draft #{comment_id} for @{draft.get('author')} dismissed by user.")
        return {"success": True, "message": f"Draft #{comment_id} dismissed."}

    def _sleep_with_cancel(self, seconds: float) -> bool:
        steps = int(seconds * 2)
        for _ in range(steps):
            if self._stop_event.is_set():
                return False
            if self._wake_event.is_set():
                self._wake_event.clear()
                return True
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

    def _run_loop(self):
        self.current_activity = "Starting browser session..."
        try:
            if not browser_controller.start():
                self.state = "stopped"
                self.current_activity = "Browser launch failed. Engine halted."
                add_log("ERROR", "Engine stopped due to browser startup failure.")
                return

            account_info = browser_controller.check_account_status()
            if account_info.get("logged_in"):
                add_log("INFO", "✅ Connected X session verified: Logged in and active.")
            else:
                add_log("WARN", f"⚠️ X session check: {account_info.get('status')} - {account_info.get('message')}")

            if account_info.get("status") in ("suspended", "locked"):
                self.state = "paused"
                self.current_activity = f"HALTED: Account {account_info.get('status')}. Run login_x.bat."
                add_log("ERROR", f"CRITICAL: X account requires intervention ({account_info.get('message')}).")
                return

            session_comments_count = 0
            session_target = random.randint(2, max(2, config.session_comments_limit))

            while not self._stop_event.is_set():
                try:
                    # ── 0. Priority: Process Any User-Approved Drafts First ───
                    approved_drafts = get_approved_drafts()
                    if approved_drafts:
                        for draft in approved_drafts:
                            if self._stop_event.is_set():
                                break
                            draft_id = draft["id"]
                            author = draft["author"]
                            tweet_id = draft["tweet_id"]
                            reply_text = draft["reply_text"]
                            post_url = draft.get("post_url") or f"https://x.com/{author}/status/{tweet_id}"
                            should_use_image = bool(draft.get("image_attached"))
                            image_path = get_media_image_to_post() if should_use_image else None

                            update_comment_status(draft_id, status="posting")
                            self.current_activity = f"Posting approved draft #{draft_id} to @{author}..."
                            add_log("INFO", f"🚀 Posting approved draft #{draft_id} to @{author} on X...")

                            result = browser_controller.post_reply(
                                tweet_id=tweet_id,
                                tweet_url=post_url,
                                reply_text=reply_text,
                                image_path=image_path,
                                dry_run=config.dry_run
                            )

                            if result.get("success"):
                                update_comment_status(draft_id, status="success")
                                update_post_status(tweet_id, status="replied")
                                add_log("SUCCESS", f"✅ Successfully posted approved reply to @{author} on X!")
                                session_comments_count += 1
                                self._sleep_with_cancel(random.randint(18, 30))
                            else:
                                err = result.get("message", "Post failed")
                                update_comment_status(draft_id, status="failed", error_message=err)
                                add_log("WARN", f"Failed posting draft #{draft_id}: {err}")
                                self._sleep_with_cancel(random.randint(6, 12))
                        continue

                    # 1. 24H Scheduled Rest Windows (e.g. two 4H blocks = 8H total rest)
                    rest_check = self._check_scheduled_rest()
                    if rest_check:
                        secs_to_sleep, block_tag = rest_check
                        h_sleep = secs_to_sleep // 3600
                        m_sleep = (secs_to_sleep % 3600) // 60
                        self.current_activity = f"Scheduled rest window ({block_tag}). Resting {h_sleep}h {m_sleep}m..."
                        add_log("INFO", f"🌙 Scheduled 4H rest window ({block_tag}) active. Engine resting {h_sleep}h {m_sleep}m.")
                        if not self._sleep_with_cancel(secs_to_sleep):
                            break
                        continue

                    comments_today = get_daily_comment_count()
                    if comments_today >= config.daily_comment_limit:
                        self.current_activity = f"Daily limit reached ({comments_today}/{config.daily_comment_limit}). Cooldown active."
                        add_log("WARN", f"Daily quota reached ({comments_today}). Pausing 30m.")
                        if not self._sleep_with_cancel(1800):
                            break
                        continue

                    keywords = config.target_keywords
                    if not keywords:
                        self.current_activity = "No target keywords configured."
                        if not self._sleep_with_cancel(10):
                            break
                        continue

                    # Select 2-3 randomized keywords per cycle to prevent search spam / rate limits
                    kw_pool = list(keywords)
                    random.shuffle(kw_pool)
                    active_keywords = kw_pool[:3]

                    for keyword in active_keywords:
                        if self._stop_event.is_set():
                            break

                        self.current_activity = f"Searching career posts for: '{keyword}'"
                        posts = browser_controller.search_tweets(keyword, max_results=6)
                        if not posts:
                            self._sleep_with_cancel(random.randint(8, 14))

                        seen_authors_in_cycle = set()
                        for post in posts:
                            if self._stop_event.is_set():
                                break

                            tweet_id = post["tweet_id"]
                            author = post["author"]
                            content = post["content"]
                            url = post["url"]

                            # Deduplicate authors within the same scan batch to prevent multi-replying to threads
                            norm_author = (author or "").strip().lower().replace("@", "")
                            if norm_author in seen_authors_in_cycle:
                                continue
                            seen_authors_in_cycle.add(norm_author)

                            if is_tweet_processed(tweet_id):
                                continue

                            # Bot / Aggregator handle shield (avoid spam magnet accounts)
                            spam_magnet_handles = ["jobs", "jobcorner", "btc", "crypto", "usmle", "hindi", "news", "alert", "portal", "hiringbot", "airdrop"]
                            if any(term in norm_author for term in spam_magnet_handles):
                                save_post(tweet_id, author, content, keyword, url, status="ignored_bot_account")
                                continue

                            # Negative keywords check
                            content_lower = content.lower()
                            if any(neg in content_lower for neg in config.negative_keywords):
                                save_post(tweet_id, author, content, keyword, url, status="ignored")
                                continue

                            if is_user_restricted(author):
                                save_post(tweet_id, author, content, keyword, url, status="ignored_restricted")
                                continue

                            # Avoid replying to own account or same user twice within 24h
                            clean_author = (author or "").strip().lower().replace("@", "")
                            if clean_author in ("copilot", "myinterviewcopilot"):
                                save_post(tweet_id, author, content, keyword, url, status="ignored_self")
                                continue

                            if has_replied_to_author_recently(author, hours=24):
                                save_post(tweet_id, author, content, keyword, url, status="ignored_author_cooldown")
                                continue

                            # Organic reading simulation: read 20% without replying
                            if random.random() < 0.20:
                                save_post(tweet_id, author, content, keyword, url, status="browsed_only")
                                dwell_pause = random.randint(15, 30)
                                self.current_activity = f"Simulating reading post by @{author} ({dwell_pause}s)..."
                                self._sleep_with_cancel(dwell_pause)
                                continue

                            save_post(tweet_id, author, content, keyword, url, status="scanned")
                            add_log("INFO", f"Targeting discussion {tweet_id} by @{author} ({post.get('reply_count', 0)} replies)")

                            self.current_activity = f"Generating contextual reply for @{author}..."
                            reply_text = generator.generate(content, author, keyword)

                            if not reply_text:
                                add_log("INFO", f"Skipping off-topic or filtered discussion {tweet_id} by @{author}")
                                update_post_status(tweet_id, status="ignored_irrelevant")
                                continue

                            # Cadence check
                            should_attach_image = False
                            if config.attach_image:
                                consecutive_images = get_consecutive_image_comments_count()
                                if consecutive_images < config.image_ratio_cadence:
                                    should_attach_image = True
                            image_path = get_media_image_to_post() if should_attach_image else None

                            # ── Human-in-the-Loop Approval Queue Check ──────────
                            if getattr(config, "require_approval", True):
                                current_pending = get_pending_draft_count()
                                queue_limit = getattr(config, "draft_queue_limit", 10)
                                if current_pending >= queue_limit:
                                    self.current_activity = f"Approval queue full ({current_pending}/{queue_limit}). Waiting for review..."
                                    add_log("INFO", f"Approval queue reached limit ({current_pending} drafts). Pausing new scans until reviewed on dashboard.")
                                    self._sleep_with_cancel(60)
                                    break

                                # Save draft to database for dashboard review
                                comment_id = save_comment(
                                    tweet_id=tweet_id,
                                    author=author,
                                    reply_text=reply_text,
                                    mode="review",
                                    status="pending_approval",
                                    image_attached=1 if should_attach_image else 0
                                )
                                update_post_status(tweet_id, status="queued_for_review")
                                add_log("INFO", f"✍️ Draft reply for @{author} queued for your review on dashboard (Draft #{comment_id})")
                                self.current_activity = f"Queued draft #{comment_id} for @{author}. Waiting for approval on dashboard."
                                self._sleep_with_cancel(random.randint(6, 12))
                                continue

                            self.current_activity = f"Replying to @{author} ({'DRY RUN' if config.dry_run else 'LIVE'})..."
                            result = browser_controller.post_reply(
                                tweet_id=tweet_id,
                                tweet_url=url,
                                reply_text=reply_text,
                                image_path=image_path,
                                dry_run=config.dry_run
                            )

                            # If replies are restricted by author or already replied, mark post appropriately without cluttering comment errors
                            if not result.get("success") and result.get("reason") in ("restricted", "already_replied"):
                                new_post_status = "ignored_restricted" if result.get("reason") == "restricted" else "replied"
                                update_post_status(tweet_id, status=new_post_status)
                                self._sleep_with_cancel(random.randint(4, 8))
                                continue

                            status = "success" if result["success"] else "failed"
                            mode = "dry_run" if config.dry_run else "live"
                            error_msg = result.get("message") if not result["success"] else None
                            was_image_used = 1 if result.get("image_attached") else 0

                            save_comment(tweet_id, author, reply_text, mode, status, error_msg, image_attached=was_image_used)
                            update_post_status(tweet_id, status="replied" if result["success"] else status)

                            if result["success"]:
                                session_comments_count += 1
                                if session_comments_count >= session_target:
                                    session_cooldown = random.randint(config.session_cooldown_seconds, config.session_cooldown_seconds + 300)
                                    mins = session_cooldown // 60
                                    self.current_activity = f"Session break: cooling down {mins}m..."
                                    add_log("INFO", f"Organic session rest active ({session_comments_count} replies). Sleeping {mins} mins.")
                                    session_comments_count = 0
                                    session_target = random.randint(2, max(2, config.session_comments_limit))
                                    if not self._sleep_with_cancel(session_cooldown):
                                        break
                                else:
                                    delay = random.randint(config.min_delay_seconds, config.max_delay_seconds)
                                    self.current_activity = f"Pacing cooldown: waiting {delay}s..."
                                    add_log("INFO", f"Pacing delay: waiting {delay}s.")
                                    if not self._sleep_with_cancel(delay):
                                        break
                            else:
                                self._sleep_with_cancel(random.randint(8, 15))

                        if self.state == "paused":
                            break

                    if not self._sleep_with_cancel(random.randint(60, 120)):
                        break

                except Exception as ex_inner:
                    add_log("ERROR", f"X loop error: {str(ex_inner)[:100]}")
                    if not self._sleep_with_cancel(30):
                        break

        except Exception as e:
            add_log("ERROR", f"Unhandled error in X loop: {str(e)[:150]}")
        finally:
            self.activity = "Idle"
            if self.state != "paused":
                self.state = "stopped"


engine = AutomationEngine()

