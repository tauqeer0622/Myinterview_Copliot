import os
import sqlite3
import json
from datetime import datetime, timezone
from typing import List, Dict, Optional, Any

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "discord_data.db")

def get_connection():
    conn = sqlite3.connect(DB_PATH, timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA busy_timeout=30000")
    except Exception:
        pass
    return conn

def init_db():
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA synchronous=NORMAL")
    except Exception:
        pass
    
    # 1. High-Intent Discussion Leads
    cur.execute("""
    CREATE TABLE IF NOT EXISTS discord_leads (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        author_id TEXT,
        username TEXT NOT NULL,
        display_name TEXT,
        server_name TEXT NOT NULL,
        channel_name TEXT NOT NULL,
        content TEXT NOT NULL,
        intent_tag TEXT DEFAULT 'general',
        links TEXT,
        scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        status TEXT DEFAULT 'new',
        notes TEXT,
        UNIQUE(server_name, channel_name, username, content)
    )
    """)
    
    # 2. Unique Scraped Users / Candidates Index
    cur.execute("""
    CREATE TABLE IF NOT EXISTS discord_users (
        user_id TEXT PRIMARY KEY,
        username TEXT NOT NULL,
        display_name TEXT,
        server_name TEXT NOT NULL,
        roles TEXT,
        intent_tags TEXT,
        last_active TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        lead_count INTEGER DEFAULT 1,
        status TEXT DEFAULT 'new'
    )
    """)
    
    # 3. Scanned Channel Tracker
    cur.execute("""
    CREATE TABLE IF NOT EXISTS discord_scanned_channels (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        server_name TEXT NOT NULL,
        channel_name TEXT NOT NULL,
        last_scanned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        messages_found INTEGER DEFAULT 0,
        leads_found INTEGER DEFAULT 0,
        UNIQUE(server_name, channel_name)
    )
    """)
    
    # 4. Activity Logs
    cur.execute("""
    CREATE TABLE IF NOT EXISTS discord_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        level TEXT NOT NULL,
        message TEXT NOT NULL
    )
    """)

    # 5. Persistent Guild Scrape Checkpoints (Resumes seamlessly across restarts)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS discord_guild_checkpoints (
        guild_id TEXT PRIMARY KEY,
        guild_name TEXT NOT NULL,
        status TEXT DEFAULT 'pending',
        queue_json TEXT DEFAULT '[]',
        visited_json TEXT DEFAULT '[]',
        discovered_count INTEGER DEFAULT 0,
        last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # 6. Safeguarded 2-Step DM Outreach History
    cur.execute("""
    CREATE TABLE IF NOT EXISTS discord_outreach (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT UNIQUE NOT NULL,
        username TEXT,
        display_name TEXT,
        server_name TEXT,
        intent_tags TEXT,
        dm_channel_id TEXT,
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
    cur.execute("CREATE INDEX IF NOT EXISTS idx_dc_outreach_status ON discord_outreach(status)")
    
    conn.commit()
    conn.close()

def log_activity(level: str, message: str):
    conn = None
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("INSERT INTO discord_logs (level, message) VALUES (?, ?)", (level, message))
        conn.commit()
    except Exception:
        pass
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass

def save_lead(
    username: str,
    display_name: str,
    server_name: str,
    channel_name: str,
    content: str,
    intent_tag: str = "general",
    author_id: Optional[str] = None,
    links: Optional[List[str]] = None
) -> bool:
    """Save a high-intent student/job-seeker lead and upsert into discord_users."""
    conn = get_connection()
    cur = conn.cursor()
    links_json = json.dumps(links or [])
    lead_saved = False
    
    try:
        cur.execute("""
        INSERT INTO discord_leads 
        (author_id, username, display_name, server_name, channel_name, content, intent_tag, links)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (author_id or username, username, display_name or username, server_name, channel_name, content, intent_tag, links_json))
        lead_saved = True
    except sqlite3.IntegrityError:
        # Already captured this exact message snippet
        pass
    
    # Upsert user record
    uid = author_id or f"{server_name}_{username}"
    cur.execute("""
    INSERT INTO discord_users (user_id, username, display_name, server_name, intent_tags, last_active, lead_count)
    VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, 1)
    ON CONFLICT(user_id) DO UPDATE SET
        display_name = COALESCE(excluded.display_name, discord_users.display_name),
        server_name = excluded.server_name,
        intent_tags = excluded.intent_tags,
        last_active = CURRENT_TIMESTAMP,
        lead_count = discord_users.lead_count + 1
    """, (uid, username, display_name or username, server_name, intent_tag))
    
    conn.commit()
    conn.close()
    return lead_saved

def record_channel_scan(server_name: str, channel_name: str, messages_found: int, leads_found: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
    INSERT INTO discord_scanned_channels (server_name, channel_name, last_scanned_at, messages_found, leads_found)
    VALUES (?, ?, CURRENT_TIMESTAMP, ?, ?)
    ON CONFLICT(server_name, channel_name) DO UPDATE SET
        last_scanned_at = CURRENT_TIMESTAMP,
        messages_found = discord_scanned_channels.messages_found + excluded.messages_found,
        leads_found = discord_scanned_channels.leads_found + excluded.leads_found
    """, (server_name, channel_name, messages_found, leads_found))
    conn.commit()
    conn.close()

def get_leads(limit: int = 50, intent_filter: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = get_connection()
    cur = conn.cursor()
    if intent_filter and intent_filter != "all":
        cur.execute("SELECT * FROM discord_leads WHERE intent_tag = ? ORDER BY id DESC LIMIT ?", (intent_filter, limit))
    else:
        cur.execute("SELECT * FROM discord_leads ORDER BY id DESC LIMIT ?", (limit,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows

def get_scraped_users(limit: int = 50) -> List[Dict[str, Any]]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM discord_users ORDER BY lead_count DESC, last_active DESC LIMIT ?", (limit,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows

def get_stats() -> Dict[str, Any]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM discord_leads")
    total_leads = cur.fetchone()[0]
    
    cur.execute("SELECT COUNT(*) FROM discord_users")
    total_users = cur.fetchone()[0]
    
    cur.execute("SELECT COUNT(*) FROM discord_scanned_channels")
    total_channels = cur.fetchone()[0]
    
    cur.execute("SELECT intent_tag, COUNT(*) FROM discord_leads GROUP BY intent_tag")
    intents = {r[0]: r[1] for r in cur.fetchall()}
    conn.close()
    
    return {
        "total_leads": total_leads,
        "total_users": total_users,
        "total_channels": total_channels,
        "intent_breakdown": intents
    }

def get_logs(limit: int = 50) -> List[Dict[str, Any]]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM discord_logs ORDER BY id DESC LIMIT ?", (limit,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows

def get_guild_checkpoint(guild_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve checkpoint state for a specific guild to enable seamless resumption."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM discord_guild_checkpoints WHERE guild_id = ?", (str(guild_id),))
    row = cur.fetchone()
    conn.close()
    if row:
        d = dict(row)
        try:
            d["queue"] = json.loads(d.get("queue_json") or "[]")
        except Exception:
            d["queue"] = []
        try:
            d["visited"] = json.loads(d.get("visited_json") or "[]")
        except Exception:
            d["visited"] = []
        return d
    return None

def save_guild_checkpoint(
    guild_id: str,
    guild_name: str,
    status: str,
    queue: List[str],
    visited: List[str],
    discovered_count: int
):
    """Save or update checkpoint state for a guild in SQLite."""
    conn = get_connection()
    cur = conn.cursor()
    queue_json = json.dumps(list(queue))
    visited_json = json.dumps(list(visited))
    cur.execute("""
    INSERT INTO discord_guild_checkpoints (guild_id, guild_name, status, queue_json, visited_json, discovered_count, last_updated)
    VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
    ON CONFLICT(guild_id) DO UPDATE SET
        guild_name = excluded.guild_name,
        status = excluded.status,
        queue_json = excluded.queue_json,
        visited_json = excluded.visited_json,
        discovered_count = excluded.discovered_count,
        last_updated = CURRENT_TIMESTAMP
    """, (str(guild_id), guild_name, status, queue_json, visited_json, discovered_count))
    conn.commit()
    conn.close()

def get_all_guild_checkpoints() -> List[Dict[str, Any]]:
    """Retrieve all guild checkpoints."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM discord_guild_checkpoints ORDER BY last_updated DESC")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows

def get_indexed_user_ids_for_server(server_name: str) -> set:
    """Get all existing user IDs already recorded for this server to avoid duplicate overhead."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT author_id FROM discord_leads WHERE server_name = ? AND author_id IS NOT NULL", (server_name,))
    ids = {r[0] for r in cur.fetchall() if r[0]}
    conn.close()
    return ids


# ── Safeguarded 2-Step Discord DM Outreach Helpers ───────────────────────────

def get_discord_outreach_eligible_users(limit: int = 10) -> List[Dict[str, Any]]:
    """
    Fetches numeric Snowflake user_ids from discord_users who haven't been messaged yet.
    Prioritizes high-intent career/interview leads over generic members.
    """
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT u.user_id, u.username, u.display_name, u.server_name, u.roles, u.intent_tags
        FROM discord_users u
        LEFT JOIN discord_outreach o ON u.user_id = o.user_id
        WHERE o.user_id IS NULL
          AND u.user_id GLOB '[0-9]*'
          AND LENGTH(u.user_id) >= 15
        ORDER BY
          CASE WHEN u.intent_tags IS NOT NULL AND u.intent_tags != '' AND u.intent_tags != 'general' AND u.intent_tags != 'candidate_profile' THEN 0 ELSE 1 END,
          u.last_active DESC
        LIMIT ?
    """, (limit,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def record_dc_outreach(
    user_id: str,
    username: str,
    display_name: str,
    server_name: str,
    intent_tags: str,
    message_1: str,
    status: str,
    mode: str = "dry_run",
    dm_channel_id: Optional[str] = None,
    error_message: Optional[str] = None
):
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO discord_outreach (
            user_id, username, display_name, server_name, intent_tags,
            dm_channel_id, step, message_1, mode, status, error_message, sent_at
        ) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            status = excluded.status,
            mode = excluded.mode,
            dm_channel_id = COALESCE(excluded.dm_channel_id, discord_outreach.dm_channel_id),
            message_1 = excluded.message_1,
            error_message = excluded.error_message,
            sent_at = excluded.sent_at
    """, (
        str(user_id), username or "", display_name or "", server_name or "",
        intent_tags or "", dm_channel_id, message_1, mode, status, error_message, now
    ))
    conn.commit()
    conn.close()


def update_dc_outreach_step2(user_id: str, message_2: str, status: str = "sent_step2"):
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        UPDATE discord_outreach
        SET step = 2, message_2 = ?, status = ?, replied_at = ?
        WHERE user_id = ?
    """, (message_2, status, now, str(user_id)))
    conn.commit()
    conn.close()


def get_dc_awaiting_reply_users(limit: int = 20) -> List[Dict[str, Any]]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT * FROM discord_outreach
        WHERE step = 1 AND status = 'sent_step1' AND mode = 'live' AND dm_channel_id IS NOT NULL
        ORDER BY id DESC
        LIMIT ?
    """, (limit,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_dc_outreach_count_today() -> int:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    conn = get_connection()
    cur = conn.cursor()
    cnt = cur.execute("""
        SELECT COUNT(*) FROM discord_outreach
        WHERE mode = 'live' AND status IN ('sent_step1', 'replied', 'sent_step2')
          AND sent_at >= ?
    """, (f"{today} 00:00:00",)).fetchone()[0]
    conn.close()
    return cnt or 0


def get_recent_dc_outreach(limit: int = 50) -> List[Dict[str, Any]]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM discord_outreach ORDER BY id DESC LIMIT ?", (limit,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_dc_outreach_stats() -> Dict[str, int]:
    conn = get_connection()
    cur = conn.cursor()
    s1 = cur.execute("SELECT COUNT(*) FROM discord_outreach WHERE status = 'sent_step1' AND mode = 'live'").fetchone()[0]
    s2 = cur.execute("SELECT COUNT(*) FROM discord_outreach WHERE status = 'sent_step2' AND mode = 'live'").fetchone()[0]
    dry = cur.execute("SELECT COUNT(*) FROM discord_outreach WHERE mode = 'dry_run'").fetchone()[0]
    conn.close()
    return {
        "sent_today": get_dc_outreach_count_today(),
        "total_step1_live": s1 or 0,
        "total_step2_live": s2 or 0,
        "total_dry_runs": dry or 0,
    }


# Initialize tables upon module load
init_db()

