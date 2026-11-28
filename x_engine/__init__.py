"""
X (Twitter) Autonomous Growth Engine for Copilot (MyInterview Copilot)
Discovers and replies to active career, coding interview, and job search threads.
Features stealth Playwright automation, GraphQL network interception, humanized dwell,
and anti-spam quality filter avoidance.
"""

from .config import config, XConfig
from .database import (
    add_log,
    save_post,
    update_post_status,
    save_comment,
    get_daily_comment_count,
    is_tweet_processed,
    has_replied_to_author_recently,
    get_recent_logs,
    get_recent_posts,
    get_recent_comments,
    get_stats,
    is_user_restricted,
    add_restricted_user,
    get_consecutive_image_comments_count,
    get_pending_drafts,
    get_pending_draft_count,
    get_draft_by_id,
    mark_draft_approved,
    get_approved_drafts,
    update_comment_status
)
from .browser_controller import browser_controller, XBrowserController
from .comment_generator import generator, XCommentGenerator
from .engine import engine, AutomationEngine

__all__ = [
    "config",
    "XConfig",
    "add_log",
    "save_post",
    "update_post_status",
    "save_comment",
    "get_daily_comment_count",
    "is_tweet_processed",
    "has_replied_to_author_recently",
    "get_recent_logs",
    "get_recent_posts",
    "get_recent_comments",
    "get_stats",
    "is_user_restricted",
    "add_restricted_user",
    "get_consecutive_image_comments_count",
    "get_pending_drafts",
    "get_pending_draft_count",
    "get_draft_by_id",
    "mark_draft_approved",
    "get_approved_drafts",
    "update_comment_status",
    "browser_controller",
    "XBrowserController",
    "generator",
    "XCommentGenerator",
    "engine",
    "AutomationEngine",
]

