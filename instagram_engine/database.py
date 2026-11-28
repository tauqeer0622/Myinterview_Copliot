import os
import sqlite3
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any, Optional

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "instagram_data.db")


def _get_connection():
    conn = sqlite3.connect(DB_PATH, timeout=20.0)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Initializes SQLite schema for Instagram comments, scanned posts, and audit logs."""
    with _get_connection() as conn:
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS instagram_comments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                post_id TEXT,
                post_url TEXT,
                post_author TEXT,
                post_caption TEXT,
                comment_text TEXT,
                hashtag TEXT,
                mode TEXT DEFAULT 'live',
                status TEXT DEFAULT 'success',
                error_message TEXT,
                commented_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS instagram_scanned_posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                post_id TEXT UNIQUE,
                post_url TEXT,
                author TEXT,
                caption TEXT,
                hashtag TEXT,
                status TEXT DEFAULT 'scanned',
                scanned_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS instagram_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                level TEXT,
                message TEXT
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS instagram_auto_dms (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                comment_id TEXT UNIQUE,
                user_id TEXT,
                username TEXT,
                media_id TEXT,
                comment_text TEXT,
                dm_text TEXT,
                status TEXT,
                error_message TEXT,
                sent_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ig_comments_date ON instagram_comments(commented_at)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ig_comments_author ON instagram_comments(post_author)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ig_comments_url ON instagram_comments(post_url)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ig_scanned_post_id ON instagram_scanned_posts(post_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ig_auto_dms_comment_id ON instagram_auto_dms(comment_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ig_auto_dms_date ON instagram_auto_dms(sent_at)")
        conn.commit()


# Initialize database upon module load
init_db()


def add_log(level: str, message: str):
    """Appends an operational log entry."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO instagram_logs (timestamp, level, message) VALUES (?, ?, ?)",
            (now, level.upper(), message)
        )
        conn.commit()


def record_comment(
    post_id: str,
    post_url: Optional[str],
    post_author: str,
    post_caption: str,
    comment_text: str,
    hashtag: str,
    mode: str,
    status: str,
    error_message: Optional[str] = None
) -> int:
    """Records an autonomous comment placed under an Instagram Reel or post."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO instagram_comments (
                post_id, post_url, post_author, post_caption, comment_text,
                hashtag, mode, status, error_message, commented_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            post_id, post_url, post_author, post_caption, comment_text,
            hashtag, mode, status, error_message, now
        ))
        conn.commit()
        return cursor.lastrowid


def get_recent_comments(limit: int = 50) -> List[Dict[str, Any]]:
    """Returns recent comments placed under Instagram discussions."""
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM instagram_comments ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(row) for row in cursor.fetchall()]


def get_recent_comment_texts(limit: int = 40) -> List[str]:
    """Returns recent comment texts for deduplication and entropy checks."""
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT comment_text FROM instagram_comments ORDER BY id DESC LIMIT ?", (limit,))
        return [row[0] for row in cursor.fetchall()]


def get_comments_today_count() -> int:
    """Returns number of comments made today (UTC) to strictly honor daily quotas."""
    today_prefix = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM instagram_comments WHERE status = 'success' AND mode = 'live' AND commented_at LIKE ?",
            (f"{today_prefix}%",)
        )
        return cursor.fetchone()[0]


def is_post_commented(post_id: str, post_url: Optional[str] = None, retry_failed_hours: int = 24) -> bool:
    """
    Checks if we have already commented on this post ID or canonical URL.
    - Permanently skips if already successfully commented.
    - Skips if an attempt recently failed, locked, or was rate-limited within retry_failed_hours (prevents infinite retry loops).
    """
    if not post_id and not post_url:
        return False
    recent_cutoff = (datetime.now(timezone.utc) - timedelta(hours=retry_failed_hours)).strftime("%Y-%m-%d %H:%M:%S")
    with _get_connection() as conn:
        cursor = conn.cursor()
        # 1. Permanently check successful comments
        if post_id and post_url:
            cursor.execute(
                "SELECT COUNT(*) FROM instagram_comments WHERE (post_id = ? OR post_url = ?) AND status = 'success'",
                (post_id, post_url)
            )
        elif post_id:
            cursor.execute(
                "SELECT COUNT(*) FROM instagram_comments WHERE post_id = ? AND status = 'success'",
                (post_id,)
            )
        else:
            cursor.execute(
                "SELECT COUNT(*) FROM instagram_comments WHERE post_url = ? AND status = 'success'",
                (post_url,)
            )
        if cursor.fetchone()[0] > 0:
            return True

        # 2. Check recent failed/locked/rate-limited attempts to prevent endless re-targeting
        if post_id and post_url:
            cursor.execute(
                "SELECT COUNT(*) FROM instagram_comments WHERE (post_id = ? OR post_url = ?) AND status IN ('failed', 'action_blocked', 'rate_limited') AND commented_at >= ?",
                (post_id, post_url, recent_cutoff)
            )
        elif post_id:
            cursor.execute(
                "SELECT COUNT(*) FROM instagram_comments WHERE post_id = ? AND status IN ('failed', 'action_blocked', 'rate_limited') AND commented_at >= ?",
                (post_id, recent_cutoff)
            )
        else:
            cursor.execute(
                "SELECT COUNT(*) FROM instagram_comments WHERE post_url = ? AND status IN ('failed', 'action_blocked', 'rate_limited') AND commented_at >= ?",
                (post_url, recent_cutoff)
            )
        return cursor.fetchone()[0] > 0


def is_author_recently_commented(author: str, hours: int = 168) -> bool:
    """Enforces strict 7-day (168h) author cooldown. Never comment on the same creator twice within 7 days."""
    if not author or author.lower() in ("creator", "unknown", "instagrammer"):
        return False
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM instagram_comments WHERE LOWER(post_author) = LOWER(?) AND status = 'success' AND commented_at >= ?",
            (author.strip(), cutoff)
        )
        return cursor.fetchone()[0] > 0


def save_scanned_post(post_id: str, author: str, caption: str, hashtag: str, post_url: str):
    """Saves a scanned post into the discovery catalog."""
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR IGNORE INTO instagram_scanned_posts (post_id, author, caption, hashtag, post_url)
            VALUES (?, ?, ?, ?, ?)
        """, (post_id, author, caption[:400], hashtag, post_url))
        conn.commit()


