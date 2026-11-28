import os
import sqlite3
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any, Optional

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "x_data.db")


def _get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tweet_id TEXT UNIQUE,
                author TEXT,
                content TEXT,
                keyword TEXT,
                url TEXT,
                status TEXT,
                created_at TEXT
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS comments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tweet_id TEXT,
                author TEXT,
                reply_text TEXT,
                mode TEXT,
                status TEXT,
                error_message TEXT,
                image_attached INTEGER DEFAULT 0,
                created_at TEXT
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS restricted_users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE,
                reason TEXT,
                created_at TEXT
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT,
                level TEXT,
                message TEXT
            )
        """)
        conn.commit()


init_db()


def add_log(level: str, message: str):
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    with _get_connection() as conn:
        conn.cursor().execute(
            "INSERT INTO logs (timestamp, level, message) VALUES (?, ?, ?)",
            (now, level.upper(), message)
        )
        conn.commit()


def save_post(tweet_id: str, author: str, content: str, keyword: str, url: str, status: str = "scanned") -> bool:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with _get_connection() as conn:
        try:
            conn.cursor().execute("""
                INSERT OR IGNORE INTO posts (tweet_id, author, content, keyword, url, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (tweet_id, author, content, keyword, url, status, now))
            conn.commit()
            return True
        except Exception:
            return False


def update_post_status(tweet_id: str, status: str):
    with _get_connection() as conn:
        conn.cursor().execute("UPDATE posts SET status = ? WHERE tweet_id = ?", (status, tweet_id))
        conn.commit()


def is_tweet_processed(tweet_id: str) -> bool:
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM posts WHERE tweet_id = ?", (tweet_id,))
        return cursor.fetchone()[0] > 0


def save_comment(
    tweet_id: str,
    author: str,
    reply_text: str,
    mode: str,
    status: str,
    error_message: Optional[str] = None,
    image_attached: int = 0
) -> int:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO comments (tweet_id, author, reply_text, mode, status, error_message, image_attached, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (tweet_id, author, reply_text, mode, status, error_message, image_attached, now))
        conn.commit()
        return cursor.lastrowid


def get_daily_comment_count() -> int:
    today_prefix = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM comments WHERE status = 'success' AND mode = 'live' AND created_at LIKE ?",
            (f"{today_prefix}%",)
        )
        return cursor.fetchone()[0]


def has_replied_to_author_recently(author: str, hours: int = 24) -> bool:
    if not author or author.lower() in ("candidate", "unknown"):
        return False
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM comments WHERE LOWER(author) = LOWER(?) AND status = 'success' AND created_at >= ?",
            (author.strip().replace("@", ""), cutoff)
        )
        return cursor.fetchone()[0] > 0


def get_consecutive_image_comments_count() -> int:
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT image_attached FROM comments WHERE status = 'success' ORDER BY id DESC LIMIT 10")
        rows = cursor.fetchall()
        count = 0
        for r in rows:
            if r[0] == 1:
                count += 1
            else:
                break
        return count


def is_user_restricted(username: str) -> bool:
    if not username:
        return False
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM restricted_users WHERE LOWER(username) = LOWER(?)", (username.strip().replace("@", ""),))
        return cursor.fetchone()[0] > 0


def add_restricted_user(username: str, reason: str = "replies_restricted"):
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with _get_connection() as conn:
        conn.cursor().execute(
            "INSERT OR IGNORE INTO restricted_users (username, reason, created_at) VALUES (?, ?, ?)",
            (username.strip().replace("@", ""), reason, now)
        )
        conn.commit()


def get_recent_posts(limit: int = 50) -> List[Dict[str, Any]]:
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM posts ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(row) for row in cursor.fetchall()]


