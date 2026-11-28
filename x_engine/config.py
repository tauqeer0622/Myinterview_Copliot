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


class XConfig(BaseModel):
    # Authentication & User Account
    x_username: Optional[str] = Field(default_factory=lambda: os.getenv("X_USERNAME", ""))
    x_password: Optional[str] = Field(default_factory=lambda: os.getenv("X_PASSWORD", ""))

    # Target Keywords: Job Search, Technical & Behavioral Interview Prep
    # Uses exact X search operators (lang:en -filter:links) to target real human candidates and avoid bot threads
    target_keywords_raw: str = Field(
        default_factory=lambda: os.getenv(
            "X_TARGET_KEYWORDS",
            "coding interview lang:en -filter:links, leetcode lang:en -filter:links, system design interview lang:en -filter:links, technical interview lang:en -filter:links, sde interview lang:en -filter:links, mock interview coding lang:en -filter:links, tech job search lang:en -filter:links, software engineer interview lang:en -filter:links"
        )
    )

    # Negative Keywords: Spam, crypto, financial scams, medical, non-tech
    negative_keywords_raw: str = Field(
        default_factory=lambda: os.getenv(
            "X_NEGATIVE_KEYWORDS",
            "giveaway, airdrop, dm me, whatsapp, crypto, forex, btc, eth, earn $500, sugar daddy, assignment help, essay writer, homework help, usmle, medical, nursing, onlyfans, adult, nsfw, pump, signals, follow back, rt for, "
            "layoff, laid off, firing, fired, severance, rip, passed away, condolences, funeral, cancer, illness, grief, grieving, rest in peace, tragic, death"
        )
    )

    # Algorithm Visibility & Thread Density Controls
    filter_out_replies: bool = Field(
        default_factory=lambda: os.getenv("X_FILTER_OUT_REPLIES", "true").lower() in ("true", "1", "yes")
    )
    search_tab: str = Field(
        default_factory=lambda: os.getenv("X_SEARCH_TAB", "live")  # 'live' (Latest) prevents replies from falling into Probable Spam
    )
    max_thread_replies: int = Field(
        default_factory=lambda: int(os.getenv("X_MAX_THREAD_REPLIES", "12"))  # Target low-competition threads (<12 replies) for top visibility
    )
    min_thread_likes: int = Field(
        default_factory=lambda: int(os.getenv("X_MIN_THREAD_LIKES", "0"))  # Accept fresh candidate posts
    )
    max_thread_likes: int = Field(
        default_factory=lambda: int(os.getenv("X_MAX_THREAD_LIKES", "300"))  # Skip viral mega-tweets where non-verified replies get hidden
    )
    skip_verified_orgs: bool = Field(
        default_factory=lambda: os.getenv("X_SKIP_VERIFIED_ORGS", "true").lower() in ("true", "1", "yes")
    )

    # Brand & Product Identity: Copilot (MyInterview Copilot)
    company_name: str = Field(default_factory=lambda: os.getenv("COMPANY_NAME", "Copilot"))
    company_url: str = Field(
        default_factory=lambda: os.getenv("COMPANY_URL", "https://myinterviewcopilot.com")
    )
    company_one_liner: str = Field(
        default_factory=lambda: os.getenv(
            "COMPANY_ONE_LINER",
            "Real-time AI interview copilot, live coding/system design/behavioral prep, and mock interview coaching."
        )
    )

    # Autonomous Reply Limits & Pacing
    daily_comment_limit: int = Field(
        default_factory=lambda: int(os.getenv("X_DAILY_COMMENT_LIMIT", "15"))
    )
    min_delay_seconds: int = Field(
        default_factory=lambda: int(os.getenv("X_MIN_DELAY_SECONDS", "180"))  # 3 mins
    )
    max_delay_seconds: int = Field(
        default_factory=lambda: int(os.getenv("X_MAX_DELAY_SECONDS", "420"))  # 7 mins
    )

    # Session Batching (Mimics natural human work bursts and rest intervals)
    session_comments_limit: int = Field(
        default_factory=lambda: int(os.getenv("X_SESSION_COMMENTS_LIMIT", "4"))
    )
    session_cooldown_seconds: int = Field(
        default_factory=lambda: int(os.getenv("X_SESSION_COOLDOWN_SECONDS", "2100"))  # 35 mins
    )
    rest_schedule_enabled: bool = Field(
        default_factory=lambda: os.getenv("REST_SCHEDULE_ENABLED", "true").lower() in ("true", "1", "yes")
    )
    rest_blocks_raw: str = Field(
        default_factory=lambda: os.getenv("REST_BLOCKS", "01:00-05:00,08:00-12:00")
    )

    # Cadence Controls
    attach_image: bool = Field(
        default_factory=lambda: os.getenv("X_ATTACH_IMAGE", "false").lower() in ("true", "1", "yes")
    )
    image_ratio_cadence: int = Field(
        default_factory=lambda: int(os.getenv("X_IMAGE_RATIO_CADENCE", "5"))
    )

    # Operational Flags
    dry_run: bool = Field(
        default_factory=lambda: os.getenv("X_DRY_RUN", "false").lower() in ("true", "1", "yes")
    )
    require_approval: bool = Field(
        default_factory=lambda: os.getenv("X_REQUIRE_APPROVAL", "true").lower() in ("true", "1", "yes")
    )
    draft_expiry_hours: int = Field(
        default_factory=lambda: int(os.getenv("DRAFT_EXPIRY_HOURS", "8"))
    )
    draft_queue_limit: int = Field(
        default_factory=lambda: int(os.getenv("DRAFT_QUEUE_LIMIT", "10"))
    )
    auto_start: bool = Field(
        default_factory=lambda: os.getenv("X_AUTO_START", "false").lower() in ("true", "1", "yes")
    )
    headless: bool = Field(
        default_factory=lambda: os.getenv("X_HEADLESS", "false").lower() in ("true", "1", "yes")
    )

    # Browser Storage Directory
    browser_data_dir: str = Field(
        default_factory=lambda: os.getenv(
            "X_BROWSER_DATA_DIR",
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "browser_data")
        )
    )

    # Media Source Directory
    media_image_path: str = Field(
        default_factory=lambda: os.getenv(
            "X_MEDIA_PATH",
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "media")
        )
    )

    # Optional OpenAI Key for dynamic LLM comments
    openai_api_key: Optional[str] = Field(
        default_factory=lambda: os.getenv("OPENAI_API_KEY", "")
    )

    @property
    def target_keywords(self) -> List[str]:
        return [k.strip() for k in self.target_keywords_raw.split(",") if k.strip()]

    @property
    def negative_keywords(self) -> List[str]:
        return [k.strip().lower() for k in self.negative_keywords_raw.split(",") if k.strip()]

    @property
    def rest_blocks(self) -> List[str]:
        return [b.strip() for b in self.rest_blocks_raw.split(",") if b.strip()]


config = XConfig()

