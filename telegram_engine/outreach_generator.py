import os
import re
import json
import random
import urllib.request
from typing import Optional, Dict, Any

from telegram_engine.config import TELEGRAM_INVITE_LINK


GREETINGS = [
    "Hey {name}!",
    "Hi {name},",
    "Hello {name}!",
    "Hey there {name},",
    "Hi {name} —"
]

CONTEXT_OPENERS = [
    "saw you in the {group} group.",
    "noticed we're both in {group}.",
    "came across your profile in {group}.",
    "spotted you in the {group} community."
]

QUESTIONS = [
    "Are you currently preparing for technical interviews or looking for new SDE roles?",
    "How's your coding interview prep going lately?",
    "Are you actively interviewing right now or practicing system design / DSA?",
    "Just curious—are you exploring software engineering opportunities at the moment?",
    "Wanted to connect with fellow devs—are you prepping for any upcoming tech loops?"
]


class TelegramOutreachGenerator:
    """
    2-Step Anti-Spam Telegram DM Synthesizer:
    - Step 1 (Icebreaker): Strictly ZERO links/URLs. Unique per user via Gemini AI or combinatorial spintax.
    - Step 2 (Invite Link): Sent ONLY after the recipient replies to Step 1 (mutual chat, safe from PeerFloodError).
    """

    def _strip_urls(self, text: str) -> str:
        """Hard safety strip: Step 1 cold DMs must NEVER contain links or invite URLs."""
        cleaned = re.sub(r'https?://\S+', '', text)
        cleaned = re.sub(r't\.me/\S+', '', cleaned)
        return re.sub(r'\s+', ' ', cleaned).strip()

    def _clean_group_name(self, source_channel: str) -> str:
        if not source_channel:
            return "tech & coding"
        cleaned = source_channel.replace("@", "").replace("https://t.me/", "").strip()
        return cleaned[:35] if cleaned else "tech & coding"

    def _clean_first_name(self, first_name: str, username: str) -> str:
        if first_name and first_name.strip():
            part = first_name.strip().split()[0]
            # Keep clean alphanumeric names; fallback if emoji-only
            alpha = re.sub(r'[^a-zA-Z0-9]', '', part)
            if len(alpha) >= 2:
                return part
        return username.lstrip("@") if username else "there"

    def generate_step1_icebreaker(self, user: Dict[str, Any]) -> str:
        """Generates a unique, zero-link Step 1 icebreaker referencing the user's name and group."""
        name = self._clean_first_name(user.get("first_name", ""), user.get("username", ""))
        group = self._clean_group_name(user.get("source_channel", ""))
        intent = user.get("intent_tags", "")

        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        if gemini_key:
            try:
                ai_msg = self._generate_with_gemini(name, group, intent, gemini_key)
                if ai_msg and 20 <= len(ai_msg) <= 220:
                    return self._strip_urls(ai_msg)
            except Exception:
                pass

        greeting = random.choice(GREETINGS).format(name=name)
        opener = random.choice(CONTEXT_OPENERS).format(group=group)
        question = random.choice(QUESTIONS)
        msg = f"{greeting} {opener} {question}"
        return self._strip_urls(msg)

    def generate_step2_invite(self, user: Dict[str, Any], invite_link: Optional[str] = None) -> str:
        """Generates Step 2 follow-up containing the invite link after the user replies."""
        link = (invite_link or TELEGRAM_INVITE_LINK or "https://myinterviewcopilot.com").strip()
        name = self._clean_first_name(user.get("first_name", ""), user.get("username", ""))
        templates = [
            f"Awesome, thanks for replying {name}! Here's the link I wanted to share for live coding & interview prep: {link} — feel free to check it out anytime.",
            f"Nice to hear from you {name}! Since you're in the tech loop, thought you might find this helpful for mock & live interview prep: {link}",
            f"Appreciate the reply {name}! You can check out the community/resource here: {link} — best of luck with your upcoming rounds!"
        ]
        return random.choice(templates)

    def _generate_with_gemini(self, name: str, group: str, intent: str, api_key: str) -> Optional[str]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={api_key}"
        prompt = (
            f"Write a short, friendly, casual 1-to-2 sentence Telegram DM icebreaker to {name}, "
            f"whom I saw in the '{group}' Telegram developer group (tags: {intent}).\n"
            f"Strict Rules:\n"
            f"- Ask a brief friendly question about their interview prep or software engineering work.\n"
            f"- Sound like a normal developer peer.\n"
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


outreach_generator = TelegramOutreachGenerator()

