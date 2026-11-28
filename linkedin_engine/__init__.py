"""
LinkedIn Autonomous Growth Engine for Copilot (MyInterview Copilot)
Discovers and engages on active career, interview preparation, and job search discussions.
Enforces human-like cadence, strict sensitivity filters, and anti-ban checkpoint protection.
"""

from .config import config, LinkedInConfig
from .database import (
    add_log,
    record_comment,
    get_recent_comments,
    get_scanned_posts,
    get_recent_logs,
    get_stats,
    get_comments_today_count,
    is_post_commented,
    is_author_recently_commented,
    get_all_leads,
    get_recent_outreach_actions,
    get_pending_leads
)
from .browser_controller import controller, LinkedInBrowserController
from .comment_generator import generator, LinkedInCommentGenerator
from .engine import engine, LinkedInEngine
from .scraper import scraper, LinkedInCandidateScraper, harvester_engine

__all__ = [
    "config",
    "LinkedInConfig",
    "add_log",
    "record_comment",
    "get_recent_comments",
    "get_scanned_posts",
    "get_recent_logs",
    "get_stats",
    "get_comments_today_count",
    "is_post_commented",
    "is_author_recently_commented",
    "get_all_leads",
    "get_recent_outreach_actions",
    "get_pending_leads",
    "controller",
    "LinkedInBrowserController",
    "generator",
    "LinkedInCommentGenerator",
    "engine",
    "LinkedInEngine",
    "scraper",
    "LinkedInCandidateScraper",
]

