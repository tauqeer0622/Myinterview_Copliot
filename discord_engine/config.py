import os
from typing import List, Dict
from pydantic import BaseModel, Field
from dotenv import load_dotenv

load_dotenv()

class DiscordConfig(BaseModel):
    # Automation & Scraper Settings
    enabled: bool = Field(default=True)
    headless: bool = Field(default=False)
    scrape_interval_minutes: int = Field(default=30)
    max_messages_per_channel: int = Field(default=35)
    
    # Optional Discord Gateway Token (for high-speed API / Adaptive Prefix Member discovery)
    discord_token: str = Field(default_factory=lambda: os.getenv("DISCORD_TOKEN", ""))
    
    # Target Intent Detection Keywords
    intent_keywords: Dict[str, List[str]] = Field(default_factory=lambda: {
        "mock_interview": [
            "mock", "mock interview", "interview partner", "practice interview",
            "behavioral prep", "star method", "system design mock", "mock partner",
            "peer interview", "faang loop"
        ],
        "resume_review": [
            "resume review", "review my resume", "resume roast", "cv feedback",
            "critique my resume", "resume feedback", "ats resume", "resume check"
        ],
        "job_hunting": [
            "looking for role", "need work", "open to work", "applying to",
            "new grad", "internship", "referral", "hiring", "job search", "recruiter"
        ],
        "oa_help": [
            "online assessment", "codesignal", "hackerrank", "oa doubt",
            "oa questions", "assessment link"
        ]
    })
    
    # Target Channels across Verified Communities
    target_channels: List[Dict[str, str]] = Field(default_factory=lambda: [
        {"server": "NeetCode", "channel": "mock-interviews", "code": "ddjKRXPqtk"},
        {"server": "NeetCode", "channel": "leetcode-questions", "code": "ddjKRXPqtk"},
        {"server": "CS Career Hub", "channel": "mock-interviews", "code": "cscareerhub"},
        {"server": "CS Career Hub", "channel": "resume-review", "code": "cscareerhub"},
        {"server": "cscareers.dev", "channel": "resume-reviews", "code": "cscareers"},
        {"server": "cscareers.dev", "channel": "interview-prep", "code": "cscareers"},
        {"server": "cscareers.dev", "channel": "internships", "code": "cscareers"},
        {"server": "r/csMajors", "channel": "online-assessments", "code": "csmajors"},
        {"server": "r/csMajors", "channel": "recruiting", "code": "csmajors"},
        {"server": "WeMakeDevs", "channel": "mock-interviews", "code": "wemakedevs"},
        {"server": "WeMakeDevs", "channel": "resume-review", "code": "wemakedevs"},
        {"server": "100Devs", "channel": "the-hunt", "code": "100devs"},
        {"server": "100Devs", "channel": "career-strategy", "code": "100devs"},
        {"server": "The Odin Project", "channel": "getting-a-job", "code": "fbFCkYabZB"},
        {"server": "The Programmer's Hangout", "channel": "career-advice", "code": "programming"},
        {"server": "The Programmer's Hangout", "channel": "resume-reviews", "code": "programming"},
        {"server": "Reactiflux", "channel": "jobs-advice", "code": "reactiflux"},
        {"server": "freeCodeCamp", "channel": "career-advice", "code": "KVUmVXA"}
    ])

def get_discord_config() -> DiscordConfig:
    return DiscordConfig(
        enabled=os.getenv("DISCORD_ENABLED", "true").lower() in ("true", "1", "yes"),
        headless=os.getenv("DISCORD_HEADLESS", "false").lower() in ("true", "1", "yes"),
        scrape_interval_minutes=int(os.getenv("DISCORD_SCRAPE_INTERVAL", "30")),
        max_messages_per_channel=int(os.getenv("DISCORD_MAX_MESSAGES", "35")),
        discord_token=os.getenv("DISCORD_TOKEN", "")
    )

config = get_discord_config()

