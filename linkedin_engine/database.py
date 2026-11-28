import os
import re
import sqlite3
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any, Optional

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "linkedin_data.db")


def _get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS linkedin_comments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                post_id TEXT,
                post_url TEXT,
                post_author TEXT,
                post_text TEXT,
                comment_text TEXT NOT NULL,
                matched_keyword TEXT,
                mode TEXT DEFAULT 'live',
                status TEXT NOT NULL,
                error_message TEXT,
                commented_at TEXT NOT NULL
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS linkedin_scanned_posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                post_id TEXT UNIQUE,
                author TEXT,
                content TEXT,
                matched_keyword TEXT,
                url TEXT,
                status TEXT DEFAULT 'scanned',
                scanned_at TEXT NOT NULL
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS linkedin_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                level TEXT NOT NULL,
                message TEXT NOT NULL
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS linkedin_leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                profile_url TEXT UNIQUE NOT NULL,
                profile_slug TEXT UNIQUE,
                name TEXT,
                headline TEXT,
                location TEXT,
                keyword TEXT,
                source TEXT DEFAULT 'google_dork',
                connection_status TEXT DEFAULT 'unknown',
                outreach_status TEXT DEFAULT 'discovered',
                note_sent TEXT,
                dm_sent TEXT,
                discovered_at TEXT NOT NULL,
                last_action_at TEXT
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS linkedin_outreach_actions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                profile_url TEXT NOT NULL,
                candidate_name TEXT,
                action_type TEXT NOT NULL,
                message_text TEXT,
                status TEXT NOT NULL,
                mode TEXT DEFAULT 'dry_run',
                error_message TEXT,
                created_at TEXT NOT NULL
            )
        """)
        conn.commit()


init_db()


def add_log(level: str, message: str):
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    with _get_connection() as conn:
        conn.cursor().execute(
            "INSERT INTO linkedin_logs (timestamp, level, message) VALUES (?, ?, ?)",
            (now, level.upper(), message)
        )
        conn.commit()


def record_comment(
    post_id: str,
    post_url: Optional[str],
    post_author: str,
    post_text: str,
    comment_text: str,
    matched_keyword: str,
    mode: str,
    status: str,
    error_message: Optional[str] = None
) -> int:
    """Records an autonomous comment placed under a LinkedIn discussion."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO linkedin_comments (
                post_id, post_url, post_author, post_text, comment_text,
                matched_keyword, mode, status, error_message, commented_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            post_id, post_url, post_author, post_text, comment_text,
            matched_keyword, mode, status, error_message, now
        ))
        conn.commit()
        return cursor.lastrowid


def get_recent_comments(limit: int = 50) -> List[Dict[str, Any]]:
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM linkedin_comments ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(row) for row in cursor.fetchall()]


def get_recent_comment_texts(limit: int = 40) -> List[str]:
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT comment_text FROM linkedin_comments ORDER BY id DESC LIMIT ?", (limit,))
        return [row[0] for row in cursor.fetchall()]


def get_comments_today_count() -> int:
    today_prefix = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM linkedin_comments WHERE status = 'success' AND mode = 'live' AND commented_at LIKE ?",
            (f"{today_prefix}%",)
        )
        return cursor.fetchone()[0]


def is_post_commented(post_id: str, post_url: Optional[str] = None) -> bool:
    if not post_id and not post_url:
        return False
    with _get_connection() as conn:
        cursor = conn.cursor()
        if post_id and post_url:
            cursor.execute(
                "SELECT COUNT(*) FROM linkedin_comments WHERE (post_id = ? OR post_url = ?) AND status = 'success'",
                (post_id, post_url)
            )
        elif post_id:
            cursor.execute(
                "SELECT COUNT(*) FROM linkedin_comments WHERE post_id = ? AND status = 'success'",
                (post_id,)
            )
        else:
            cursor.execute(
                "SELECT COUNT(*) FROM linkedin_comments WHERE post_url = ? AND status = 'success'",
                (post_url,)
            )
        return cursor.fetchone()[0] > 0


def is_author_recently_commented(author: str, days: int = 7) -> bool:
    """Checks if we have commented on any post by this author within the given days (default: 7)."""
    if not author or author.lower() in ("candidate", "unknown", "linkedin member", "linkedin user"):
        return False
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM linkedin_comments WHERE LOWER(post_author) = LOWER(?) AND status = 'success' AND commented_at >= ?",
            (author.strip(), cutoff)
        )
        return cursor.fetchone()[0] > 0


