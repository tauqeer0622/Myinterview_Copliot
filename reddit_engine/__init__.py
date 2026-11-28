"""
Reddit Autonomous Growth Engine for Copilot (MyInterview Copilot)
Discovers and engages on active career, interview preparation, and job search discussions.
Enforces human-like cadence, anti-ban protection, and curated career advice replies.
"""

from .config import config, RedditConfig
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
from .browser_controller import controller, RedditBrowserController
from .comment_generator import generator, RedditCommentGenerator
from .engine import engine, RedditEngine

__all__ = [
    "config",
    "RedditConfig",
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
    "RedditBrowserController",
    "generator",
    "RedditCommentGenerator",
    "engine",
    "RedditEngine",
]