def get_scanned_posts(limit: int = 50) -> List[Dict[str, Any]]:
    """Returns recently scanned Instagram posts."""
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM instagram_scanned_posts ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(row) for row in cursor.fetchall()]


def get_recent_logs(limit: int = 100) -> List[Dict[str, Any]]:
    """Returns recent log messages."""
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM instagram_logs ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(row) for row in cursor.fetchall()]


def get_stats() -> Dict[str, Any]:
    """Returns cumulative statistics for the Instagram engine."""
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM instagram_comments WHERE status = 'success' AND mode = 'live'")
        total_live_comments = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM instagram_scanned_posts")
        total_scanned = cursor.fetchone()[0]

        today_comments = get_comments_today_count()
        today_auto_dms = get_auto_dms_count_today()

        return {
            "total_live_comments": total_live_comments,
            "today_comments": today_comments,
            "today_auto_dms": today_auto_dms,
            "total_scanned_posts": total_scanned
        }


def is_comment_already_processed(comment_id: str) -> bool:
    """Checks if a comment ID has already received an automated DM response."""
    if not comment_id:
        return False
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM instagram_auto_dms WHERE comment_id = ?", (str(comment_id),))
        return cursor.fetchone()[0] > 0


def record_auto_dm(
    comment_id: str,
    user_id: str,
    username: Optional[str],
    media_id: Optional[str],
    comment_text: str,
    dm_text: str,
    status: str,
    error_message: Optional[str] = None
) -> int:
    """Records an automated DM dispatched to an Instagram user."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO instagram_auto_dms (
                comment_id, user_id, username, media_id, comment_text,
                dm_text, status, error_message, sent_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            str(comment_id), str(user_id), username or "", media_id or "",
            comment_text, dm_text, status, error_message, now
        ))
        conn.commit()
        return cursor.lastrowid


def get_auto_dms_count_today() -> int:
    """Returns total auto-DMs sent today (UTC)."""
    today_prefix = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM instagram_auto_dms WHERE status IN ('sent', 'dry_run') AND sent_at LIKE ?",
            (f"{today_prefix}%",)
        )
        return cursor.fetchone()[0]


def get_recent_auto_dms(limit: int = 50) -> List[Dict[str, Any]]:
    """Returns recently dispatched auto-DMs."""
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM instagram_auto_dms ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(row) for row in cursor.fetchall()]