def save_scanned_post(
    post_id: str,
    author: str,
    content: str,
    matched_keyword: str,
    url: str,
    status: str = "scanned"
) -> bool:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with _get_connection() as conn:
        try:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR IGNORE INTO linkedin_scanned_posts (
                    post_id, author, content, matched_keyword, url, status, scanned_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (post_id, author, content, matched_keyword, url, status, now))
            conn.commit()
            return True
        except Exception:
            return False


def get_scanned_posts(limit: int = 50) -> List[Dict[str, Any]]:
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM linkedin_scanned_posts ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(row) for row in cursor.fetchall()]


def get_recent_logs(limit: int = 100) -> List[Dict[str, Any]]:
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM linkedin_logs ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(row) for row in cursor.fetchall()]


def get_stats() -> Dict[str, Any]:
    with _get_connection() as conn:
        cursor = conn.cursor()
        total_comments = cursor.execute("SELECT COUNT(*) FROM linkedin_comments WHERE status = 'success'").fetchone()[0]
        total_scanned = cursor.execute("SELECT COUNT(*) FROM linkedin_scanned_posts").fetchone()[0]
        total_leads = cursor.execute("SELECT COUNT(*) FROM linkedin_leads").fetchone()[0]
        outreach_counts = get_outreach_counts_today()
        return {
            "total_comments": total_comments,
            "comments_today": get_comments_today_count(),
            "total_scanned": total_scanned,
            "total_leads": total_leads,
            "connects_today": outreach_counts.get("connects_today", 0),
            "dms_today": outreach_counts.get("dms_today", 0),
            "actions_today": outreach_counts.get("total_actions_today", 0)
        }


def save_lead(
    profile_url: str,
    name: str = "",
    headline: str = "",
    location: str = "",
    keyword: str = "",
    source: str = "google_dork"
) -> bool:
    """Saves a candidate profile discovered out-of-band without touching the user's LinkedIn session.
    Returns True ONLY if a net-new candidate was inserted into the database.
    """
    clean_url = profile_url.strip().split("?")[0].rstrip("/") + "/"
    slug_match = re.search(r'/in/([^/]+)', clean_url)
    slug = slug_match.group(1).lower() if slug_match else clean_url
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    with _get_connection() as conn:
        try:
            cursor = conn.cursor()
            # Check if lead already exists in database
            existing = cursor.execute(
                "SELECT id FROM linkedin_leads WHERE profile_url = ? OR profile_slug = ?",
                (clean_url, slug)
            ).fetchone()

            if existing:
                # Update existing candidate record if newer metadata is present
                cursor.execute("""
                    UPDATE linkedin_leads SET
                        name = COALESCE(NULLIF(?, ''), name),
                        headline = COALESCE(NULLIF(?, ''), headline),
                        location = COALESCE(NULLIF(?, ''), location),
                        keyword = COALESCE(NULLIF(?, ''), keyword)
                    WHERE id = ?
                """, (name.strip(), headline.strip(), location.strip(), keyword.strip(), existing[0]))
                conn.commit()
                return False  # Existing lead updated, not net-new!

            cursor.execute("""
                INSERT INTO linkedin_leads (
                    profile_url, profile_slug, name, headline, location, keyword, source, discovered_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (clean_url, slug, name.strip(), headline.strip(), location.strip(), keyword.strip(), source, now))
            conn.commit()
            return True  # Genuinely new candidate inserted!
        except Exception as e:
            add_log("WARN", f"Could not save lead {profile_url}: {str(e)[:80]}")
            return False


SENIOR_DISQUALIFIER_REGEX = re.compile(
    r'\b(?:senior|sr\.?|lead|principal|staff|architect|director|manager|vp|head of|chief|cto)\b|'
    r'\b(?:[4-9]|\d{2,})\+?\s*(?:years?|yrs?|yoe|year\'?s?)\b|'
    r'\b(?:not\s+seeking|not\s+looking)\b',
    re.IGNORECASE
)


def get_pending_leads(limit: int = 10, open_to_work_only: bool = True, max_yoe: int = 3) -> List[Dict[str, Any]]:
    """
    Retrieves candidates ready for outreach action.
    Strictly filters for active job seekers (Open to Work / Seeking opportunities)
    and strictly excludes senior candidates or those with >3 years of experience.
    """
    with _get_connection() as conn:
        cursor = conn.cursor()
        if open_to_work_only:
            # Fetch a buffer to filter down to <= 3 YoE
            fetch_limit = max(limit * 3, 30)
            cursor.execute("""
                SELECT * FROM linkedin_leads 
                WHERE outreach_status IN ('discovered', 'ready')
                  AND (
                      LOWER(headline) LIKE '%open to work%' OR
                      LOWER(headline) LIKE '%#opentowork%' OR
                      LOWER(headline) LIKE '%open for opportunit%' OR
                      LOWER(headline) LIKE '%open to opportunit%' OR
                      LOWER(headline) LIKE '%seeking opportunit%' OR
                      LOWER(headline) LIKE '%looking for opportunit%' OR
                      LOWER(headline) LIKE '%looking for roles%' OR
                      LOWER(headline) LIKE '%actively seeking%' OR
                      LOWER(headline) LIKE '%actively looking%' OR
                      LOWER(headline) LIKE '%immediate joiner%' OR
                      LOWER(headline) LIKE '%in transition%' OR
                      LOWER(headline) LIKE '%available for%'
                  )
                ORDER BY id ASC 
                LIMIT ?
            """, (fetch_limit,))
            candidates = [dict(row) for row in cursor.fetchall()]
            if max_yoe <= 3:
                filtered = [
                    c for c in candidates 
                    if not SENIOR_DISQUALIFIER_REGEX.search(c.get("headline") or "")
                ]
                return filtered[:limit]
            return candidates[:limit]
        else:
            cursor.execute("""
                SELECT * FROM linkedin_leads 
                WHERE outreach_status IN ('discovered', 'ready')
                ORDER BY id ASC 
                LIMIT ?
            """, (limit,))
            return [dict(row) for row in cursor.fetchall()]


def update_lead_status(
    profile_url: str,
    outreach_status: str,
    connection_status: Optional[str] = None,
    note_sent: Optional[str] = None,
    dm_sent: Optional[str] = None
):
    """Updates candidate status after outreach action."""
    clean_url = profile_url.strip().split("?")[0].rstrip("/") + "/"
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with _get_connection() as conn:
        cursor = conn.cursor()
        updates = ["outreach_status = ?", "last_action_at = ?"]
        params = [outreach_status, now]

        if connection_status:
            updates.append("connection_status = ?")
            params.append(connection_status)
        if note_sent:
            updates.append("note_sent = ?")
            params.append(note_sent)
        if dm_sent:
            updates.append("dm_sent = ?")
            params.append(dm_sent)

        params.append(clean_url)
        query = f"UPDATE linkedin_leads SET {', '.join(updates)} WHERE profile_url = ?"
        cursor.execute(query, params)
        conn.commit()


def record_outreach_action(
    profile_url: str,
    candidate_name: str,
    action_type: str,
    message_text: str,
    status: str,
    mode: str = "dry_run",
    error_message: Optional[str] = None
) -> int:
    """Records an outreach action (connection request, direct DM, open inmail)."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO linkedin_outreach_actions (
                profile_url, candidate_name, action_type, message_text, status, mode, error_message, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (profile_url, candidate_name, action_type, message_text, status, mode, error_message, now))
        conn.commit()
        return cursor.lastrowid


