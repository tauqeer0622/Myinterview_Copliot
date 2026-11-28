import os
from typing import List, Optional
from pydantic import BaseModel, Field
from dotenv import load_dotenv

load_dotenv()
_local_env = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
if os.path.exists(_local_env):
    load_dotenv(_local_env)
_parent_env = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
if os.path.exists(_parent_env):
    load_dotenv(_parent_env)


class InstagramConfig(BaseModel):
    # Instagram Credentials (Optional - session cookies preserved in browser_data)
    instagram_username: Optional[str] = Field(default_factory=lambda: os.getenv("INSTAGRAM_USERNAME", ""))
    instagram_password: Optional[str] = Field(default_factory=lambda: os.getenv("INSTAGRAM_PASSWORD", ""))

    # Target Hashtags & Tech Interview Niches
    target_hashtags_raw: str = Field(
        default_factory=lambda: os.getenv(
            "INSTAGRAM_TARGET_HASHTAGS",
            "codinginterview, leetcode, systemdesign, softwareengineer, techinterview, faangprep, webdevelopment, pythondeveloper, techjobs, 100daysofcode"
        )
    )

    # Curated Seed Tech Creators / Pages
    target_creators_raw: str = Field(
        default_factory=lambda: os.getenv(
            "INSTAGRAM_TARGET_CREATORS",
            "neetcode, piratedcode, codingwithmitch, codewithharry, lovebabbar, techwithtim, engineeringwithshashank"
        )
    )

    # Target Keywords for Discovering High-Intent Tech Discussions
    target_keywords_raw: str = Field(
        default_factory=lambda: os.getenv(
            "INSTAGRAM_TARGET_KEYWORDS",
            "interview prep, coding interview, system design, leetcode, technical interview, behavioral interview, mock interview, resume review, career switch tech, tech recruiter, job offer negotiation, star method"
        )
    )

    # Negative Keywords: Spam, giveaways, plus Strict Layoff & Grief Sensitivity Shield
    negative_keywords_raw: str = Field(
        default_factory=lambda: os.getenv(
            "INSTAGRAM_NEGATIVE_KEYWORDS",
            "giveaway, airdrop, dm me, whatsapp, crypto, forex, earn $500, sugar daddy, onlyfans, telegram, "
            "layoff, laid off, firing, fired, severance, rip, passed away, condolences, funeral, cancer, illness, grief, grieving, rest in peace, tragic, death"
        )
    )

    # Brand Identity: Copilot (MyInterview Copilot)
    company_name: str = Field(default_factory=lambda: os.getenv("COMPANY_NAME", "Copilot"))
    company_one_liner: str = Field(
        default_factory=lambda: os.getenv(
            "COMPANY_ONE_LINER",
            "Real-time AI interview copilot, live coding/system design/behavioral prep, and mock interview coaching."
        )
    )
    company_url: str = Field(
        default_factory=lambda: os.getenv("COMPANY_URL", "https://myinterviewcopilot.com")
    )

    # Ultra-Safe Pacing Limits for Instagram
    daily_comment_limit: int = Field(
        default_factory=lambda: int(os.getenv("INSTAGRAM_DAILY_COMMENT_LIMIT", "12"))
    )
    min_delay_seconds: int = Field(
        default_factory=lambda: int(os.getenv("INSTAGRAM_MIN_DELAY_SECONDS", "300"))  # 5 mins safe spacing
    )
    max_delay_seconds: int = Field(
        default_factory=lambda: int(os.getenv("INSTAGRAM_MAX_DELAY_SECONDS", "600"))  # 10 mins safe spacing
    )

    # Session Batching (2-3 comments per burst followed by 45-min cooldown)
    session_comments_limit: int = Field(
        default_factory=lambda: int(os.getenv("INSTAGRAM_SESSION_COMMENTS_LIMIT", "3"))
    )
    session_cooldown_seconds: int = Field(
        default_factory=lambda: int(os.getenv("INSTAGRAM_SESSION_COOLDOWN_SECONDS", "2700"))  # 45 mins
    )

    # Reading Dwell Emulation (20s - 45s before commenting)
    min_read_dwell_seconds: int = Field(
        default_factory=lambda: int(os.getenv("INSTAGRAM_MIN_DWELL_SECONDS", "20"))
    )
    max_read_dwell_seconds: int = Field(
        default_factory=lambda: int(os.getenv("INSTAGRAM_MAX_DWELL_SECONDS", "45"))
    )

    # Author Cooldown: Never comment on the same creator within 7 days
    author_cooldown_days: int = Field(
        default_factory=lambda: int(os.getenv("INSTAGRAM_AUTHOR_COOLDOWN_DAYS", "7"))
    )

    # 24H Strict Working-Hours Schedule
    rest_schedule_enabled: bool = Field(
        default_factory=lambda: os.getenv("REST_SCHEDULE_ENABLED", "true").lower() in ("true", "1", "yes")
    )
    rest_blocks_raw: str = Field(
        default_factory=lambda: os.getenv("INSTAGRAM_REST_BLOCKS", "01:00-05:00,08:00-12:00")
    )

    # Operating Mode: "comments"
    engine_mode: str = Field(
        default_factory=lambda: os.getenv("INSTAGRAM_ENGINE_MODE", "comments")
    )

    # Safety & Warm-Up Phase
    warmup_mode: bool = Field(
        default_factory=lambda: os.getenv("INSTAGRAM_WARMUP_MODE", "true").lower() in ("true", "1", "yes")
    )
    circuit_breaker_enabled: bool = Field(
        default_factory=lambda: os.getenv("INSTAGRAM_CIRCUIT_BREAKER", "true").lower() in ("true", "1", "yes")
    )

    # Operational Flags (Dry Run defaults to true for safety)
    dry_run: bool = Field(
        default_factory=lambda: os.getenv("INSTAGRAM_DRY_RUN", "true").lower() in ("true", "1", "yes")
    )
    auto_start: bool = Field(
        default_factory=lambda: os.getenv("INSTAGRAM_AUTO_START", "false").lower() in ("true", "1", "yes")
    )

    # Browser Execution & Storage
    headless: bool = Field(
        default_factory=lambda: os.getenv("INSTAGRAM_HEADLESS", "false").lower() in ("true", "1", "yes")
    )
    browser_data_dir: str = Field(
        default_factory=lambda: os.getenv(
            "INSTAGRAM_BROWSER_DATA_DIR",
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "browser_data")
        )
    )

    # ── Official Meta Messenger API Webhook & 1-Fixed-Keyword Auto-DM ────────
    webhook_enabled: bool = Field(
        default_factory=lambda: os.getenv("INSTAGRAM_WEBHOOK_ENABLED", "true").lower() in ("true", "1", "yes")
    )
    webhook_verify_token: str = Field(
        default_factory=lambda: os.getenv("INSTAGRAM_WEBHOOK_VERIFY_TOKEN", "copilot_verify_token_2026")
    )
    page_access_token: str = Field(
        default_factory=lambda: os.getenv("INSTAGRAM_PAGE_ACCESS_TOKEN", "")
    )
    # The 1 Single Fixed Keyword across all posts and reels
    fixed_keyword: str = Field(
        default_factory=lambda: os.getenv("INSTAGRAM_FIXED_KEYWORD", "COPILOT").strip().upper()
    )
    # The Universal DM dispatched to every user who comments the keyword
    auto_dm_text: str = Field(
        default_factory=lambda: os.getenv(
            "INSTAGRAM_AUTO_DM_TEXT",
            "Hey! 🚀 Thanks for commenting on our Reel.\n\n"
            "Here is your official access link to MyInterview Copilot to practice AI mock interviews, live coding, and tech prep:\n"
            "👉 https://myinterviewcopilot.com\n\n"
            "Best of luck with your prep! Let us know if you need anything."
        )
    )
    public_reply_enabled: bool = Field(
        default_factory=lambda: os.getenv("INSTAGRAM_PUBLIC_REPLY_ENABLED", "true").lower() in ("true", "1", "yes")
    )
    public_replies_raw: str = Field(
        default_factory=lambda: os.getenv(
            "INSTAGRAM_PUBLIC_REPLIES",
            "Sent to your DM! Check your inbox 🚀,Just sent you the access link in DMs! 📩,Link sent to your direct messages! Let's crush that interview 💼,Check your DM! All the details are inside 📬"
        )
    )


    @property
    def target_hashtags(self) -> List[str]:
        return [h.strip().replace("#", "") for h in self.target_hashtags_raw.split(",") if h.strip()]

    @property
    def target_creators(self) -> List[str]:
        return [c.strip().replace("@", "") for c in self.target_creators_raw.split(",") if c.strip()]

    @property
    def target_keywords(self) -> List[str]:
        return [k.strip() for k in self.target_keywords_raw.split(",") if k.strip()]

    @property
    def negative_keywords(self) -> List[str]:
        return [k.strip().lower() for k in self.negative_keywords_raw.split(",") if k.strip()]

    @property
    def rest_blocks(self) -> List[str]:
        return [b.strip() for b in self.rest_blocks_raw.split(",") if b.strip()]

    @property
    def public_replies(self) -> List[str]:
        return [r.strip() for r in self.public_replies_raw.split(",") if r.strip()]


config = InstagramConfig()

