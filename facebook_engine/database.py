import os
import sqlite3
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any, Optional

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "facebook_data.db")


def _get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Initializes tables for Facebook post history, comment engagement, and operational logs."""
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS fb_posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                target_group TEXT NOT NULL,
                caption TEXT NOT NULL,
                image_path TEXT,
                post_url TEXT,
                mode TEXT DEFAULT 'live',
                status TEXT NOT NULL,
                error_message TEXT,
                posted_at TEXT NOT NULL
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS fb_comments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                post_id TEXT,
                post_url TEXT,
                post_author TEXT,
                post_text TEXT,
                comment_text TEXT NOT NULL,
                target_group TEXT,
                matched_keyword TEXT,
                image_path TEXT,
                mode TEXT DEFAULT 'live',
                status TEXT NOT NULL,
                error_message TEXT,
                commented_at TEXT NOT NULL
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS fb_scanned_posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                post_id TEXT UNIQUE,
                author TEXT,
                content TEXT,
                matched_keyword TEXT,
                url TEXT,
                target_group TEXT,
                status TEXT DEFAULT 'scanned',
                scanned_at TEXT NOT NULL
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS fb_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                level TEXT NOT NULL,
                message TEXT NOT NULL
            )
        """)
        conn.commit()


# Initialize on import
init_db()


def add_log(level: str, message: str):
    """Appends an operational log entry."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    with _get_connection() as conn:
        conn.cursor().execute(
            "INSERT INTO fb_logs (timestamp, level, message) VALUES (?, ?, ?)",
            (now, level.upper(), message)
        )
        conn.commit()


# ── Standalone Post Operations ──────────────────────────────────────────────

def record_post(
    target_group: str,
    caption: str,
    image_path: Optional[str],
    post_url: Optional[str],
    mode: str,
    status: str,
    error_message: Optional[str] = None
) -> int:
    """Records a submitted Facebook standalone post in the audit trail."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO fb_posts (
                target_group, caption, image_path, post_url, mode, status,
                error_message, posted_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            target_group, caption, image_path, post_url, mode, status,
            error_message, now
        ))
        conn.commit()
        return cursor.lastrowid


def get_recent_posts(limit: int = 50) -> List[Dict[str, Any]]:
    """Returns recent submitted posts."""
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM fb_posts ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(row) for row in cursor.fetchall()]


def get_posts_today_count() -> int:
    """Returns number of successful/pending live posts made today (UTC)."""
    today_prefix = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM fb_posts WHERE status IN ('success', 'pending_approval') AND mode = 'live' AND posted_at LIKE ?",
            (f"{today_prefix}%",)
        )
        return cursor.fetchone()[0]


def has_image_been_posted(image_path: str, target_group: str) -> bool:
    """Checks if an image has already been posted to the given target group/feed."""
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM fb_posts WHERE image_path = ? AND target_group = ? AND status IN ('success', 'pending_approval')",
            (image_path, target_group.strip())
        )
        return cursor.fetchone()[0] > 0


# ── Comment & Engagement Operations ─────────────────────────────────────────

