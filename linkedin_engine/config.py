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


class LinkedInConfig(BaseModel):
    # LinkedIn Authentication
    linkedin_email: Optional[str] = Field(default_factory=lambda: os.getenv("LINKEDIN_EMAIL", ""))
    linkedin_password: Optional[str] = Field(default_factory=lambda: os.getenv("LINKEDIN_PASSWORD", ""))

    # Positive Keywords: Target Job Seekers, Software Engineers, Career Switchers, Interview Prep
    target_keywords_raw: str = Field(
        default_factory=lambda: os.getenv(
            "LINKEDIN_TARGET_KEYWORDS",
            "interview preparation, coding interview, system design interview, leetcode, technical interview, behavioral interview, job search tech, software engineer hiring, tech interview tips, mock interview, resume review, career switch tech, tech recruiter, job offer negotiation, star method interview"
        )
    )

    # Negative Keywords: Spam + Strict Layoff & Grief Sensitivity Shield
    negative_keywords_raw: str = Field(
        default_factory=lambda: os.getenv(
            "LINKEDIN_NEGATIVE_KEYWORDS",
            "giveaway, airdrop, dm me, whatsapp, crypto, forex, earn $500, sugar daddy, onlyfans, telegram, "
            "layoff, laid off, firing, fired, severance, rip, passed away, condolences, funeral, cancer, illness, grief, grieving, rest in peace, tragic, death"
        )
    )

    # Brand & Product Identity: Copilot (MyInterview Copilot)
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

    # Ultra-Safe Commenting Limits (Strict LinkedIn Compliance)
    daily_comment_limit: int = Field(
        default_factory=lambda: int(os.getenv("LINKEDIN_DAILY_COMMENT_LIMIT", "8"))  # Conservative 8/day cap
    )
    min_delay_seconds: int = Field(
        default_factory=lambda: int(os.getenv("LINKEDIN_MIN_DELAY_SECONDS", "360"))  # 6 mins safe pacing
    )
    max_delay_seconds: int = Field(
        default_factory=lambda: int(os.getenv("LINKEDIN_MAX_DELAY_SECONDS", "720"))  # 12 mins safe pacing
    )

    # Session Batching (1-2 comments per work burst followed by 45-min rest)
    session_comments_limit: int = Field(
        default_factory=lambda: int(os.getenv("LINKEDIN_SESSION_COMMENTS_LIMIT", "2"))
    )
    session_cooldown_seconds: int = Field(
        default_factory=lambda: int(os.getenv("LINKEDIN_SESSION_COOLDOWN_SECONDS", "2700"))  # 45 mins
    )

    # Reading Dwell Emulation (35s - 65s before commenting)
    min_read_dwell_seconds: int = Field(
        default_factory=lambda: int(os.getenv("LINKEDIN_MIN_DWELL_SECONDS", "35"))
    )
    max_read_dwell_seconds: int = Field(
        default_factory=lambda: int(os.getenv("LINKEDIN_MAX_DWELL_SECONDS", "65"))
    )

    # Author Cooldown: Never comment on the same creator within 7 days
    author_cooldown_days: int = Field(
        default_factory=lambda: int(os.getenv("LINKEDIN_AUTHOR_COOLDOWN_DAYS", "7"))
    )

    # 24H Strict Working-Hours Schedule (Active ~08:30 - 12:30 and 14:00 - 20:00 local time)
    rest_schedule_enabled: bool = Field(
        default_factory=lambda: os.getenv("REST_SCHEDULE_ENABLED", "true").lower() in ("true", "1", "yes")
    )
    rest_blocks_raw: str = Field(
        default_factory=lambda: os.getenv(
            "LINKEDIN_REST_BLOCKS",
            "12:30-14:00,23:00-03:00"
        )
    )

    # Operating Mode: "outreach" (Direct DM & connection pipeline) | "comments" | "hybrid"
    engine_mode: str = Field(
        default_factory=lambda: os.getenv("LINKEDIN_ENGINE_MODE", "outreach")
    )

    # Connection Note toggle: disabled for free/general accounts when monthly note quota is expired
    include_note: bool = Field(
        default_factory=lambda: os.getenv("LINKEDIN_INCLUDE_NOTE", "false").lower() in ("true", "1", "yes")
    )

    # Ultra-Safe Outreach Limits (Strict Anti-Ban Guardrails for Tier-2 Profiles)
    daily_connect_limit: int = Field(
        default_factory=lambda: int(os.getenv("LINKEDIN_DAILY_CONNECT_LIMIT", "8"))  # Safe 8/day cap (~40-50/week)
    )
    daily_dm_limit: int = Field(
        default_factory=lambda: int(os.getenv("LINKEDIN_DAILY_DM_LIMIT", "12"))      # Safe 12/day cap for 1st-degree
    )
    daily_total_action_limit: int = Field(
        default_factory=lambda: int(os.getenv("LINKEDIN_DAILY_TOTAL_ACTION_LIMIT", "20"))
    )
    outreach_min_delay_seconds: int = Field(
        default_factory=lambda: int(os.getenv("LINKEDIN_OUTREACH_MIN_DELAY", "360"))  # 6 mins human pacing
    )
    outreach_max_delay_seconds: int = Field(
        default_factory=lambda: int(os.getenv("LINKEDIN_OUTREACH_MAX_DELAY", "600"))  # 10 mins human pacing
    )
    outreach_dwell_min_seconds: int = Field(
        default_factory=lambda: int(os.getenv("LINKEDIN_OUTREACH_DWELL_MIN", "25"))
    )
    outreach_dwell_max_seconds: int = Field(
        default_factory=lambda: int(os.getenv("LINKEDIN_OUTREACH_DWELL_MAX", "50"))
    )

    # Lead Harvesting Controls: Set False to disable all external scraping / X-Ray dorking
    auto_harvest: bool = Field(
        default_factory=lambda: os.getenv("LINKEDIN_AUTO_HARVEST", "false").lower() in ("true", "1", "yes")
    )

    # Candidate Targeting for Zero-Risk Out-of-Band Discovery (Google X-Ray Dorking)
    target_roles_raw: str = Field(
        default_factory=lambda: os.getenv(
            "LINKEDIN_TARGET_ROLES",
            "Software Engineer, Full Stack Developer, Backend Developer, Frontend Developer, SDE, AI Engineer, Machine Learning Engineer, Data Engineer, Python Developer, Java Developer, DevOps Engineer, Cloud Engineer, Site Reliability Engineer, SRE, React Developer, Node.js Developer, Golang Developer, Android Developer, iOS Developer, Mobile App Developer, Flutter Developer, QA Automation Engineer, SDET, Cybersecurity Engineer, Solutions Architect, Data Scientist, Tech Lead, Engineering Manager, Product Manager, Scrum Master, UI/UX Designer, C++ Developer, Embedded Software Engineer, Rust Developer, Salesforce Developer, Systems Engineer"
        )
    )
    target_locations_raw: str = Field(
        default_factory=lambda: os.getenv(
            "LINKEDIN_TARGET_LOCATIONS",
            "India, Bangalore, Bengaluru, Hyderabad, Pune, Delhi NCR, Gurugram, Gurgaon, Noida, Chennai, Mumbai, Ahmedabad, Kolkata, Kochi, Jaipur, Chandigarh, Remote, United States, Canada, United Kingdom, Germany, Singapore, Australia, UAE"
        )
    )
    target_signals_raw: str = Field(
        default_factory=lambda: os.getenv(
            "LINKEDIN_TARGET_SIGNALS",
            "open to work, looking for opportunities, seeking opportunities, actively looking for opportunities, open for opportunities, actively seeking opportunities, looking for new opportunities"
        )
    )

    # Safety, Warm-Up & Circuit Breaker
    warmup_mode: bool = Field(
        default_factory=lambda: os.getenv("LINKEDIN_WARMUP_MODE", "true").lower() in ("true", "1", "yes")
    )
    circuit_breaker_enabled: bool = Field(
        default_factory=lambda: os.getenv("LINKEDIN_CIRCUIT_BREAKER", "true").lower() in ("true", "1", "yes")
    )

    # Headless is strictly disabled by default for LinkedIn to pass WebGL/canvas bot checks
    headless: bool = Field(
        default_factory=lambda: os.getenv("LINKEDIN_HEADLESS", "false").lower() in ("true", "1", "yes")
    )

    # Dry-Run defaults to true for LinkedIn safety! Can be set to false in .env once verified
    dry_run: bool = Field(
        default_factory=lambda: os.getenv("LINKEDIN_DRY_RUN", "true").lower() in ("true", "1", "yes")
    )
    auto_start: bool = Field(
        default_factory=lambda: os.getenv("LINKEDIN_AUTO_START", "false").lower() in ("true", "1", "yes")
    )

    # Browser Storage Directory
    browser_data_dir: str = Field(
        default_factory=lambda: os.getenv(
            "LINKEDIN_BROWSER_DATA_DIR",
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "browser_data")
        )
    )

    # Optional Search Providers: Bright Data (5,000/mo), ScraperAPI (5,000 free), Serper.dev, SearchApi.io
    brightdata_api_key: Optional[str] = Field(
        default_factory=lambda: os.getenv("BRIGHTDATA_API_KEY", "")
    )
    brightdata_zone: Optional[str] = Field(
        default_factory=lambda: os.getenv("BRIGHTDATA_ZONE", "serp_api1")
    )
    scraperapi_key: Optional[str] = Field(
        default_factory=lambda: os.getenv("SCRAPERAPI_KEY", "")
    )
    searchapi_key: Optional[str] = Field(
        default_factory=lambda: os.getenv("SEARCHAPI_KEY", "")
    )
    serper_api_key: Optional[str] = Field(
        default_factory=lambda: os.getenv("SERPER_API_KEY", "")
    )
    harvester_interval_seconds: int = Field(
        default_factory=lambda: int(os.getenv("LINKEDIN_HARVESTER_INTERVAL", "15"))
    )
    harvester_batch_size: int = Field(
        default_factory=lambda: int(os.getenv("LINKEDIN_HARVESTER_BATCH_SIZE", "50"))
    )
    harvester_target_cap: int = Field(
        default_factory=lambda: int(os.getenv("LINKEDIN_HARVESTER_TARGET_CAP", "10000"))
    )
    gemini_api_key: Optional[str] = Field(
        default_factory=lambda: os.getenv("GEMINI_API_KEY", "")
    )
    openai_api_key: Optional[str] = Field(
        default_factory=lambda: os.getenv("OPENAI_API_KEY", "")
    )

    @property
    def target_keywords(self) -> List[str]:
        return [k.strip() for k in self.target_keywords_raw.split(",") if k.strip()]

    @property
    def target_roles(self) -> List[str]:
        return [r.strip() for r in self.target_roles_raw.split(",") if r.strip()]

    @property
    def target_locations(self) -> List[str]:
        return [loc.strip() for loc in self.target_locations_raw.split(",") if loc.strip()]

    @property
    def target_signals(self) -> List[str]:
        return [s.strip() for s in self.target_signals_raw.split(",") if s.strip()]

    @property
    def negative_keywords(self) -> List[str]:
        return [k.strip().lower() for k in self.negative_keywords_raw.split(",") if k.strip()]

    @property
    def rest_blocks(self) -> List[str]:
        return [b.strip() for b in self.rest_blocks_raw.split(",") if b.strip()]


config = LinkedInConfig()

