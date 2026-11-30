"""
main.py - Unified Multi-Platform Copilot Growth Engine Server & Dashboard
Provides a modern Web Dashboard on http://localhost:8080 with Admin Authentication,
platform controls, live visual browser login launchers, telemetry, and audit logs.
"""

import os
import sys
import time
import hmac
import hashlib
import asyncio
import logging
import subprocess
from aiohttp import web

# Reconfigure console output on Windows
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
logger = logging.getLogger("CopilotServer")

# Import engines
try:
    import facebook_engine
except Exception as ex_fb:
    facebook_engine = None
    logger.warning("Could not load facebook_engine: %s", ex_fb)

try:
    import x_engine
except Exception as ex_x:
    x_engine = None
    logger.warning("Could not load x_engine: %s", ex_x)

try:
    import reddit_engine
except Exception as ex_red:
    reddit_engine = None
    logger.warning("Could not load reddit_engine: %s", ex_red)

try:
    import linkedin_engine
except Exception as ex_li:
    linkedin_engine = None
    logger.warning("Could not load linkedin_engine: %s", ex_li)

try:
    import discord_engine
except Exception as ex_dc:
    discord_engine = None
    logger.warning("Could not load discord_engine: %s", ex_dc)

try:
    import telegram_engine
except Exception as ex_tg:
    telegram_engine = None
    logger.warning("Could not load telegram_engine: %s", ex_tg)

try:
    import instagram_engine
except Exception as ex_ig:
    instagram_engine = None
    logger.warning("Could not load instagram_engine: %s", ex_ig)

try:
    from curated_comments import CURATED_JOB_INTERVIEW_COMMENTS
except Exception:
    CURATED_JOB_INTERVIEW_COMMENTS = []

DASHBOARD_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dashboard.html")
DISCORD_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "discord_communities.html")
TELEGRAM_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "telegram_communities.html")
TELEGRAM_SUPERGROUPS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "telegram_supergroups.html")
PORT = int(os.getenv("PORT", "8080"))
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")
AUTH_SECRET = hashlib.sha256(ADMIN_PASSWORD.encode()).hexdigest()

CORS_HEADERS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, Authorization",
}


def generate_token(password: str) -> str:
    return hmac.new(AUTH_SECRET.encode(), password.encode(), hashlib.sha256).hexdigest()


def verify_token(token: str) -> bool:
    expected = generate_token(ADMIN_PASSWORD)
    return hmac.compare_digest(token, expected)


