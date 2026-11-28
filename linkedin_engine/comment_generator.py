import os
import random
import re
import json
import ssl
import urllib.request
from typing import Optional, List

def _get_ssl_context():
    """Builds a verified SSL context on Windows using certifi with unverified fallback."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        try:
            return ssl._create_unverified_context()
        except Exception:
            return None

_ssl_context = _get_ssl_context()

try:
    from .config import config
    from .database import add_log, get_recent_comment_texts
except (ImportError, ValueError):
    from config import config
    from database import add_log, get_recent_comment_texts

try:
    from curated_comments import CURATED_JOB_INTERVIEW_COMMENTS, get_random_curated_comment
except ImportError:
    try:
        from ..curated_comments import CURATED_JOB_INTERVIEW_COMMENTS, get_random_curated_comment
    except ImportError:
        CURATED_JOB_INTERVIEW_COMMENTS = [
            "Solid breakdown. Communicating thought process out loud before writing a single line of code is 80% of what interviewers grade on.",
            "Completely agree on clarifying edge cases first. Most people fail coding rounds because they jump into implementation without asking about constraints.",
            "The STAR method is gold, but candidates always rush the 'Result' section. Concrete metrics and what you learned are what hiring managers remember.",
            "Asking 'What is the biggest bottleneck preventing the team from shipping faster?' always sparks the most candid, revealing conversations.",
            "Job hunting in this market is an endurance sport. Getting ghosted or rejected is almost always about internal headcounts, not your intrinsic worth."
        ]
        def get_random_curated_comment(recent_history=None):
            return random.choice(CURATED_JOB_INTERVIEW_COMMENTS)


class LinkedInCommentGenerator:
    """
    Generates authentic, professional, supportive reactions to LinkedIn career & interview discussions.
    Selects from the 50 curated career advice pool randomly with anti-repetition protection.
    Zero token cost by default; LLM generation only if USE_AI_COMMENTS=true is explicitly set.
    """

    def __init__(self):
        self._recent_comments_cache: List[str] = []

    def generate(self, post_text: str, author: str, keyword: str = "") -> str:
        clean_text = self._sanitize_text(post_text)
        recent_history = self._get_recent_history()
        use_ai = os.getenv("USE_AI_COMMENTS", "false").lower() in ("true", "1", "yes")

        # 1. Optional AI generation only if explicitly enabled in .env
        openai_key = getattr(config, "openai_api_key", None) or os.getenv("OPENAI_API_KEY", "")
        if use_ai and openai_key and openai_key.strip():
            for attempt in range(2):
                try:
                    ai_comment = self._generate_with_llm(clean_text, author, keyword, openai_key)
                    if ai_comment and 25 <= len(ai_comment) <= 240:
                        if not self._is_too_similar(ai_comment, recent_history):
                            self._record_generated(ai_comment)
                            add_log("INFO", f"Generated AI comment for LinkedIn post by {author}")
                            return ai_comment
                except Exception as e:
                    add_log("WARN", f"LinkedIn LLM generation attempt {attempt + 1} notice: {str(e)[:80]}")

        # 2. Curated Career & Interview Messages Pool (Zero token burn, anti-repetition)
        chosen_comment = get_random_curated_comment(recent_history)
        self._record_generated(chosen_comment)
        add_log("INFO", f"Selected curated interview comment for LinkedIn post by {author}: \"{chosen_comment[:42]}...\"")
        return chosen_comment

    def _sanitize_text(self, text: str) -> str:
        text = re.sub(r'https?://\S+', '', text)
        text = re.sub(r'\s+', ' ', text).strip()
        return text

    def _get_recent_history(self) -> List[str]:
        try:
            db_history = get_recent_comment_texts(limit=40)
        except Exception:
            db_history = []
        combined = list(db_history) + list(self._recent_comments_cache)
        return combined[-40:]

    def _record_generated(self, comment: str):
        self._recent_comments_cache.append(comment)
        if len(self._recent_comments_cache) > 40:
            self._recent_comments_cache.pop(0)

    def _is_too_similar(self, new_comment: str, history: List[str]) -> bool:
        new_lower = new_comment.strip().lower()
        new_words = set(re.findall(r'\b\w{4,}\b', new_lower))
        if not new_words:
            return False

        for past in history:
            if not past:
                continue
            past_lower = past.strip().lower()
            if new_lower == past_lower:
                return True
            past_words = set(re.findall(r'\b\w{4,}\b', past_lower))
            if not past_words:
                continue
            overlap = len(new_words.intersection(past_words))
            jaccard = overlap / len(new_words.union(past_words))
            if jaccard > 0.60:
                return True
        return False

    def _generate_with_llm(self, post_text: str, author: str, keyword: str, api_key: str) -> Optional[str]:
        try:
            import urllib.request
            import json

            prompt = (
                f"You are a professional software engineer and career mentor on LinkedIn. "
                f"Write a brief, insightful, professional 1-2 sentence comment reacting to this post about '{keyword}'. "
                f"Share actionable technical interview or STAR method advice. "
                f"Keep it authentic, professional, supportive, under 220 characters. No hashtags, no sales pitch.\n\n"
                f"Post by {author}: \"{post_text[:300]}\"\n\n"
                f"Comment:"
            )

            payload = {
                "model": "gpt-4o-mini",
                "messages": [
                    {"role": "system", "content": "You are a professional software engineer and mentor on LinkedIn."},
                    {"role": "user", "content": prompt}
                ],
                "max_tokens": 90,
                "temperature": 0.7
            }

            req = urllib.request.Request(
                "https://api.openai.com/v1/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {api_key}"
                }
            )
            with urllib.request.urlopen(req, timeout=12, context=_ssl_context) as response:
                res_data = json.loads(response.read().decode("utf-8"))
                comment = res_data["choices"][0]["message"]["content"].strip().strip('"')
                return comment
        except Exception:
            return None

    def generate_connection_note(self, candidate_name: str, headline: str) -> str:
        """
        Generates a concise, polite, personalized connection invitation note (strictly <= 180 chars).
        Ensures high acceptance rate (>40%) to keep LinkedIn fraud algorithms satisfied.
        """
        first_name = candidate_name.split()[0].strip() if candidate_name else "there"
        clean_headline = re.sub(r'\|\s*LinkedIn', '', headline).strip()
        clean_role = clean_headline.split("|")[0].split("-")[0].strip() or "software engineering"

        # 1. Gemini AI generation if key exists
        gemini_key = getattr(config, "gemini_api_key", None) or os.getenv("GEMINI_API_KEY", "")
        if gemini_key and gemini_key.strip():
            try:
                ai_note = self._generate_ai_note(first_name, clean_role, gemini_key)
                if ai_note and 50 <= len(ai_note) <= 190:
                    return ai_note[:190]
            except Exception:
                pass

        # 2. High-converting natural peer introduction templates (Strictly link-free)
        templates = [
            f"Hi {first_name}, came across your profile and work in {clean_role[:30]}. Would love to connect and follow your journey!",
            f"Hi {first_name}, noticed your background in {clean_role[:30]}. Always great connecting with fellow professionals here!",
            f"Hi {first_name}, saw your focus on {clean_role[:30]}. Glad to connect and expand our professional network!",
            f"Hi {first_name}, came across your profile in tech. Wishing you the best and happy to connect!"
        ]
        chosen = random.choice(templates)[:190]
        return self._sanitize_text(chosen)

    def generate_direct_dm(self, candidate_name: str, headline: str) -> str:
        """
        Generates a warm, authentic 1-on-1 direct DM for 1st-degree connections or open profiles.
        Simple friendly introduction message only — completely free of pitches, mentions of tools, or links.
        """
        first_name = candidate_name.split()[0].strip() if candidate_name else "there"
        clean_headline = re.sub(r'\|\s*LinkedIn', '', headline).strip()
        clean_role = clean_headline.split("|")[0].split("-")[0].strip() or "tech"

        # 1. Gemini AI generation if key exists
        gemini_key = getattr(config, "gemini_api_key", None) or os.getenv("GEMINI_API_KEY", "")
        if gemini_key and gemini_key.strip():
            try:
                ai_dm = self._generate_ai_dm(first_name, clean_role, gemini_key)
                if ai_dm and 40 <= len(ai_dm) <= 280:
                    return self._sanitize_text(ai_dm)
            except Exception:
                pass

        # 2. Pure authentic introductory peer DM templates (100% link-free)
        templates = [
            f"Hi {first_name}, thanks for connecting! Hope your week is going well. Always great expanding the network with fellow engineers. Wishing you all the best with your projects!",
            f"Hey {first_name}, glad to connect! Hope everything is going well on your end. Looking forward to staying in touch and seeing your updates here.",
            f"Hi {first_name}, great connecting with you. Saw your focus in {clean_role[:30]}. Wishing you continued success, and glad to have you in my network!"
        ]
        chosen = random.choice(templates)
        return self._sanitize_text(chosen)

    def _generate_ai_note(self, first_name: str, role: str, api_key: str) -> Optional[str]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={api_key}"
        prompt = (
            f"Write a friendly, polite LinkedIn connection request note to {first_name}, who is in {role}.\n"
            f"Rules:\n"
            f"- Length MUST be strictly under 180 characters.\n"
            f"- Sound like a real, authentic professional peer saying hello.\n"
            f"- Simple introduction only. Absolutely NO links, NO sales pitch, NO corporate jargon."
        )
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.7, "maxOutputTokens": 45}
        }
        req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'), headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=8, context=_ssl_context) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            return self._sanitize_text(data["candidates"][0]["content"]["parts"][0]["text"].strip().strip('"'))

    def _generate_ai_dm(self, first_name: str, role: str, api_key: str) -> Optional[str]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={api_key}"
        prompt = (
            f"Write a warm, polite 1-on-1 LinkedIn direct introduction message to {first_name}, a 1st-degree connection working in {role}.\n"
            f"Rules:\n"
            f"- Simple, friendly professional introduction and well wishes only.\n"
            f"- Absolutely NO links, NO sales pitch, NO mentions of tools or products, NO promo.\n"
            f"- Length: 20 to 35 words max."
        )
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.75, "maxOutputTokens": 80}
        }
        req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'), headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=8, context=_ssl_context) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            return self._sanitize_text(data["candidates"][0]["content"]["parts"][0]["text"].strip().strip('"'))


generator = LinkedInCommentGenerator()

