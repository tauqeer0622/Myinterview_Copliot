import sqlite3
import logging
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from telegram_engine.config import DB_PATH

logger = logging.getLogger("telegram_engine.database")


def get_connection(db_path: str = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA busy_timeout=30000")
    except Exception:
        pass
    return conn


def init_db(db_path: str = DB_PATH):
    """Initializes local SQLite tables for Telegram data with deduplication indexes."""
    conn = get_connection(db_path)
    cursor = conn.cursor()
    try:
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
    except Exception:
        pass

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS telegram_users (
            user_id TEXT PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            last_name TEXT,
            phone TEXT,
            source_channel TEXT,
            intent_tags TEXT,
            last_message TEXT,
            scraped_at TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS telegram_channels (
            channel_id TEXT PRIMARY KEY,
            title TEXT,
            username TEXT,
            entity_type TEXT,
            members_count INTEGER DEFAULT 0,
            status TEXT DEFAULT 'pending',
            last_scraped TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS telegram_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            level TEXT,
            message TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS telegram_outreach (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT UNIQUE NOT NULL,
            username TEXT,
            first_name TEXT,
            source_channel TEXT,
            intent_tags TEXT,
            step INTEGER DEFAULT 1,
            message_1 TEXT,
            message_2 TEXT,
            mode TEXT DEFAULT 'dry_run',
            status TEXT NOT NULL,
            error_message TEXT,
            sent_at TEXT NOT NULL,
            replied_at TEXT
        )
    """)

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tg_users_source ON telegram_users(source_channel)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tg_users_intent ON telegram_users(intent_tags)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tg_users_scraped ON telegram_users(scraped_at)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tg_outreach_status ON telegram_outreach(status)")

    conn.commit()
    conn.close()


def log_message(level: str, message: str, db_path: str = DB_PATH):
    """Append a log entry into the local database."""
    try:
        conn = get_connection(db_path)
        cursor = conn.cursor()
        now = datetime.now(timezone.utc).isoformat()
        cursor.execute(
            "INSERT INTO telegram_logs (timestamp, level, message) VALUES (?, ?, ?)",
            (now, level.upper(), message),
        )
        conn.commit()
        conn.close()
    except Exception as e:
        logger.error(f"Failed to write log to DB: {e}")


def upsert_user(user_data: Dict[str, Any], db_path: str = DB_PATH):
    """Upsert a single user into telegram_users with conflict handling."""
    conn = get_connection(db_path)
    cursor = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()

    cursor.execute("""
        INSERT INTO telegram_users (user_id, username, first_name, last_name, phone, source_channel, intent_tags, last_message, scraped_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            username = excluded.username,
            first_name = excluded.first_name,
            last_name = excluded.last_name,
            phone = excluded.phone,
            source_channel = excluded.source_channel,
            intent_tags = COALESCE(excluded.intent_tags, telegram_users.intent_tags),
            last_message = COALESCE(excluded.last_message, telegram_users.last_message),
            scraped_at = excluded.scraped_at
    """, (
        str(user_data.get("user_id", "")),
        user_data.get("username", ""),
        user_data.get("first_name", ""),
        user_data.get("last_name", ""),
        user_data.get("phone", ""),
        user_data.get("source_channel", ""),
        user_data.get("intent_tags", ""),
        user_data.get("last_message", ""),
        user_data.get("scraped_at", now),
    ))

    conn.commit()
    conn.close()


def upsert_users_batch(users_list: List[Dict[str, Any]], db_path: str = DB_PATH) -> int:
    """Batch upsert users with high performance."""
    if not users_list:
        return 0

    init_db(db_path)
    conn = get_connection(db_path)
    cursor = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()

    upsert_sql = """
        INSERT INTO telegram_users (user_id, username, first_name, last_name, phone, source_channel, intent_tags, last_message, scraped_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            username = excluded.username,
            first_name = excluded.first_name,
            last_name = excluded.last_name,
            phone = excluded.phone,
            source_channel = excluded.source_channel,
            intent_tags = CASE WHEN excluded.intent_tags != '' THEN excluded.intent_tags ELSE telegram_users.intent_tags END,
            last_message = CASE WHEN excluded.last_message != '' THEN excluded.last_message ELSE telegram_users.last_message END,
            scraped_at = excluded.scraped_at
    """

    rows = [
        (
            str(u.get("user_id", "")),
            u.get("username", ""),
            u.get("first_name", ""),
            u.get("last_name", ""),
            u.get("phone", ""),
            u.get("source_channel", ""),
            u.get("intent_tags", ""),
            u.get("last_message", ""),
            u.get("scraped_at", now),
        )
        for u in users_list
    ]

    cursor.executemany(upsert_sql, rows)
    conn.commit()
    saved_count = cursor.rowcount
    conn.close()
    return saved_count


def update_channel_status(channel_id: str, title: str, username: str, entity_type: str, members_count: int, status: str, db_path: str = DB_PATH):
    """Track channel scrape status in telegram_channels."""
    conn = get_connection(db_path)
    cursor = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()

    cursor.execute("""
        INSERT INTO telegram_channels (channel_id, title, username, entity_type, members_count, status, last_scraped)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(channel_id) DO UPDATE SET
            title = excluded.title,
            username = excluded.username,
            entity_type = excluded.entity_type,
            members_count = excluded.members_count,
            status = excluded.status,
            last_scraped = excluded.last_scraped
    """, (str(channel_id), title, username, entity_type, members_count, status, now))

    conn.commit()
    conn.close()


def get_stats(db_path: str = DB_PATH) -> Dict[str, Any]:
    """Return summary stats of the Telegram scraper engine."""
    init_db(db_path)
    conn = get_connection(db_path)
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM telegram_users")
    total_users = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM telegram_users WHERE username != ''")
    with_usernames = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(DISTINCT source_channel) FROM telegram_users")
    unique_channels = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM telegram_users WHERE intent_tags != ''")
    intent_leads = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM telegram_channels")
    scanned_channels = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM telegram_channels WHERE status = 'completed'")
    completed_channels = cursor.fetchone()[0]

    conn.close()
    return {
        "total_users": total_users,
        "with_usernames": with_usernames,
        "unique_channels": unique_channels,
        "intent_leads": intent_leads,
        "scanned_channels": scanned_channels,
        "completed_channels": completed_channels,
    }


def get_recent_leads(limit: int = 50, intent_filter: Optional[str] = None, db_path: str = DB_PATH) -> List[Dict[str, Any]]:
    """Retrieve recent scraped leads with optional intent filter."""
    init_db(db_path)
    conn = get_connection(db_path)
    cursor = conn.cursor()

    if intent_filter:
        cursor.execute(
            "SELECT * FROM telegram_users WHERE intent_tags LIKE ? ORDER BY scraped_at DESC LIMIT ?",
            (f"%{intent_filter}%", limit)
        )
    else:
        cursor.execute("SELECT * FROM telegram_users ORDER BY scraped_at DESC LIMIT ?", (limit,))

    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_all_users_for_export(db_path: str = DB_PATH) -> List[Dict[str, Any]]:
    """Fetch all users for CSV export."""
    init_db(db_path)
    conn = get_connection(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT user_id, username, first_name, last_name, phone, source_channel, intent_tags, last_message, scraped_at FROM telegram_users ORDER BY scraped_at DESC")
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_recent_logs(limit: int = 30, db_path: str = DB_PATH) -> List[Dict[str, Any]]:
    """Retrieve recent activity logs."""
    init_db(db_path)
    conn = get_connection(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM telegram_logs ORDER BY id DESC LIMIT ?", (limit,))
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_completed_channels(db_path: str = DB_PATH) -> Dict[str, Dict[str, Any]]:
    """
    Returns a fast lookup dictionary of all channels that have been scraped and completed.
    Keyed by channel_id, username (lowercased without @), and title (lowercased).
    """
    init_db(db_path)
    conn = get_connection(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT channel_id, title, username, entity_type, members_count, status, last_scraped FROM telegram_channels")
    rows = cursor.fetchall()
    conn.close()

    lookup: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        data = dict(r)
        cid = str(data.get("channel_id") or "").strip()
        uname = str(data.get("username") or "").lower().replace("@", "").strip()
        title = str(data.get("title") or "").lower().strip()

        if cid:
            lookup[cid] = data
        if uname:
            lookup[uname] = data
        if title:
            lookup[title] = data
    return lookup


def is_channel_completed_recently(target_key: str, cooldown_hours: int = 24, db_path: str = DB_PATH) -> bool:
    """
    Checks if a target has already completed scraping within the cooldown period (default 24h).
    """
    completed_map = get_completed_channels(db_path)
    clean_key = str(target_key).lower().replace("https://t.me/", "").replace("http://t.me/", "").replace("t.me/", "").replace("@", "").strip()

    data = completed_map.get(clean_key)
    if not data:
        return False

    status = data.get("status")
    if status not in ("completed", "completed_empty"):
        return False

    last_scraped = data.get("last_scraped")
    if not last_scraped:
        return False

    try:
        scraped_dt = datetime.fromisoformat(last_scraped)
        elapsed_hours = (datetime.now(timezone.utc) - scraped_dt).total_seconds() / 3600.0
        return elapsed_hours < cooldown_hours
    except Exception:
        # If timestamp parsing fails, assume completed if members_count > 0
        return bool(data.get("members_count", 0) > 0)


# ── Safeguarded 2-Step DM Outreach Helpers ───────────────────────────────────

def get_outreach_eligible_users(limit: int = 15, db_path: str = DB_PATH) -> List[Dict[str, Any]]:
    """
    Fetches users who have a public @username and have NOT been messaged yet.
    Prioritizes high-intent leads (those with specific career/interview intent_tags).
    """
    init_db(db_path)
    conn = get_connection(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT u.user_id, u.username, u.first_name, u.last_name, u.source_channel, u.intent_tags, u.last_message
        FROM telegram_users u
        LEFT JOIN telegram_outreach o ON u.user_id = o.user_id
        WHERE o.user_id IS NULL
          AND u.username IS NOT NULL
          AND u.username != ''
          AND LOWER(u.username) NOT LIKE '%bot'
        ORDER BY
          CASE WHEN u.intent_tags IS NOT NULL AND u.intent_tags != '' AND u.intent_tags != 'scraped_member' THEN 0 ELSE 1 END,
          u.scraped_at DESC
        LIMIT ?
    """, (limit,))
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def record_tg_outreach(
    user_id: str,
    username: str,
    first_name: str,
    source_channel: str,
    intent_tags: str,
    message_1: str,
    status: str,
    mode: str = "dry_run",
    error_message: Optional[str] = None,
    db_path: str = DB_PATH
):
    """Records a Step 1 outreach attempt in telegram_outreach."""
    init_db(db_path)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    conn = get_connection(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO telegram_outreach (
            user_id, username, first_name, source_channel, intent_tags,
            step, message_1, mode, status, error_message, sent_at
        ) VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            status = excluded.status,
            mode = excluded.mode,
            message_1 = excluded.message_1,
            error_message = excluded.error_message,
            sent_at = excluded.sent_at
    """, (
        str(user_id), username, first_name or "", source_channel or "",
        intent_tags or "", message_1, mode, status, error_message, now
    ))
    conn.commit()
    conn.close()


def update_tg_outreach_step2(
    user_id: str,
    message_2: str,
    status: str = "sent_step2",
    db_path: str = DB_PATH
):
    """Records Step 2 (invite link reply) after a user responds to Step 1."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    conn = get_connection(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE telegram_outreach
        SET step = 2, message_2 = ?, status = ?, replied_at = ?
        WHERE user_id = ?
    """, (message_2, status, now, str(user_id)))
    conn.commit()
    conn.close()


def get_awaiting_reply_users(limit: int = 30, db_path: str = DB_PATH) -> List[Dict[str, Any]]:
    """Returns users who received Step 1 live and haven't received Step 2 yet."""
    init_db(db_path)
    conn = get_connection(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM telegram_outreach
        WHERE step = 1 AND status = 'sent_step1' AND mode = 'live'
        ORDER BY id DESC
        LIMIT ?
    """, (limit,))
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_tg_outreach_count_today(db_path: str = DB_PATH) -> int:
    """Returns how many live Step 1 cold DMs were sent today (UTC)."""
    init_db(db_path)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    conn = get_connection(db_path)
    cursor = conn.cursor()
    cnt = cursor.execute("""
        SELECT COUNT(*) FROM telegram_outreach
        WHERE mode = 'live' AND status IN ('sent_step1', 'replied', 'sent_step2')
          AND sent_at >= ?
    """, (f"{today} 00:00:00",)).fetchone()[0]
    conn.close()
    return cnt or 0


def get_recent_tg_outreach(limit: int = 50, db_path: str = DB_PATH) -> List[Dict[str, Any]]:
    """Fetches recent outreach actions for the Dashboard."""
    init_db(db_path)
    conn = get_connection(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM telegram_outreach ORDER BY id DESC LIMIT ?", (limit,))
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_tg_outreach_stats(db_path: str = DB_PATH) -> Dict[str, int]:
    """Returns aggregate outreach statistics."""
    init_db(db_path)
    conn = get_connection(db_path)
    cursor = conn.cursor()
    sent_step1 = cursor.execute("SELECT COUNT(*) FROM telegram_outreach WHERE status = 'sent_step1' AND mode = 'live'").fetchone()[0]
    sent_step2 = cursor.execute("SELECT COUNT(*) FROM telegram_outreach WHERE status = 'sent_step2' AND mode = 'live'").fetchone()[0]
    dry_runs = cursor.execute("SELECT COUNT(*) FROM telegram_outreach WHERE mode = 'dry_run'").fetchone()[0]
    conn.close()
    return {
        "sent_today": get_tg_outreach_count_today(db_path),
        "total_step1_live": sent_step1 or 0,
        "total_step2_live": sent_step2 or 0,
        "total_dry_runs": dry_runs or 0,
    }



