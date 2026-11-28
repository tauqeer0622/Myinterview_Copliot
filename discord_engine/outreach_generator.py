import os
import re
import json
import random
import urllib.request
from typing import Optional, Dict, Any


GREETINGS = [
    "Hey {name}!",
    "Hi {name},",
    "Hello {name}!",
    "Hey there {name},",
    "Yo {name},"
]

CONTEXT_OPENERS = [
    "saw you in the {server} server.",
    "noticed we're both in {server}.",
    "came across your profile in {server}.",
    "spotted you in the {server} community."
]

QUESTIONS = [
    "Are you currently preparing for technical interviews or looking for new SDE roles?",
    "How's your coding interview / LeetCode prep going lately?",
    "Are you actively interviewing right now or practicing system design?",
    "Just curious—are you exploring software engineering roles at the moment?",
    "Wanted to connect with fellow devs—are you prepping for any upcoming tech loops?"
]


class DiscordOutreachGenerator:
    """
    2-Step Anti-Spam Discord DM Synthesizer:
    - Step 1 (Icebreaker): Strictly ZERO links/URLs (prevents instant hCaptcha & token lock).
    - Step 2 (Invite Link): Sent ONLY after the recipient replies to Step 1.
    """

    def _strip_urls(self, text: str) -> str:
        cleaned = re.sub(r'https?://\S+', '', text)
        cleaned = re.sub(r'discord\.gg/\S+', '', cleaned)
        cleaned = re.sub(r'discord\.com/invite/\S+', '', cleaned)
        return re.sub(r'\s+', ' ', cleaned).strip()

    def _clean_name(self, display_name: str, username: str) -> str:
        raw = (display_name or "").strip() or (username or "").strip()
        if raw:
            part = raw.split()[0]
            alpha = re.sub(r'[^a-zA-Z0-9_]', '', part)
            if len(alpha) >= 2:
                return part
        return "there"

    def generate_step1_icebreaker(self, user: Dict[str, Any]) -> str:
        name = self._clean_name(user.get("display_name", ""), user.get("username", ""))
        server = (user.get("server_name") or "tech").strip()[:35]
        intent = user.get("intent_tags", "")

        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        if gemini_key:
            try:
                ai_msg = self._generate_with_gemini(name, server, intent, gemini_key)
                if ai_msg and 20 <= len(ai_msg) <= 220:
                    return self._strip_urls(ai_msg)
            except Exception:
                pass

        greeting = random.choice(GREETINGS).format(name=name)
        opener = random.choice(CONTEXT_OPENERS).format(server=server)
        question = random.choice(QUESTIONS)
        return self._strip_urls(f"{greeting} {opener} {question}")

    def generate_step2_invite(self, user: Dict[str, Any], invite_link: Optional[str] = None) -> str:
        link = (invite_link or os.getenv("DISCORD_INVITE_LINK", "") or os.getenv("COMPANY_URL", "https://myinterviewcopilot.com")).strip()
        name = self._clean_name(user.get("display_name", ""), user.get("username", ""))
        templates = [
            f"Awesome, thanks for replying {name}! Here's the link I wanted to share for live coding & interview prep: {link} — feel free to check it out anytime.",
            f"Nice to hear from you {name}! Since you're in the tech loop, thought you might find this helpful for mock & live interview prep: {link}",
            f"Appreciate the reply {name}! You can check it out here: {link} — best of luck with your upcoming rounds!"
        ]
        return random.choice(templates)

    def _generate_with_gemini(self, name: str, server: str, intent: str, api_key: str) -> Optional[str]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={api_key}"
        prompt = (
            f"Write a short, casual, friendly 1-to-2 sentence Discord DM icebreaker to {name}, "
            f"whom I share the '{server}' developer Discord server with (tags: {intent}).\n"
            f"Strict Rules:\n"
            f"- Ask a brief friendly question about their coding interview prep or SWE job search.\n"
            f"- Sound like a normal developer on Discord.\n"
            f"- ABSOLUTELY NO links, NO URLs, NO sales pitch, NO corporate jargon.\n"
            f"- Under 28 words."
        )
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.85, "maxOutputTokens": 60}
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data["candidates"][0]["content"]["parts"][0]["text"].strip().strip('"')


discord_outreach_generator = DiscordOutreachGenerator()