def get_outreach_counts_today() -> Dict[str, int]:
    """Returns today's outreach action totals to strictly enforce rate-limit ceilings."""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT 
                SUM(CASE WHEN action_type = 'connection_request' AND status = 'success' THEN 1 ELSE 0 END) as connects,
                SUM(CASE WHEN action_type = 'direct_dm' AND status = 'success' THEN 1 ELSE 0 END) as dms,
                COUNT(*) as total
            FROM linkedin_outreach_actions
            WHERE created_at >= ?
        """, (f"{today} 00:00:00",))
        row = cursor.fetchone()
        return {
            "connects_today": row[0] or 0,
            "dms_today": row[1] or 0,
            "total_actions_today": row[2] or 0
        }


def is_profile_actioned(profile_url: str) -> bool:
    """Checks whether a profile has already received outreach."""
    clean_url = profile_url.strip().split("?")[0].rstrip("/") + "/"
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT COUNT(*) FROM linkedin_outreach_actions 
            WHERE profile_url = ? AND status IN ('success', 'pending')
        """, (clean_url,))
        return cursor.fetchone()[0] > 0


def get_all_leads(limit: int = 10000) -> List[Dict[str, Any]]:
    """Retrieves discovered candidate leads for dashboard visualization."""
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, profile_url, name, headline, location, keyword, source, connection_status, outreach_status, note_sent, dm_sent, discovered_at, last_action_at
            FROM linkedin_leads
            ORDER BY id DESC
            LIMIT ?
        """, (limit,))
        return [dict(row) for row in cursor.fetchall()]


def get_recent_outreach_actions(limit: int = 50) -> List[Dict[str, Any]]:
    """Retrieves recent outreach history (connection notes & DMs) for dashboard visualization."""
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, profile_url, candidate_name, action_type, message_text, status, mode, error_message, created_at
            FROM linkedin_outreach_actions
            ORDER BY id DESC
            LIMIT ?
        """, (limit,))
        return [dict(row) for row in cursor.fetchall()]