def get_recent_comments(limit: int = 50) -> List[Dict[str, Any]]:
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT c.*, p.url as post_url
            FROM comments c
            LEFT JOIN posts p ON c.tweet_id = p.tweet_id
            ORDER BY c.id DESC LIMIT ?
        """, (limit,))
        rows = [dict(row) for row in cursor.fetchall()]
        for r in rows:
            if not r.get("post_url") and r.get("tweet_id"):
                r["post_url"] = f"https://x.com/i/web/status/{r['tweet_id']}"
        return rows


def get_recent_comment_texts(limit: int = 40) -> List[str]:
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT reply_text FROM comments ORDER BY id DESC LIMIT ?", (limit,))
        return [row[0] for row in cursor.fetchall()]


def get_recent_logs(limit: int = 100) -> List[Dict[str, Any]]:
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM logs ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(row) for row in cursor.fetchall()]


def get_pending_drafts(expiry_hours: int = 8) -> List[Dict[str, Any]]:
    """
    Returns all comments waiting for human approval.
    Automatically marks drafts older than expiry_hours as 'expired'.
    """
    now = datetime.now(timezone.utc)
    cutoff = (now - timedelta(hours=expiry_hours)).strftime("%Y-%m-%d %H:%M:%S")

    with _get_connection() as conn:
        cursor = conn.cursor()
        # 1. Expire stale drafts
        cursor.execute(
            "UPDATE comments SET status = 'expired' WHERE status = 'pending_approval' AND created_at < ?",
            (cutoff,)
        )
        conn.commit()

        # 2. Fetch pending drafts with post context
        cursor.execute("""
            SELECT c.*, p.content as post_content, p.url as post_url, p.keyword
            FROM comments c
            LEFT JOIN posts p ON c.tweet_id = p.tweet_id
            WHERE c.status = 'pending_approval'
            ORDER BY c.id DESC
        """)
        rows = [dict(row) for row in cursor.fetchall()]

        # Calculate remaining time for display
        for r in rows:
            if not r.get("post_url") and r.get("tweet_id"):
                r["post_url"] = f"https://x.com/i/web/status/{r['tweet_id']}"
            created_str = r.get("created_at") or ""
            try:
                created_dt = datetime.strptime(created_str, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
                age_seconds = (now - created_dt).total_seconds()
                remaining_seconds = max(0, (expiry_hours * 3600) - age_seconds)
                hrs = int(remaining_seconds // 3600)
                mins = int((remaining_seconds % 3600) // 60)
                r["time_left_str"] = f"{hrs}h {mins}m"
                r["expires_in_seconds"] = int(remaining_seconds)
            except Exception:
                r["time_left_str"] = f"{expiry_hours}h"
                r["expires_in_seconds"] = expiry_hours * 3600

        return rows


def get_pending_draft_count() -> int:
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM comments WHERE status = 'pending_approval'")
        return cursor.fetchone()[0]


def mark_draft_approved(comment_id: int, edited_text: Optional[str] = None) -> bool:
    """Marks a draft as approved in the database, updating reply text if modified."""
    with _get_connection() as conn:
        cursor = conn.cursor()
        clean_text = (edited_text or "").strip()
        if clean_text:
            cursor.execute(
                "UPDATE comments SET status = 'approved', reply_text = ? WHERE id = ? AND status = 'pending_approval'",
                (clean_text, comment_id)
            )
        else:
            cursor.execute(
                "UPDATE comments SET status = 'approved' WHERE id = ? AND status = 'pending_approval'",
                (comment_id,)
            )
        conn.commit()
        return cursor.rowcount > 0


def get_approved_drafts() -> List[Dict[str, Any]]:
    """Fetches all drafts approved by user waiting to be posted to X."""
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT c.*, p.content as post_content, p.url as post_url
            FROM comments c
            LEFT JOIN posts p ON c.tweet_id = p.tweet_id
            WHERE c.status = 'approved'
            ORDER BY c.id ASC
        """)
        rows = [dict(row) for row in cursor.fetchall()]
        for r in rows:
            if not r.get("post_url") and r.get("tweet_id"):
                r["post_url"] = f"https://x.com/i/web/status/{r['tweet_id']}"
        return rows


def get_draft_by_id(comment_id: int) -> Optional[Dict[str, Any]]:
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT c.*, p.content as post_content, p.url as post_url
            FROM comments c
            LEFT JOIN posts p ON c.tweet_id = p.tweet_id
            WHERE c.id = ?
        """, (comment_id,))
        row = cursor.fetchone()
        if not row:
            return None
        res = dict(row)
        if not res.get("post_url") and res.get("tweet_id"):
            res["post_url"] = f"https://x.com/i/web/status/{res['tweet_id']}"
        return res


def update_comment_status(
    comment_id: int,
    status: str,
    error_message: Optional[str] = None,
    reply_text: Optional[str] = None
):
    with _get_connection() as conn:
        cursor = conn.cursor()
        if reply_text is not None:
            cursor.execute(
                "UPDATE comments SET status = ?, error_message = ?, reply_text = ? WHERE id = ?",
                (status, error_message, reply_text, comment_id)
            )
        else:
            cursor.execute(
                "UPDATE comments SET status = ?, error_message = ? WHERE id = ?",
                (status, error_message, comment_id)
            )
        conn.commit()


def get_stats() -> Dict[str, Any]:
    with _get_connection() as conn:
        cursor = conn.cursor()
        total_scanned = cursor.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
        total_comments = cursor.execute("SELECT COUNT(*) FROM comments WHERE status = 'success'").fetchone()[0]
        comments_today = get_daily_comment_count()
        return {
            "total_scanned": total_scanned,
            "total_comments": total_comments,
            "comments_today": comments_today
        }