class DashboardServer:
    def __init__(self):
        self.app = web.Application()
        self._setup_routes()

    def _setup_routes(self):
        # Web UI
        self.app.router.add_get("/", self.handle_index)

        # Auth
        self.app.router.add_post("/api/auth/login", self.handle_auth_login)
        self.app.router.add_get("/api/auth/check", self.handle_auth_check)
        self.app.router.add_post("/api/auth/logout", self.handle_auth_logout)

        # Status & Batch controls
        self.app.router.add_get("/api/status", self.handle_status)
        self.app.router.add_post("/api/start-all", self.handle_start_all)
        self.app.router.add_post("/api/stop-all", self.handle_stop_all)

        # 𝕏 (Twitter)
        self.app.router.add_post("/api/x/start", self.handle_x_start)
        self.app.router.add_post("/api/x/stop", self.handle_x_stop)
        self.app.router.add_post("/api/x/reply-now", self.handle_x_reply_now)
        self.app.router.add_post("/api/x/browser/open-login", self.handle_x_open_login)
        self.app.router.add_get("/api/x/logs", self.handle_x_logs)
        self.app.router.add_get("/api/x/comments", self.handle_x_comments)
        self.app.router.add_get("/api/x/pending-drafts", self.handle_x_pending_drafts)
        self.app.router.add_post("/api/x/approve-draft", self.handle_x_approve_draft)
        self.app.router.add_post("/api/x/dismiss-draft", self.handle_x_dismiss_draft)

        # Facebook
        self.app.router.add_post("/api/facebook/start", self.handle_fb_start)
        self.app.router.add_post("/api/facebook/stop", self.handle_fb_stop)
        self.app.router.add_post("/api/facebook/comment-now", self.handle_fb_comment_now)
        self.app.router.add_post("/api/facebook/browser/open-login", self.handle_fb_open_login)
        self.app.router.add_get("/api/facebook/logs", self.handle_fb_logs)
        self.app.router.add_get("/api/facebook/comments", self.handle_fb_comments)

        # Reddit
        self.app.router.add_post("/api/reddit/start", self.handle_reddit_start)
        self.app.router.add_post("/api/reddit/stop", self.handle_reddit_stop)
        self.app.router.add_get("/api/reddit/pending-drafts", self.handle_reddit_pending_drafts)
        self.app.router.add_post("/api/reddit/approve-draft", self.handle_reddit_approve_draft)
        self.app.router.add_post("/api/reddit/dismiss-draft", self.handle_reddit_dismiss_draft)
        self.app.router.add_post("/api/reddit/comment-now", self.handle_reddit_comment_now)
        self.app.router.add_post("/api/reddit/post-now", self.handle_reddit_post_now)
        self.app.router.add_post("/api/reddit/browser/open-login", self.handle_reddit_open_login)
        self.app.router.add_get("/api/reddit/logs", self.handle_reddit_logs)
        self.app.router.add_get("/api/reddit/comments", self.handle_reddit_comments)
        self.app.router.add_get("/api/reddit/posts", self.handle_reddit_posts)

        # LinkedIn
        self.app.router.add_post("/api/linkedin/start", self.handle_linkedin_start)
        self.app.router.add_post("/api/linkedin/stop", self.handle_linkedin_stop)
        self.app.router.add_post("/api/linkedin/harvester/start", self.handle_linkedin_harvester_start)
        self.app.router.add_post("/api/linkedin/harvester/stop", self.handle_linkedin_harvester_stop)
        self.app.router.add_post("/api/linkedin/comment-now", self.handle_linkedin_comment_now)
        self.app.router.add_post("/api/linkedin/outreach-now", self.handle_linkedin_outreach_now)
        self.app.router.add_post("/api/linkedin/harvest-now", self.handle_linkedin_harvest_now)
        self.app.router.add_post("/api/linkedin/browser/open-login", self.handle_linkedin_open_login)
        self.app.router.add_get("/api/linkedin/logs", self.handle_linkedin_logs)
        self.app.router.add_get("/api/linkedin/comments", self.handle_linkedin_comments)
        self.app.router.add_get("/api/linkedin/leads", self.handle_linkedin_leads)
        self.app.router.add_get("/api/linkedin/outreach-actions", self.handle_linkedin_outreach_actions)

        # Instagram
        self.app.router.add_post("/api/instagram/start", self.handle_instagram_start)
        self.app.router.add_post("/api/instagram/stop", self.handle_instagram_stop)
        self.app.router.add_post("/api/instagram/comment-now", self.handle_instagram_comment_now)
        self.app.router.add_post("/api/instagram/browser/open-login", self.handle_instagram_open_login)
        self.app.router.add_get("/api/instagram/logs", self.handle_instagram_logs)
        self.app.router.add_get("/api/instagram/comments", self.handle_instagram_comments)
        self.app.router.add_get("/api/instagram/webhook", self.handle_instagram_webhook_get)
        self.app.router.add_post("/api/instagram/webhook", self.handle_instagram_webhook_post)
        self.app.router.add_get("/api/instagram/auto-dms", self.handle_instagram_auto_dms)
        self.app.router.add_post("/api/instagram/test-auto-dm", self.handle_instagram_test_auto_dm)

        # Curated comments
        self.app.router.add_get("/api/curated-comments", self.handle_curated_comments)

        # Discord Communities Directory
        self.app.router.add_get("/discord", self.handle_discord)
        self.app.router.add_get("/communities", self.handle_discord)

        # Telegram Communities Directory
        self.app.router.add_get("/telegram", self.handle_telegram)
        self.app.router.add_get("/tg", self.handle_telegram)
        self.app.router.add_get("/supergroups", self.handle_telegram_supergroups)
        self.app.router.add_get("/tg-supergroups", self.handle_telegram_supergroups)

        # Discord Candidate Harvester
        self.app.router.add_post("/api/discord/start", self.handle_discord_start)
        self.app.router.add_post("/api/discord/stop", self.handle_discord_stop)
        self.app.router.add_post("/api/discord/scrape-now", self.handle_discord_scrape_now)
        self.app.router.add_post("/api/discord/browser/open-login", self.handle_discord_open_login)
        self.app.router.add_get("/api/discord/stats", self.handle_discord_stats)
        self.app.router.add_get("/api/discord/leads", self.handle_discord_leads)
        self.app.router.add_get("/api/discord/users", self.handle_discord_users)
        self.app.router.add_get("/api/discord/logs", self.handle_discord_logs)

        # Discord Safeguarded 2-Step DM Outreach
        self.app.router.add_post("/api/discord/outreach/start", self.handle_dc_outreach_start)
        self.app.router.add_post("/api/discord/outreach/stop", self.handle_dc_outreach_stop)
        self.app.router.add_post("/api/discord/outreach/test-now", self.handle_dc_outreach_test)
        self.app.router.add_get("/api/discord/outreach/list", self.handle_dc_outreach_list)

        # Telegram Candidate Harvester
        self.app.router.add_post("/api/telegram/start", self.handle_telegram_start)
        self.app.router.add_post("/api/telegram/stop", self.handle_telegram_stop)
        self.app.router.add_post("/api/telegram/open-login", self.handle_telegram_open_login)
        self.app.router.add_get("/api/telegram/stats", self.handle_telegram_stats)
        self.app.router.add_get("/api/telegram/leads", self.handle_telegram_leads)
        self.app.router.add_get("/api/telegram/logs", self.handle_telegram_logs)
        self.app.router.add_get("/api/telegram/export", self.handle_telegram_export)

        # Telegram Safeguarded 2-Step DM Outreach
        self.app.router.add_post("/api/telegram/outreach/start", self.handle_tg_outreach_start)
        self.app.router.add_post("/api/telegram/outreach/stop", self.handle_tg_outreach_stop)
        self.app.router.add_post("/api/telegram/outreach/test-now", self.handle_tg_outreach_test)
        self.app.router.add_post("/api/telegram/outreach/open-login", self.handle_tg_outreach_login)
        self.app.router.add_get("/api/telegram/outreach/list", self.handle_tg_outreach_list)

    async def handle_index(self, request):
        if os.path.exists(DASHBOARD_PATH):
            with open(DASHBOARD_PATH, "r", encoding="utf-8") as f:
                return web.Response(text=f.read(), content_type="text/html")
        return web.Response(text="Dashboard HTML not found.", status=404)

    async def handle_discord(self, request):
        if os.path.exists(DISCORD_PATH):
            with open(DISCORD_PATH, "r", encoding="utf-8") as f:
                return web.Response(text=f.read(), content_type="text/html")
        return web.Response(text="Discord communities directory not found.", status=404)

    async def handle_telegram(self, request):
        if os.path.exists(TELEGRAM_PATH):
            with open(TELEGRAM_PATH, "r", encoding="utf-8") as f:
                return web.Response(text=f.read(), content_type="text/html")
        return web.Response(text="Telegram communities directory not found.", status=404)

    async def handle_telegram_supergroups(self, request):
        if os.path.exists(TELEGRAM_SUPERGROUPS_PATH):
            with open(TELEGRAM_SUPERGROUPS_PATH, "r", encoding="utf-8") as f:
                return web.Response(text=f.read(), content_type="text/html")
        return web.Response(text="Telegram supergroups directory not found.", status=404)

    # ── Authentication Handlers ───────────────────────────────────────────────
    async def handle_auth_login(self, request):
        try:
            data = await request.json()
            pwd = str(data.get("password", "")).strip()
            if not pwd:
                return web.json_response({"error": "Password required"}, status=400, headers=CORS_HEADERS)

            valid = hmac.compare_digest(pwd, ADMIN_PASSWORD) or hmac.compare_digest(pwd.lower(), ADMIN_PASSWORD.lower())
            if not valid:
                logger.warning("Failed admin login attempt from %s", request.remote or "unknown")
                return web.json_response({"error": "Invalid admin password."}, status=401, headers=CORS_HEADERS)

            token = generate_token(ADMIN_PASSWORD)
            logger.info("Admin login successful from %s", request.remote or "unknown")
            resp = web.json_response({"success": True, "token": token}, headers=CORS_HEADERS)
            resp.set_cookie("auth_token", token, max_age=86400 * 7, httponly=False, samesite="Lax")
            return resp
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500, headers=CORS_HEADERS)

    async def handle_auth_check(self, request):
        auth_header = request.headers.get("Authorization", "")
        token = auth_header.replace("Bearer ", "").strip() if "Bearer " in auth_header else request.cookies.get("auth_token", "")
        is_valid = bool(token and verify_token(token))
        return web.json_response({"authenticated": is_valid}, headers=CORS_HEADERS)

    async def handle_auth_logout(self, request):
        resp = web.json_response({"success": True, "message": "Logged out"}, headers=CORS_HEADERS)
        resp.del_cookie("auth_token")
        return resp

    _status_cache = None
    _status_cache_time = 0

    def _collect_status_sync(self):
        now = time.time()
        if self._status_cache and (now - self._status_cache_time < 3.0):
            return self._status_cache

        data = {
            "facebook": facebook_engine.engine.get_status() if (facebook_engine and hasattr(facebook_engine, "engine")) else {"state": "not_loaded"},
            "x": x_engine.engine.get_status() if (x_engine and hasattr(x_engine, "engine")) else {"state": "not_loaded"},
            "reddit": reddit_engine.engine.get_status() if (reddit_engine and hasattr(reddit_engine, "engine")) else {"state": "not_loaded"},
            "linkedin": linkedin_engine.engine.get_status() if (linkedin_engine and hasattr(linkedin_engine, "engine")) else {"state": "not_loaded"},
            "linkedin_harvester": linkedin_engine.harvester_engine.get_status() if (linkedin_engine and hasattr(linkedin_engine, "harvester_engine")) else {"state": "not_loaded"},
            "instagram": instagram_engine.engine.get_status() if (instagram_engine and hasattr(instagram_engine, "engine")) else {"state": "not_loaded"},
            "discord": discord_engine.engine.get_status() if (discord_engine and hasattr(discord_engine, "engine")) else {"state": "not_loaded"},
            "discord_outreach": discord_engine.discord_outreach_instance.get_status() if (discord_engine and hasattr(discord_engine, "discord_outreach_instance")) else {"state": "not_loaded"},
            "telegram": telegram_engine.telegram_engine_instance.get_status() if (telegram_engine and hasattr(telegram_engine, "telegram_engine_instance")) else {"state": "not_loaded"},
            "telegram_outreach": telegram_engine.telegram_outreach_instance.get_status() if (telegram_engine and hasattr(telegram_engine, "telegram_outreach_instance")) else {"state": "not_loaded"}
        }
        self._status_cache = data
        self._status_cache_time = now
        return data

    # ── Status & Group Controls ───────────────────────────────────────────────
    async def handle_status(self, request):
        status = await asyncio.to_thread(self._collect_status_sync)
        return web.json_response(status, headers=CORS_HEADERS)

    def _reload_configs(self):
        try:
            import dotenv, importlib
            dotenv.load_dotenv(override=True)
            if x_engine and hasattr(x_engine, "config"):
                importlib.reload(x_engine.config)
            if facebook_engine and hasattr(facebook_engine, "config"):
                importlib.reload(facebook_engine.config)
            if reddit_engine and hasattr(reddit_engine, "config"):
                importlib.reload(reddit_engine.config)
            if linkedin_engine and hasattr(linkedin_engine, "config"):
                importlib.reload(linkedin_engine.config)
            if instagram_engine and hasattr(instagram_engine, "config"):
                importlib.reload(instagram_engine.config)
            if discord_engine and hasattr(discord_engine, "config"):
                importlib.reload(discord_engine.config)
            if telegram_engine and hasattr(telegram_engine, "config"):
                importlib.reload(telegram_engine.config)
        except Exception:
            pass

    async def handle_start_all(self, request):
        self._reload_configs()
        if facebook_engine and hasattr(facebook_engine, "engine"):
            facebook_engine.engine.start()
        if x_engine and hasattr(x_engine, "engine"):
            x_engine.engine.start()
        if reddit_engine and hasattr(reddit_engine, "engine"):
            reddit_engine.engine.start()
        if linkedin_engine and hasattr(linkedin_engine, "engine"):
            linkedin_engine.engine.start()
        if instagram_engine and hasattr(instagram_engine, "engine"):
            instagram_engine.engine.start()
        if discord_engine and hasattr(discord_engine, "engine"):
            await discord_engine.engine.start()
        if telegram_engine and hasattr(telegram_engine, "telegram_engine_instance"):
            telegram_engine.telegram_engine_instance.start()
        return web.json_response({"success": True, "message": "All engines started"}, headers=CORS_HEADERS)

    async def handle_stop_all(self, request):
        if facebook_engine and hasattr(facebook_engine, "engine"):
            facebook_engine.engine.stop()
        if x_engine and hasattr(x_engine, "engine"):
            x_engine.engine.stop()
        if reddit_engine and hasattr(reddit_engine, "engine"):
            reddit_engine.engine.stop()
        if linkedin_engine and hasattr(linkedin_engine, "engine"):
            linkedin_engine.engine.stop()
        if instagram_engine and hasattr(instagram_engine, "engine"):
            instagram_engine.engine.stop()
        if discord_engine and hasattr(discord_engine, "engine"):
            await discord_engine.engine.stop()
        if telegram_engine and hasattr(telegram_engine, "telegram_engine_instance"):
            telegram_engine.telegram_engine_instance.stop()
        return web.json_response({"success": True, "message": "All engines stopped"}, headers=CORS_HEADERS)

    # ── 𝕏 (Twitter) Handlers ──────────────────────────────────────────────────
    async def handle_x_start(self, request):
        self._reload_configs()
        if x_engine and hasattr(x_engine, "engine"):
            x_engine.engine.start()
            return web.json_response({"success": True}, headers=CORS_HEADERS)
        return web.json_response({"error": "x_engine not loaded"}, status=503, headers=CORS_HEADERS)

    async def handle_x_stop(self, request):
        if x_engine and hasattr(x_engine, "engine"):
            x_engine.engine.stop()
            return web.json_response({"success": True}, headers=CORS_HEADERS)
        return web.json_response({"error": "x_engine not loaded"}, status=503, headers=CORS_HEADERS)

    async def handle_x_open_login(self, request):
        try:
            if x_engine and hasattr(x_engine, "engine") and x_engine.engine.state == "running":
                await asyncio.to_thread(x_engine.engine.stop)

            login_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "x_engine", "login.py")
            if os.name == "nt":
                subprocess.Popen(["python", login_script], creationflags=subprocess.CREATE_NEW_CONSOLE)
            else:
                subprocess.Popen(["python3", login_script])
            return web.json_response({"status": "login_window_launched", "message": "Opened visible X login Chrome window."}, headers=CORS_HEADERS)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500, headers=CORS_HEADERS)

    async def handle_x_reply_now(self, request):
        if not x_engine:
            return web.json_response({"error": "x_engine not available"}, status=503, headers=CORS_HEADERS)
        try:
            data = await request.json() if request.can_read_body else {}
            tweet_text = data.get("tweet_text", "Preparing for FAANG coding and system design interviews next week.")
            author = data.get("author", "candidate")
            keyword = data.get("keyword", "interview prep")

            reply = x_engine.generator.generate(tweet_text, author, keyword)
            res = await asyncio.to_thread(
                x_engine.browser_controller.post_reply,
                tweet_id=f"test_{int(asyncio.get_event_loop().time())}",
                tweet_url=f"https://x.com/{author}/status/test",
                reply_text=reply,
                dry_run=True
            )
            return web.json_response({"success": True, "reply_generated": reply, "result": res}, headers=CORS_HEADERS)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500, headers=CORS_HEADERS)

    async def handle_x_logs(self, request):
        if x_engine and hasattr(x_engine, "get_recent_logs"):
            logs = await asyncio.to_thread(x_engine.get_recent_logs, 80)
            return web.json_response(logs, headers=CORS_HEADERS)
        return web.json_response([], headers=CORS_HEADERS)

    async def handle_x_comments(self, request):
        if x_engine and hasattr(x_engine, "get_recent_comments"):
            items = await asyncio.to_thread(x_engine.get_recent_comments, 50)
            return web.json_response(items, headers=CORS_HEADERS)
        return web.json_response([], headers=CORS_HEADERS)

    async def handle_x_pending_drafts(self, request):
        if x_engine and hasattr(x_engine, "get_pending_drafts"):
            expiry = int(getattr(x_engine.config, "draft_expiry_hours", 8))
            drafts = await asyncio.to_thread(x_engine.get_pending_drafts, expiry)
            return web.json_response(drafts, headers=CORS_HEADERS)
        return web.json_response([], headers=CORS_HEADERS)

    async def handle_x_approve_draft(self, request):
        if not x_engine or not hasattr(x_engine, "engine"):
            return web.json_response({"error": "x_engine not available"}, status=503, headers=CORS_HEADERS)
        try:
            data = await request.json() if request.can_read_body else {}
            comment_id = int(data.get("comment_id", 0))
            edited_text = data.get("reply_text")
            if not comment_id:
                return web.json_response({"error": "Missing comment_id"}, status=400, headers=CORS_HEADERS)

            res = await asyncio.to_thread(x_engine.engine.approve_draft, comment_id, edited_text)
            return web.json_response(res, headers=CORS_HEADERS)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500, headers=CORS_HEADERS)

    async def handle_x_dismiss_draft(self, request):
        if not x_engine or not hasattr(x_engine, "engine"):
            return web.json_response({"error": "x_engine not available"}, status=503, headers=CORS_HEADERS)
        try:
            data = await request.json() if request.can_read_body else {}
            comment_id = int(data.get("comment_id", 0))
            if not comment_id:
                return web.json_response({"error": "Missing comment_id"}, status=400, headers=CORS_HEADERS)

            res = await asyncio.to_thread(x_engine.engine.dismiss_draft, comment_id)
            return web.json_response(res, headers=CORS_HEADERS)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500, headers=CORS_HEADERS)

    # ── Facebook Handlers ─────────────────────────────────────────────────────
    async def handle_fb_start(self, request):
        if facebook_engine and hasattr(facebook_engine, "engine"):
            facebook_engine.engine.start()
            return web.json_response({"success": True}, headers=CORS_HEADERS)
        return web.json_response({"error": "facebook_engine not loaded"}, status=503, headers=CORS_HEADERS)

    async def handle_fb_stop(self, request):
        if facebook_engine and hasattr(facebook_engine, "engine"):
            facebook_engine.engine.stop()
            return web.json_response({"success": True}, headers=CORS_HEADERS)
        return web.json_response({"error": "facebook_engine not loaded"}, status=503, headers=CORS_HEADERS)

    async def handle_fb_open_login(self, request):
        try:
            if facebook_engine and hasattr(facebook_engine, "engine") and facebook_engine.engine.state == "running":
                await asyncio.to_thread(facebook_engine.engine.stop)

            login_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "facebook_engine", "login.py")
            if os.name == "nt":
                subprocess.Popen(["python", login_script], creationflags=subprocess.CREATE_NEW_CONSOLE)
            else:
                subprocess.Popen(["python3", login_script])
            return web.json_response({"status": "login_window_launched", "message": "Opened visible Facebook login Chrome window."}, headers=CORS_HEADERS)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500, headers=CORS_HEADERS)

    async def handle_fb_comment_now(self, request):
        if not facebook_engine:
            return web.json_response({"error": "facebook_engine not available"}, status=503, headers=CORS_HEADERS)
        try:
            data = await request.json() if request.can_read_body else {}
            post_text = data.get("post_text", "Anyone preparing for software engineer behavioral interviews?")
            author = data.get("author", "DevCandidate")
            keyword = data.get("keyword", "behavioral interview")

            res = await asyncio.to_thread(
                facebook_engine.engine.comment_single_discussion,
                target_group="feed",
                post_text=post_text,
                author=author,
                keyword=keyword,
                dry_run=True
            )
            return web.json_response(res, headers=CORS_HEADERS)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500, headers=CORS_HEADERS)

    async def handle_fb_logs(self, request):
        if facebook_engine and hasattr(facebook_engine, "get_recent_logs"):
            logs = await asyncio.to_thread(facebook_engine.get_recent_logs, 80)
            return web.json_response(logs, headers=CORS_HEADERS)
        return web.json_response([], headers=CORS_HEADERS)

    async def handle_fb_comments(self, request):
        if facebook_engine and hasattr(facebook_engine, "get_recent_comments"):
            items = await asyncio.to_thread(facebook_engine.get_recent_comments, 50)
            return web.json_response(items, headers=CORS_HEADERS)
        return web.json_response([], headers=CORS_HEADERS)

    # ── Reddit Handlers ───────────────────────────────────────────────────────
    async def handle_reddit_start(self, request):
        if reddit_engine and hasattr(reddit_engine, "engine"):
            reddit_engine.engine.start()
            return web.json_response({"success": True}, headers=CORS_HEADERS)
        return web.json_response({"error": "reddit_engine not loaded"}, status=503, headers=CORS_HEADERS)

    async def handle_reddit_stop(self, request):
        if reddit_engine and hasattr(reddit_engine, "engine"):
            reddit_engine.engine.stop()
            return web.json_response({"success": True}, headers=CORS_HEADERS)
        return web.json_response({"error": "reddit_engine not loaded"}, status=503, headers=CORS_HEADERS)

    async def handle_reddit_pending_drafts(self, request):
        if not reddit_engine or not hasattr(reddit_engine, "engine"):
            return web.json_response([], headers=CORS_HEADERS)
        try:
            drafts = await asyncio.to_thread(reddit_engine.engine.get_pending_drafts)
            return web.json_response(drafts, headers=CORS_HEADERS)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500, headers=CORS_HEADERS)

    async def handle_reddit_approve_draft(self, request):
        if not reddit_engine or not hasattr(reddit_engine, "engine"):
            return web.json_response({"error": "reddit_engine not available"}, status=503, headers=CORS_HEADERS)
        try:
            data = await request.json() if request.can_read_body else {}
            comment_id = int(data.get("comment_id", 0))
            edited_text = data.get("comment_text")
            if not comment_id:
                return web.json_response({"error": "Missing comment_id"}, status=400, headers=CORS_HEADERS)

            res = await asyncio.to_thread(reddit_engine.engine.approve_draft, comment_id, edited_text)
            return web.json_response(res, headers=CORS_HEADERS)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500, headers=CORS_HEADERS)

    async def handle_reddit_dismiss_draft(self, request):
        if not reddit_engine or not hasattr(reddit_engine, "engine"):
            return web.json_response({"error": "reddit_engine not available"}, status=503, headers=CORS_HEADERS)
        try:
            data = await request.json() if request.can_read_body else {}
            comment_id = int(data.get("comment_id", 0))
            if not comment_id:
                return web.json_response({"error": "Missing comment_id"}, status=400, headers=CORS_HEADERS)

            res = await asyncio.to_thread(reddit_engine.engine.dismiss_draft, comment_id)
            return web.json_response(res, headers=CORS_HEADERS)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500, headers=CORS_HEADERS)

    async def handle_reddit_open_login(self, request):
        try:
            if reddit_engine and hasattr(reddit_engine, "engine") and reddit_engine.engine.state == "running":
                await asyncio.to_thread(reddit_engine.engine.stop)

            login_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reddit_engine", "login.py")
            if os.name == "nt":
                subprocess.Popen(["python", login_script], creationflags=subprocess.CREATE_NEW_CONSOLE)
            else:
                subprocess.Popen(["python3", login_script])
            return web.json_response({"status": "login_window_launched", "message": "Opened visible Reddit login Chrome window."}, headers=CORS_HEADERS)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500, headers=CORS_HEADERS)

    async def handle_reddit_comment_now(self, request):
        if not reddit_engine:
            return web.json_response({"error": "reddit_engine not available"}, status=503, headers=CORS_HEADERS)
        try:
            data = await request.json() if request.can_read_body else {}
            post_text = data.get("post_text", "Anyone preparing for coding or system design interviews?")
            author = data.get("author", "PrepCandidate")
            keyword = data.get("keyword", "coding interview")
            subreddit = data.get("subreddit", "cscareerquestions")

            res = await asyncio.to_thread(
                reddit_engine.engine.comment_single_discussion,
                target_subreddit=subreddit,
                post_text=post_text,
                author=author,
                keyword=keyword,
                dry_run=True
            )
            return web.json_response(res, headers=CORS_HEADERS)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500, headers=CORS_HEADERS)

    async def handle_reddit_post_now(self, request):
        if not reddit_engine:
            return web.json_response({"error": "reddit_engine not available"}, status=503, headers=CORS_HEADERS)
        try:
            if hasattr(reddit_engine.engine, "post_single_subreddit"):
                res = await asyncio.to_thread(reddit_engine.engine.post_single_subreddit, "test", dry_run=True)
            else:
                res = await asyncio.to_thread(
                    reddit_engine.engine.comment_single_discussion,
                    target_subreddit="cscareerquestions",
                    post_text="Sample interview prep discussion",
                    author="PrepCandidate",
                    keyword="interview prep",
                    dry_run=True
                )
            return web.json_response(res, headers=CORS_HEADERS)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500, headers=CORS_HEADERS)

    async def handle_reddit_logs(self, request):
        if reddit_engine and hasattr(reddit_engine, "get_recent_logs"):
            logs = await asyncio.to_thread(reddit_engine.get_recent_logs, 80)
            return web.json_response(logs, headers=CORS_HEADERS)
        return web.json_response([], headers=CORS_HEADERS)

    async def handle_reddit_comments(self, request):
        if reddit_engine and hasattr(reddit_engine, "get_recent_comments"):
            items = await asyncio.to_thread(reddit_engine.get_recent_comments, 50)
            return web.json_response(items, headers=CORS_HEADERS)
        return web.json_response([], headers=CORS_HEADERS)

    async def handle_reddit_posts(self, request):
        if reddit_engine and hasattr(reddit_engine, "get_recent_posts"):
            items = await asyncio.to_thread(reddit_engine.get_recent_posts, 50)
            return web.json_response(items, headers=CORS_HEADERS)
        return web.json_response([], headers=CORS_HEADERS)

    # ── LinkedIn Handlers ─────────────────────────────────────────────────────
    async def handle_linkedin_start(self, request):
        if linkedin_engine and hasattr(linkedin_engine, "engine"):
            linkedin_engine.engine.start()
            return web.json_response({"success": True}, headers=CORS_HEADERS)
        return web.json_response({"error": "linkedin_engine not loaded"}, status=503, headers=CORS_HEADERS)

    async def handle_linkedin_stop(self, request):
        if linkedin_engine and hasattr(linkedin_engine, "engine"):
            linkedin_engine.engine.stop()
            return web.json_response({"success": True}, headers=CORS_HEADERS)
        return web.json_response({"error": "linkedin_engine not loaded"}, status=503, headers=CORS_HEADERS)

    async def handle_linkedin_harvester_start(self, request):
        if linkedin_engine and hasattr(linkedin_engine, "harvester_engine"):
            res = linkedin_engine.harvester_engine.start()
            return web.json_response(res, headers=CORS_HEADERS)
        return web.json_response({"error": "linkedin_harvester not loaded"}, status=503, headers=CORS_HEADERS)

    async def handle_linkedin_harvester_stop(self, request):
        if linkedin_engine and hasattr(linkedin_engine, "harvester_engine"):
            res = linkedin_engine.harvester_engine.stop()
            return web.json_response(res, headers=CORS_HEADERS)
        return web.json_response({"error": "linkedin_harvester not loaded"}, status=503, headers=CORS_HEADERS)

    async def handle_linkedin_open_login(self, request):
        try:
            if linkedin_engine and hasattr(linkedin_engine, "engine") and linkedin_engine.engine.state == "running":
                await asyncio.to_thread(linkedin_engine.engine.stop)

            login_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "linkedin_engine", "login.py")
            if os.name == "nt":
                subprocess.Popen(["python", login_script], creationflags=subprocess.CREATE_NEW_CONSOLE)
            else:
                subprocess.Popen(["python3", login_script])
            return web.json_response({"status": "login_window_launched", "message": "Opened visible LinkedIn login Chrome window."}, headers=CORS_HEADERS)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500, headers=CORS_HEADERS)

    async def handle_linkedin_comment_now(self, request):
        if not linkedin_engine:
            return web.json_response({"error": "linkedin_engine not available"}, status=503, headers=CORS_HEADERS)
        try:
            data = await request.json() if request.can_read_body else {}
            post_text = data.get("post_text", "Preparing for a senior software engineer loop. Any system design advice?")
            author = data.get("author", "TechCandidate")
            keyword = data.get("keyword", "system design interview")

            res = await asyncio.to_thread(
                linkedin_engine.engine.comment_single_discussion,
                post_text=post_text,
                author=author,
                keyword=keyword,
                dry_run=True
            )
            return web.json_response(res, headers=CORS_HEADERS)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500, headers=CORS_HEADERS)

    async def handle_linkedin_logs(self, request):
        if linkedin_engine and hasattr(linkedin_engine, "get_recent_logs"):
            logs = await asyncio.to_thread(linkedin_engine.get_recent_logs, 80)
            return web.json_response(logs, headers=CORS_HEADERS)
        return web.json_response([], headers=CORS_HEADERS)

    async def handle_linkedin_comments(self, request):
        if linkedin_engine and hasattr(linkedin_engine, "get_recent_comments"):
            items = await asyncio.to_thread(linkedin_engine.get_recent_comments, 50)
            return web.json_response(items, headers=CORS_HEADERS)
        return web.json_response([], headers=CORS_HEADERS)

    async def handle_linkedin_leads(self, request):
        if linkedin_engine and hasattr(linkedin_engine, "get_all_leads"):
            try:
                limit = int(request.query.get("limit", 10000))
            except Exception:
                limit = 10000
            items = await asyncio.to_thread(linkedin_engine.get_all_leads, limit)
            return web.json_response(items, headers=CORS_HEADERS)
        return web.json_response([], headers=CORS_HEADERS)

    async def handle_linkedin_outreach_actions(self, request):
        if linkedin_engine and hasattr(linkedin_engine, "get_recent_outreach_actions"):
            items = await asyncio.to_thread(linkedin_engine.get_recent_outreach_actions, 60)
            return web.json_response(items, headers=CORS_HEADERS)
        return web.json_response([], headers=CORS_HEADERS)

    async def handle_linkedin_harvest_now(self, request):
        if not linkedin_engine or not hasattr(linkedin_engine, "scraper"):
            return web.json_response({"error": "linkedin_engine not available"}, status=503, headers=CORS_HEADERS)
        try:
            import importlib
            scraper_mod = importlib.import_module("linkedin_engine.scraper")
            importlib.reload(scraper_mod)
            count = await asyncio.to_thread(scraper_mod.scraper.harvest_candidates, 10)
            return web.json_response({"success": True, "new_leads_harvested": count}, headers=CORS_HEADERS)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500, headers=CORS_HEADERS)

    async def handle_linkedin_outreach_now(self, request):
        if not linkedin_engine:
            return web.json_response({"error": "linkedin_engine not available"}, status=503, headers=CORS_HEADERS)
        try:
            data = await request.json() if request.can_read_body else {}
            url = data.get("profile_url")
            name = data.get("name", "")
            headline = data.get("headline", "")
            if not url:
                leads = linkedin_engine.database.get_pending_leads(limit=1)
                if leads:
                    url = leads[0]["profile_url"]
                    name = leads[0].get("name", "")
                    headline = leads[0].get("headline", "")
                else:
                    return web.json_response({"error": "No pending leads found to outreach"}, status=400, headers=CORS_HEADERS)
            res = await asyncio.to_thread(
                linkedin_engine.engine.outreach_single_candidate,
                profile_url=url,
                name=name,
                headline=headline,
                dry_run=True
            )
            return web.json_response(res, headers=CORS_HEADERS)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500, headers=CORS_HEADERS)

    # ── Instagram Handlers ────────────────────────────────────────────────────
    async def handle_instagram_start(self, request):
        if instagram_engine and hasattr(instagram_engine, "engine"):
            instagram_engine.engine.start()
            return web.json_response({"success": True}, headers=CORS_HEADERS)
        return web.json_response({"error": "instagram_engine not loaded"}, status=503, headers=CORS_HEADERS)

    async def handle_instagram_stop(self, request):
        if instagram_engine and hasattr(instagram_engine, "engine"):
            instagram_engine.engine.stop()
            return web.json_response({"success": True}, headers=CORS_HEADERS)
        return web.json_response({"error": "instagram_engine not loaded"}, status=503, headers=CORS_HEADERS)

    async def handle_instagram_comment_now(self, request):
        if not instagram_engine:
            return web.json_response({"error": "instagram_engine not available"}, status=503, headers=CORS_HEADERS)
        try:
            data = await request.json() if request.can_read_body else {}
            reel_url = data.get("reel_url", "https://www.instagram.com/reel/sample_test/")
            caption = data.get("caption", "Tips for software engineer coding interviews and system design.")
            author = data.get("author", "neetcode")
            tag = data.get("tag", "codinginterview")

            res = await asyncio.to_thread(
                instagram_engine.engine.comment_single_discussion,
                reel_url=reel_url,
                caption=caption,
                author=author,
                tag=tag,
                dry_run=True
            )
            return web.json_response(res, headers=CORS_HEADERS)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500, headers=CORS_HEADERS)

    async def handle_instagram_open_login(self, request):
        try:
            if instagram_engine and hasattr(instagram_engine, "engine") and instagram_engine.engine.state == "running":
                await asyncio.to_thread(instagram_engine.engine.stop)

            login_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "instagram_engine", "login.py")
            if os.name == "nt":
                subprocess.Popen(["python", login_script], creationflags=subprocess.CREATE_NEW_CONSOLE)
            else:
                subprocess.Popen(["python3", login_script])
            return web.json_response({"status": "login_window_launched", "message": "Opened visible Instagram login Chrome window."}, headers=CORS_HEADERS)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500, headers=CORS_HEADERS)

    async def handle_instagram_logs(self, request):
        if instagram_engine and hasattr(instagram_engine, "get_recent_logs"):
            logs = await asyncio.to_thread(instagram_engine.get_recent_logs, 80)
            return web.json_response(logs, headers=CORS_HEADERS)
        return web.json_response([], headers=CORS_HEADERS)

    async def handle_instagram_comments(self, request):
        if instagram_engine and hasattr(instagram_engine, "get_recent_comments"):
            items = await asyncio.to_thread(instagram_engine.get_recent_comments, 50)
            return web.json_response(items, headers=CORS_HEADERS)
        return web.json_response([], headers=CORS_HEADERS)

    async def handle_instagram_webhook_get(self, request):
        """Meta Webhook GET verification challenge."""
        mode = request.query.get("hub.mode")
        token = request.query.get("hub.verify_token")
        challenge = request.query.get("hub.challenge")

        if instagram_engine and hasattr(instagram_engine, "webhook_handler"):
            result = instagram_engine.webhook_handler.verify_challenge(mode, token, challenge)
            if result:
                return web.Response(text=result, status=200)
        return web.Response(status=403, text="Verification failed")

    async def handle_instagram_webhook_post(self, request):
        """Meta Webhook POST event receiver (real-time comment notifications)."""
        try:
            data = await request.json()
        except Exception:
            return web.Response(status=400, text="Invalid JSON")

        if instagram_engine and hasattr(instagram_engine, "webhook_handler"):
            asyncio.create_task(instagram_engine.webhook_handler.process_payload(data))
        return web.json_response({"status": "received"}, headers=CORS_HEADERS)

    async def handle_instagram_auto_dms(self, request):
        """Returns dispatched auto-DM logs."""
        from instagram_engine.database import get_recent_auto_dms, get_auto_dms_count_today
        dms = await asyncio.to_thread(get_recent_auto_dms, 50)
        count = await asyncio.to_thread(get_auto_dms_count_today)
        return web.json_response({"count_today": count, "dms": dms}, headers=CORS_HEADERS)

    async def handle_instagram_test_auto_dm(self, request):
        """Allows testing fixed-keyword matching directly via API or Dashboard."""
        try:
            data = await request.json()
        except Exception:
            data = {}
        comment_text = data.get("comment", "Hey, send me the COPILOT access link please!")
        username = data.get("username", "test_candidate")

        if instagram_engine and hasattr(instagram_engine, "webhook_handler"):
            result = await instagram_engine.webhook_handler.test_simulate(comment_text, username)
            return web.json_response({"success": True, "result": result}, headers=CORS_HEADERS)
        return web.json_response({"error": "webhook_handler not available"}, status=503, headers=CORS_HEADERS)


    # ── Discord Candidate Harvester Handlers ──────────────────────────────────
    async def handle_discord_start(self, request):
        if discord_engine and hasattr(discord_engine, "engine"):
            await discord_engine.engine.start()
            return web.json_response({"success": True}, headers=CORS_HEADERS)
        return web.json_response({"error": "discord_engine not loaded"}, status=503, headers=CORS_HEADERS)

    async def handle_discord_stop(self, request):
        if discord_engine and hasattr(discord_engine, "engine"):
            await discord_engine.engine.stop()
            return web.json_response({"success": True}, headers=CORS_HEADERS)
        return web.json_response({"error": "discord_engine not loaded"}, status=503, headers=CORS_HEADERS)

    async def handle_discord_scrape_now(self, request):
        if not discord_engine:
            return web.json_response({"error": "discord_engine not loaded"}, status=503, headers=CORS_HEADERS)
        res = await discord_engine.engine.scrape_now()
        return web.json_response(res, headers=CORS_HEADERS)

    async def handle_discord_open_login(self, request):
        try:
            login_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "discord_engine", "login.py")
            if os.name == "nt":
                subprocess.Popen(["python", login_script], creationflags=subprocess.CREATE_NEW_CONSOLE)
            else:
                subprocess.Popen(["python", login_script])
            return web.json_response({"success": True, "message": "Visible Discord login browser opened. Please log in."}, headers=CORS_HEADERS)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500, headers=CORS_HEADERS)

    async def handle_discord_stats(self, request):
        if discord_engine and hasattr(discord_engine, "get_stats"):
            stats = await asyncio.to_thread(discord_engine.get_stats)
            return web.json_response(stats, headers=CORS_HEADERS)
        return web.json_response({"error": "discord_engine not loaded"}, status=503, headers=CORS_HEADERS)

    async def handle_discord_leads(self, request):
        if discord_engine and hasattr(discord_engine, "get_leads"):
            limit = int(request.query.get("limit", "50"))
            tag = request.query.get("tag", "all")
            leads = await asyncio.to_thread(discord_engine.get_leads, limit, tag)
            return web.json_response(leads, headers=CORS_HEADERS)
        return web.json_response([], headers=CORS_HEADERS)

    async def handle_discord_users(self, request):
        if discord_engine and hasattr(discord_engine, "get_scraped_users"):
            limit = int(request.query.get("limit", "50"))
            users = await asyncio.to_thread(discord_engine.get_scraped_users, limit)
            return web.json_response(users, headers=CORS_HEADERS)
        return web.json_response([], headers=CORS_HEADERS)

    async def handle_discord_logs(self, request):
        if discord_engine and hasattr(discord_engine, "get_logs"):
            logs = await asyncio.to_thread(discord_engine.get_logs, 80)
            return web.json_response(logs, headers=CORS_HEADERS)
        return web.json_response([], headers=CORS_HEADERS)

    # ── Discord 2-Step DM Outreach Handlers ──────────────────────────────────
    async def handle_dc_outreach_start(self, request):
        if discord_engine and hasattr(discord_engine, "discord_outreach_instance"):
            res = discord_engine.discord_outreach_instance.start()
            return web.json_response(res, headers=CORS_HEADERS)
        return web.json_response({"error": "discord_outreach not loaded"}, status=503, headers=CORS_HEADERS)

    async def handle_dc_outreach_stop(self, request):
        if discord_engine and hasattr(discord_engine, "discord_outreach_instance"):
            res = discord_engine.discord_outreach_instance.stop()
            return web.json_response(res, headers=CORS_HEADERS)
        return web.json_response({"error": "discord_outreach not loaded"}, status=503, headers=CORS_HEADERS)

    async def handle_dc_outreach_test(self, request):
        if discord_engine and hasattr(discord_engine, "discord_outreach_instance"):
            res = await asyncio.to_thread(discord_engine.discord_outreach_instance.test_single_dry_run)
            return web.json_response(res, headers=CORS_HEADERS)
        return web.json_response({"error": "discord_outreach not loaded"}, status=503, headers=CORS_HEADERS)

    async def handle_dc_outreach_list(self, request):
        try:
            from discord_engine.database import get_recent_dc_outreach
            items = await asyncio.to_thread(get_recent_dc_outreach, 50)
            return web.json_response(items, headers=CORS_HEADERS)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500, headers=CORS_HEADERS)

    # ── Telegram Candidate Harvester Handlers ────────────────────────────────
    async def handle_telegram_start(self, request):
        if telegram_engine and hasattr(telegram_engine, "telegram_engine_instance"):
            res = telegram_engine.telegram_engine_instance.start()
            return web.json_response(res, headers=CORS_HEADERS)
        return web.json_response({"error": "telegram_engine not loaded"}, status=503, headers=CORS_HEADERS)

    async def handle_telegram_stop(self, request):
        if telegram_engine and hasattr(telegram_engine, "telegram_engine_instance"):
            res = telegram_engine.telegram_engine_instance.stop()
            return web.json_response(res, headers=CORS_HEADERS)
        return web.json_response({"error": "telegram_engine not loaded"}, status=503, headers=CORS_HEADERS)

    async def handle_telegram_open_login(self, request):
        try:
            login_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "login_telegram.bat")
            if os.name == "nt":
                subprocess.Popen(["cmd.exe", "/c", login_script], creationflags=subprocess.CREATE_NEW_CONSOLE)
            else:
                subprocess.Popen(["python3", "-m", "telegram_engine.login"])
            return web.json_response({"success": True, "message": "Terminal opened for Telegram authentication."}, headers=CORS_HEADERS)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500, headers=CORS_HEADERS)

    async def handle_telegram_stats(self, request):
        if telegram_engine and hasattr(telegram_engine, "telegram_engine_instance"):
            stats = telegram_engine.telegram_engine_instance.get_status()
            return web.json_response(stats, headers=CORS_HEADERS)
        return web.json_response({"error": "telegram_engine not loaded"}, status=503, headers=CORS_HEADERS)

    async def handle_telegram_leads(self, request):
        try:
            from telegram_engine.database import get_recent_leads
            limit = int(request.query.get("limit", "50"))
            tag = request.query.get("tag", "")
            leads = await asyncio.to_thread(get_recent_leads, limit, tag if tag and tag != "all" else None)
            return web.json_response(leads, headers=CORS_HEADERS)
        except Exception as e:
            return web.json_response([], headers=CORS_HEADERS)

    async def handle_telegram_logs(self, request):
        try:
            from telegram_engine.database import get_recent_logs
            logs = await asyncio.to_thread(get_recent_logs, 80)
            return web.json_response(logs, headers=CORS_HEADERS)
        except Exception as e:
            return web.json_response([], headers=CORS_HEADERS)

    async def handle_telegram_export(self, request):
        try:
            from telegram_engine.database import get_all_users_for_export
            import io, csv
            users = await asyncio.to_thread(get_all_users_for_export)
            output = io.StringIO()
            if users:
                writer = csv.DictWriter(output, fieldnames=list(users[0].keys()))
                writer.writeheader()
                writer.writerows(users)
            return web.Response(
                text=output.getvalue(),
                content_type="text/csv",
                headers={
                    "Content-Disposition": 'attachment; filename="telegram_leads.csv"',
                    **CORS_HEADERS,
                }
            )
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500, headers=CORS_HEADERS)

    # ── Telegram 2-Step DM Outreach Handlers ─────────────────────────────────
    async def handle_tg_outreach_start(self, request):
        if telegram_engine and hasattr(telegram_engine, "telegram_outreach_instance"):
            res = telegram_engine.telegram_outreach_instance.start()
            return web.json_response(res, headers=CORS_HEADERS)
        return web.json_response({"error": "telegram_outreach not loaded"}, status=503, headers=CORS_HEADERS)

    async def handle_tg_outreach_stop(self, request):
        if telegram_engine and hasattr(telegram_engine, "telegram_outreach_instance"):
            res = telegram_engine.telegram_outreach_instance.stop()
            return web.json_response(res, headers=CORS_HEADERS)
        return web.json_response({"error": "telegram_outreach not loaded"}, status=503, headers=CORS_HEADERS)

    async def handle_tg_outreach_test(self, request):
        if telegram_engine and hasattr(telegram_engine, "telegram_outreach_instance"):
            res = await asyncio.to_thread(telegram_engine.telegram_outreach_instance.test_single_dry_run)
            return web.json_response(res, headers=CORS_HEADERS)
        return web.json_response({"error": "telegram_outreach not loaded"}, status=503, headers=CORS_HEADERS)

    async def handle_tg_outreach_login(self, request):
        try:
            login_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "login_telegram_outreach.bat")
            if os.name == "nt" and os.path.exists(login_script):
                subprocess.Popen(["cmd", "/c", "start", "", login_script], shell=False)
            else:
                subprocess.Popen(["python3", "-m", "telegram_engine.outreach_login"])
            return web.json_response({"success": True, "message": "Opened Telegram Outreach Login window."}, headers=CORS_HEADERS)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500, headers=CORS_HEADERS)

    async def handle_tg_outreach_list(self, request):
        try:
            from telegram_engine.database import get_recent_tg_outreach
            items = await asyncio.to_thread(get_recent_tg_outreach, 50)
            return web.json_response(items, headers=CORS_HEADERS)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500, headers=CORS_HEADERS)

    # ── Curated Library ───────────────────────────────────────────────────────
    async def handle_curated_comments(self, request):
        return web.json_response(CURATED_JOB_INTERVIEW_COMMENTS, headers=CORS_HEADERS)


