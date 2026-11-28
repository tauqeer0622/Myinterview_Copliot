"""
Facebook Autonomous Growth Engine for Copilot (MyInterview Copilot)
Discovers and engages on active career, interview preparation, and job search discussions.
Enforces human-like cadence, anti-ban protection, and optional cheat-sheet attachments.
"""

from .config import config, FacebookConfig
from .database import (
    add_log,
    record_post,
    get_recent_posts,
    record_comment,
    get_recent_comments,
    get_scanned_posts,
    get_recent_logs,
    get_stats,
    get_posts_today_count,
    get_comments_today_count,
    has_image_been_posted,
)
from .browser_controller import controller, FacebookBrowserController
from .comment_generator import generator, FacebookCommentGenerator
from .engine import engine, FacebookEngine

__all__ = [
    "config",
    "FacebookConfig",
    "add_log",
    "record_post",
    "get_recent_posts",
    "record_comment",
    "get_recent_comments",
    "get_scanned_posts",
    "get_recent_logs",
    "get_stats",
    "get_posts_today_count",
    "get_comments_today_count",
    "has_image_been_posted",
    "controller",
    "FacebookBrowserController",
    "generator",
    "FacebookCommentGenerator",
    "engine",
    "FacebookEngine",
]