def record_comment(
    post_id: str,
    post_url: Optional[str],
    post_author: str,
    post_text: str,
    comment_text: str,
    target_group: str,
    matched_keyword: str,
    image_path: Optional[str],
    mode: str,
    status: str,
    error_message: Optional[str] = None
) -> int:
    """Records an autonomous comment placed under a Facebook group discussion."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO fb_comments (
                post_id, post_url, post_author, post_text, comment_text,
                target_group, matched_keyword, image_path, mode, status,
                error_message, commented_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            post_id, post_url, post_author, post_text, comment_text,
            target_group, matched_keyword, image_path, mode, status,
            error_message, now
        ))
        conn.commit()
        return cursor.lastrowid


def get_recent_comments(limit: int = 50) -> List[Dict[str, Any]]:
    """Returns recent comments placed under discussions."""
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM fb_comments ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(row) for row in cursor.fetchall()]


def get_recent_comment_texts(limit: int = 40) -> List[str]:
    """Returns recent comment texts for deduplication and entropy checks."""
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT comment_text FROM fb_comments ORDER BY id DESC LIMIT ?", (limit,))
        return [row[0] for row in cursor.fetchall()]


def get_comments_today_count() -> int:
    """Returns number of comments made today (UTC) to strictly honor daily limits."""
    today_prefix = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM fb_comments WHERE status = 'success' AND mode = 'live' AND commented_at LIKE ?",
            (f"{today_prefix}%",)
        )
        return cursor.fetchone()[0]


def normalize_fb_url(url: Optional[str]) -> str:
    """Strips ephemeral tracking and comment query parameters to get canonical post URL."""
    if not url:
        return ""
    clean = url.strip()
    if any(p in clean for p in ["permalink.php?", "photo.php?", "story.php?"]):
        try:
            base, qs = clean.split("?", 1)
            parts = qs.split("&")
            kept = [p for p in parts if any(p.startswith(k) for k in ["story_fbid=", "fbid=", "id="])]
            if kept:
                return f"{base}?{'&'.join(sorted(kept))}"
            return base
        except Exception:
            pass
    # Standard /posts/ or /videos/ URL: strip all query parameters
    return clean.split("?")[0].split("&")[0].rstrip("/")


def extract_fb_post_id(url: Optional[str]) -> Optional[str]:
    """Extracts the unique Facebook post or story identifier from URL."""
    if not url:
        return None
    import re
    # 1. /posts/pfbid... or /posts/123456
    m = re.search(r'/posts/(pfbid[a-zA-Z0-9]+|\d+)', url)
    if m:
        return m.group(1)
    # 2. story_fbid=pfbid... or story_fbid=123456
    m = re.search(r'story_fbid=(pfbid[a-zA-Z0-9]+|\d+)', url)
    if m:
        return m.group(1)
    # 3. fbid=123456
    m = re.search(r'fbid=(\d+)', url)
    if m:
        return m.group(1)
    # 4. /permalink/123456
    m = re.search(r'/permalink/(\d+)', url)
    if m:
        return m.group(1)
    return None


def is_post_commented(post_id: str, post_url: Optional[str] = None, post_snippet: Optional[str] = None) -> bool:
    """Checks if we have already commented on this post ID, canonical URL, or post content snippet."""
    if not post_id and not post_url and not post_snippet:
        return False

    clean_url = normalize_fb_url(post_url) if post_url else ""
    raw_pid = extract_fb_post_id(post_url) or post_id or ""
    canonical_id = f"fb_{raw_pid}" if raw_pid and not raw_pid.startswith("fb_") else raw_pid
    bare_id = raw_pid.replace("fb_", "") if raw_pid else ""

    with _get_connection() as conn:
        cursor = conn.cursor()
        like_pattern = f"{clean_url}%" if clean_url and len(clean_url) > 20 else ""
        
        # Check by ID or URL
        cursor.execute("""
            SELECT COUNT(*) FROM fb_comments 
            WHERE status IN ('success', 'pending_approval') AND (
                post_id = ? 
                OR post_id = ?
                OR post_id = ?
                OR post_url = ?
                OR post_url = ?
                OR (post_url LIKE ? AND ? != '')
            )
        """, (post_id, canonical_id, bare_id, post_url, clean_url, like_pattern, like_pattern))
        if cursor.fetchone()[0] > 0:
            return True

        # Check by post text snippet (content-invariant deduplication)
        if post_snippet and len(post_snippet.strip()) >= 25:
            clean_snip = post_snippet.strip()[:60]
            snip_pattern = f"%{clean_snip}%"
            cursor.execute("""
                SELECT COUNT(*) FROM fb_comments 
                WHERE status IN ('success', 'pending_approval') AND post_text LIKE ?
            """, (snip_pattern,))
            if cursor.fetchone()[0] > 0:
                return True

        return False


def is_author_recently_commented(author: str, hours: int = 24) -> bool:
    """Checks if we have commented on any post by this author within the given hours."""
    if not author or author.lower() in ("candidate", "unknown"):
        return False
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM fb_comments WHERE LOWER(post_author) = LOWER(?) AND status = 'success' AND commented_at >= ?",
            (author.strip(), cutoff)
        )
        return cursor.fetchone()[0] > 0


def save_scanned_post(
    post_id: str,
    author: str,
    content: str,
    matched_keyword: str,
    url: str,
    target_group: str,
    status: str = "scanned"
) -> bool:
    """Saves a scanned post for history tracking and UI audit trail."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with _get_connection() as conn:
        try:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR IGNORE INTO fb_scanned_posts (
                    post_id, author, content, matched_keyword, url, target_group, status, scanned_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (post_id, author, content, matched_keyword, url, target_group, status, now))
            conn.commit()
            return True
        except Exception:
            return False


def get_scanned_posts(limit: int = 50) -> List[Dict[str, Any]]:
    """Returns recently scanned discussions."""
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM fb_scanned_posts ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(row) for row in cursor.fetchall()]


def get_recent_logs(limit: int = 100) -> List[Dict[str, Any]]:
    """Returns recent log entries."""
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM fb_logs ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(row) for row in cursor.fetchall()]


def get_stats() -> Dict[str, Any]:
    """Returns cumulative engagement metrics."""
    with _get_connection() as conn:
        cursor = conn.cursor()
        total_posts = cursor.execute("SELECT COUNT(*) FROM fb_posts WHERE status = 'success'").fetchone()[0]
        total_comments = cursor.execute("SELECT COUNT(*) FROM fb_comments WHERE status = 'success'").fetchone()[0]
        total_scanned = cursor.execute("SELECT COUNT(*) FROM fb_scanned_posts").fetchone()[0]
        return {
            "total_posts": total_posts,
            "posts_today": get_posts_today_count(),
            "total_comments": total_comments,
            "comments_today": get_comments_today_count(),
            "total_scanned": total_scanned
        }