def main():
    print("=" * 70)
    print("   🎯 MYINTERVIEW COPILOT — COMMAND CENTER & DASHBOARD")
    print("   Product Website : https://myinterviewcopilot.com")
    print(f"   Dashboard URL   : http://localhost:{PORT}")
    print(f"   Admin Password  : {ADMIN_PASSWORD}")
    print("=" * 70)
    print()
    print(f"[*] Open your browser and navigate to: http://localhost:{PORT}")
    print("[*] Press Ctrl+C to shut down cleanly.")
    print()

    auto_start_any = (
        os.getenv("AUTO_START_ALL", "false").lower() in ("true", "1", "yes")
        or (x_engine and getattr(x_engine.config, "auto_start", False))
        or (facebook_engine and getattr(facebook_engine.config, "auto_start", False))
        or (reddit_engine and getattr(reddit_engine.config, "auto_start", False))
        or (linkedin_engine and getattr(linkedin_engine.config, "auto_start", False))
        or (instagram_engine and getattr(instagram_engine.config, "auto_start", False))
        or (discord_engine and getattr(discord_engine.config, "enabled", False) and os.getenv("DISCORD_AUTO_START", "false").lower() in ("true", "1", "yes"))
    )
    if auto_start_any:
        print("[*] AUTO_START detected in .env. Starting automation engines...")
        if x_engine and hasattr(x_engine, "engine"):
            x_engine.engine.start()
        if facebook_engine and hasattr(facebook_engine, "engine"):
            facebook_engine.engine.start()
        if reddit_engine and hasattr(reddit_engine, "engine"):
            reddit_engine.engine.start()
        if linkedin_engine and hasattr(linkedin_engine, "engine"):
            linkedin_engine.engine.start()
        if instagram_engine and hasattr(instagram_engine, "engine"):
            instagram_engine.engine.start()
        if discord_engine and hasattr(discord_engine, "engine"):
            asyncio.create_task(discord_engine.engine.start())

    server = DashboardServer()
    web.run_app(server.app, host="0.0.0.0", port=PORT, print=None)


if __name__ == "__main__":
    main()
