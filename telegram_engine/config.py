import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# Telegram MTProto API Credentials
TELEGRAM_API_ID = os.getenv("TELEGRAM_API_ID", "").strip()
TELEGRAM_API_HASH = os.getenv("TELEGRAM_API_HASH", "").strip()
TELEGRAM_PHONE = os.getenv("TELEGRAM_PHONE", "").strip()

# Session path (stores SQLite auth keys locally in telegram_engine)
_session_base = Path(__file__).resolve().parent
if (_session_base / "telegram_session.session").exists() and not (_session_base / "tg_session.session").exists():
    SESSION_FILE = str(_session_base / "telegram_session")
else:
    SESSION_FILE = str(_session_base / "tg_session")

# Dedicated outreach session file (isolates DM outreach from scraper SQLite lock & allows secondary account)
OUTREACH_SESSION_FILE = str(_session_base / "tg_outreach_session")

# Database path
DB_PATH = str(Path(__file__).resolve().parent / "telegram_data.db")

# CSV export path
CSV_PATH = str(Path(__file__).resolve().parent / "scraped_telegram_users.csv")

# Targets file
TARGETS_FILE = str(Path(__file__).resolve().parent / "targets.txt")

# Scraping settings (0 = UNLIMITED: scrape every single available member)
MAX_MEMBERS_PER_CHANNEL = int(os.getenv("TELEGRAM_MAX_MEMBERS", "0"))
MAX_POSTS_TO_SCAN = int(os.getenv("TELEGRAM_MAX_POSTS", "5000"))
DELAY_BETWEEN_TARGETS = float(os.getenv("TELEGRAM_DELAY_BETWEEN_TARGETS", "2.5"))
PACING_SLEEP = 0.35  # Pause every 250 users to prevent FloodWait

# Safeguarded 2-Step DM Outreach Settings
TELEGRAM_DAILY_DM_LIMIT = int(os.getenv("TELEGRAM_DAILY_DM_LIMIT", "15"))
TELEGRAM_DM_MIN_DELAY = int(os.getenv("TELEGRAM_DM_MIN_DELAY", "240"))  # 4 mins
TELEGRAM_DM_MAX_DELAY = int(os.getenv("TELEGRAM_DM_MAX_DELAY", "480"))  # 8 mins
TELEGRAM_OUTREACH_DRY_RUN = os.getenv("TELEGRAM_OUTREACH_DRY_RUN", "true").lower() in ("true", "1", "yes")
TELEGRAM_INVITE_LINK = os.getenv("TELEGRAM_INVITE_LINK", os.getenv("COMPANY_URL", "https://myinterviewcopilot.com")).strip()
TELEGRAM_AUTO_SEND_STEP2 = os.getenv("TELEGRAM_AUTO_SEND_STEP2", "true").lower() in ("true", "1", "yes")

# Intent keywords for message tagging
INTENT_KEYWORDS = {
    "mock_interview": ["mock", "interview", "mock interview", "pramp", "prep", "faang prep", "system design"],
    "resume_review": ["resume", "cv", "review my resume", "critique", "ats", "portfolio"],
    "oa_help": ["oa", "online assessment", "hackerrank", "codesignal", "karat", "oa help"],
    "job_hunting": ["hiring", "referral", "job", "internship", "opening", "fresher", "off-campus", "remote job"],
    "leetcode": ["leetcode", "dsa", "neetcode", "blind75", "striver", "algorithm", "problem"],
}

