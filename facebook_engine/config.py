import os
from typing import List, Optional
from pydantic import BaseModel, Field
from dotenv import load_dotenv

# Load environment variables across facebook_engine and repository root
load_dotenv()
_local_env = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
if os.path.exists(_local_env):
    load_dotenv(_local_env)
_parent_env = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
if os.path.exists(_parent_env):
    load_dotenv(_parent_env)


class FacebookConfig(BaseModel):
    # Authentication
    fb_email: Optional[str] = Field(default_factory=lambda: os.getenv("FB_EMAIL", ""))
    fb_password: Optional[str] = Field(default_factory=lambda: os.getenv("FB_PASSWORD", ""))

    # Target Groups, Pages, or Feeds (Comma-separated URLs, IDs, or 'feed')
    target_groups_raw: str = Field(
        default_factory=lambda: os.getenv("FB_TARGET_GROUPS", "feed")
    )

    # Positive Keywords: Target Job Seekers, Career Switchers, Interview Prep, Tech Hiring
    target_keywords_raw: str = Field(
        default_factory=lambda: os.getenv(
            "FB_TARGET_KEYWORDS",
            "interview preparation, coding interview, leetcode, system design interview, behavioral interview, job search tech, software engineer hiring, tech interview tips, mock interview, resume review, career switch tech, tech recruiter, job offer negotiation, FAANG interview, data structures and algorithms, frontend interview, backend interview, job interview questions, star method interview, technical interview"
        )
    )

    # Negative Keywords: Spam, crypto, financial scams, academic dishonesty, WhatsApp/proxy services
    negative_keywords_raw: str = Field(
        default_factory=lambda: os.getenv(
            "FB_NEGATIVE_KEYWORDS",
            "giveaway, airdrop, dm me, whatsapp, wa.me, +91, +1, crypto, forex, earn $500, sugar daddy, assignment help, essay writer, homework help, onlyfans, telegram, bgvsupport, proxy, proxy interview, call /, click to chat, adult, casino, bet, pump, signals, "
            "layoff, laid off, firing, fired, severance, rip, passed away, condolences, funeral, cancer, illness, grief, grieving, rest in peace, tragic, death"
        )
    )

    # Account & Engagement Filtering (Target medium active discussions, avoiding spam traps)
    skip_verified_accounts: bool = Field(
        default_factory=lambda: os.getenv("FB_SKIP_VERIFIED", "true").lower() in ("true", "1", "yes")
    )
    max_post_likes: int = Field(
        default_factory=lambda: int(os.getenv("FB_MAX_POST_LIKES", "500"))
    )
    max_post_comments: int = Field(
        default_factory=lambda: int(os.getenv("FB_MAX_POST_COMMENTS", "80"))
    )
    min_post_likes: int = Field(
        default_factory=lambda: int(os.getenv("FB_MIN_POST_LIKES", "1"))
    )
    mega_accounts_blacklist_raw: str = Field(
        default_factory=lambda: os.getenv(
            "FB_MEGA_BLACKLIST",
            "cnn, bbc, bloomberg, forbes, reuters, meta, google, microsoft, amazon, apple"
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
    company_cta: str = Field(
        default_factory=lambda: os.getenv("FB_CTA_TEXT", "")
    )
    company_url: str = Field(
        default_factory=lambda: os.getenv("COMPANY_URL", "https://myinterviewcopilot.com")
    )

    # Autonomous Commenting Limits & Human Cadence Pacing
    daily_comment_limit: int = Field(
        default_factory=lambda: int(os.getenv("FB_DAILY_COMMENT_LIMIT", "20"))
    )
    min_delay_seconds: int = Field(
        default_factory=lambda: int(os.getenv("FB_MIN_DELAY_SECONDS", "200"))  # ~3.3 mins safe pacing
    )
    max_delay_seconds: int = Field(
        default_factory=lambda: int(os.getenv("FB_MAX_DELAY_SECONDS", "420"))  # 7 mins safe pacing
    )
    session_comments_limit: int = Field(
        default_factory=lambda: int(os.getenv("FB_SESSION_COMMENTS_LIMIT", "4"))
    )
    session_cooldown_seconds: int = Field(
        default_factory=lambda: int(os.getenv("FB_SESSION_COOLDOWN_SECONDS", "2400"))  # 40 mins
    )
    rest_schedule_enabled: bool = Field(
        default_factory=lambda: os.getenv("REST_SCHEDULE_ENABLED", "true").lower() in ("true", "1", "yes")
    )
    rest_blocks_raw: str = Field(
        default_factory=lambda: os.getenv("REST_BLOCKS", "01:00-05:00,08:00-12:00")
    )
    attach_image: bool = Field(
        default_factory=lambda: os.getenv("FB_ATTACH_IMAGE", "false").lower() in ("true", "1", "yes")
    )

    # Standalone Daily Post Scheduling (Disabled by default: Comments-first strategy)
    daily_post_limit: int = Field(
        default_factory=lambda: int(os.getenv("FB_DAILY_POST_LIMIT", "0"))
    )
    post_delay_min: int = Field(default_factory=lambda: int(os.getenv("FB_DELAY_MIN", "1800")))
    post_delay_max: int = Field(default_factory=lambda: int(os.getenv("FB_DELAY_MAX", "3600")))

    # Operating Mode: "comments"
    engine_mode: str = Field(
        default_factory=lambda: os.getenv("FB_ENGINE_MODE", "comments")
    )

    # Safety & Warm-Up Mode
    warmup_mode: bool = Field(
        default_factory=lambda: os.getenv("FB_WARMUP_MODE", "true").lower() in ("true", "1", "yes")
    )
    circuit_breaker_enabled: bool = Field(
        default_factory=lambda: os.getenv("FB_CIRCUIT_BREAKER", "true").lower() in ("true", "1", "yes")
    )
    headless: bool = Field(
        default_factory=lambda: os.getenv("FB_HEADLESS", "false").lower() in ("true", "1", "yes")
    )

    # Caption Templates (For standalone interview cheat sheets if enabled)
    caption_prefix: str = Field(
        default_factory=lambda: os.getenv("FB_CAPTION_PREFIX", "🎯 MyInterview Copilot Daily Prep")
    )
    caption_templates: List[str] = Field(
        default_factory=lambda: [
            "{prefix} — Essential Interview Takeaways & Coding Patterns • {date}\n\n"
            "Here is today's technical breakdown of key problem-solving patterns and behavioral frameworks.\n\n"
            "Key Focus Areas:\n"
            "• Clarifying constraints & edge cases out loud before implementation.\n"
            "• Structuring behavioral responses with STAR methodology (Situation, Task, Action, Result).\n\n"
            "#TechInterviews #SoftwareEngineering #InterviewPrep #Copilot #JobSearch",

            "Daily Career & Interview Strategy Brief — {date}\n\n"
            "Preparation frameworks, system design trade-offs, and high-impact questions to ask hiring managers.\n\n"
            "• Practice out loud and time your answers.\n"
            "• Ask insightful reverse-interviewing questions to evaluate team culture.\n\n"
            "#CodingInterview #CareerAdvice #TechJobs #MyInterviewCopilot",

            "{prefix}: System Design & Behavioral Round Blueprint ({date})\n\n"
            "Quick checklist for this week's interview rounds:\n"
            "• Anchor on data flow and throughput requirements early.\n"
            "• Always quantify the impact in your behavioral examples.\n\n"
            "#Jobs #TechHiring #SystemDesign #InterviewTips"
        ]
    )

    # OpenAI API Key (Optional: for dynamic AI comments if USE_AI_COMMENTS=true)
    openai_api_key: Optional[str] = Field(
        default_factory=lambda: os.getenv("OPENAI_API_KEY", "")
    )

    # Operational Flags
    enabled: bool = Field(
        default_factory=lambda: os.getenv("FB_ENABLED", "false").lower() in ("true", "1", "yes")
    )
    dry_run: bool = Field(
        default_factory=lambda: os.getenv("FB_DRY_RUN", "false").lower() in ("true", "1", "yes")
    )
    auto_start: bool = Field(
        default_factory=lambda: os.getenv("FB_AUTO_START", "false").lower() in ("true", "1", "yes")
    )

    # Browser Storage Directory
    browser_data_dir: str = Field(
        default_factory=lambda: os.getenv(
            "FB_BROWSER_DATA_DIR",
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "browser_data")
        )
    )

    # Media Source Directory
    media_image_path: str = Field(
        default_factory=lambda: os.getenv(
            "FB_MEDIA_PATH",
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "media")
        )
    )

    @property
    def target_groups(self) -> List[str]:
        return [g.strip() for g in self.target_groups_raw.split(",") if g.strip()]

    @property
    def target_keywords(self) -> List[str]:
        return [k.strip() for k in self.target_keywords_raw.split(",") if k.strip()]

    @property
    def negative_keywords(self) -> List[str]:
        return [k.strip().lower() for k in self.negative_keywords_raw.split(",") if k.strip()]

    @property
    def mega_blacklist(self) -> List[str]:
        return [k.strip().lower() for k in self.mega_accounts_blacklist_raw.split(",") if k.strip()]

    @property
    def rest_blocks(self) -> List[str]:
        return [b.strip() for b in self.rest_blocks_raw.split(",") if b.strip()]


config = FacebookConfig()

