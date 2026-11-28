import os
import random
import re
import json
import urllib.request
from typing import Optional, List, Dict

try:
    from .config import config
    from .database import add_log, get_recent_comment_texts
except (ImportError, ValueError):
    from config import config
    from database import add_log, get_recent_comment_texts


CATEGORY_POOLS: Dict[str, List[str]] = {
    "coding": [
        "Communicating your thought process out loud before writing a single line of code is 80% of what interviewers evaluate.",
        "Clarifying edge cases and input constraints first prevents getting stuck halfway through implementation.",
        "When the optimal solution doesn't click right away, walking through a clean brute-force approach keeps momentum alive.",
        "Manually tracing through your code with a test input before declaring you are finished catches subtle off-by-one bugs.",
        "Writing clean, modular helper functions in a coding round makes debugging 10x easier under timed pressure.",
        "Handling interviewer hints gracefully is such a strong signal—they want to see how collaborative you are to work with."
    ],
    "system_design": [
        "For system design, anchoring on read/write throughput and data flow before picking databases saves so much time.",
        "Interviewers don't expect a single 'perfect' architecture; they want to see your reasoning behind consistency vs. availability trade-offs.",
        "Doing quick back-of-the-envelope capacity estimates right at the start shows real engineering maturity.",
        "Asking about deployment frequency and CI/CD pipelines reveals the genuine engineering culture of the team.",
        "Discussing bottlenecks, caching layers, and failure recovery early on always steers system design rounds in the right direction."
    ],
    "behavioral": [
        "The STAR method is great, though candidates often rush the 'Result' part—concrete metrics and learnings are what panels remember.",
        "Having 4 to 5 versatile foundational stories that can pivot for conflict, failure, or ownership questions is a huge lifesaver.",
        "Authenticity stands out immediately; speaking honestly about real technical challenges builds real rapport with hiring managers.",
        "Talking through a genuine engineering mistake and what you changed afterward is often stronger than a rehearsed success story.",
        "Keeping behavioral answers concise under 2-3 minutes lets the interviewer ask natural follow-up questions."
    ],
    "job_hunt": [
        "Job hunting in tech right now is an endurance sport. Getting ghosted is usually about shifting internal headcounts, not your ability.",
        "Tailored, high-effort applications and warm peer networking beat spraying generic resumes every single time.",
        "Interview stamina is real. Doing realistic timed mock interviews builds muscle memory and keeps nerves calm.",
        "Treat every rejected loop as free data collection—write down those tricky questions while they are still fresh.",
        "Taking intentional rest days between heavy prep sprints keeps you sharp for actual technical rounds."
    ],
    "offer": [
        "Never accept on the spot—express enthusiasm and politely ask for 48-72 hours to review the complete compensation details.",
        "Total compensation matters far more than base salary alone; always factor in equity vesting schedules and bonus structure.",
        "Having active late-stage interview loops is the cleanest leverage you can have when aligning compensation."
    ]
}

HOOKS: List[str] = [
    "100% relate to this.",
    "Spot on.",
    "Solid take.",
    "Couldn't agree more.",
    "Really good point here.",
    "Man, this is so true.",
    "Such a helpful perspective.",
    "Great point."
]

SIGN_OFFS: List[str] = [
    "Wishing you the best with the upcoming rounds!",
    "Keep pushing forward, you've got this.",
    "Good luck with the job search!",
    "Hope the next conversation goes smoothly.",
    ""
]


class FacebookCommentGenerator:
    """
    Generates authentic, unique, context-aware replies for Facebook career & tech groups.
    Defeats Group Admin Assist / Meta AI duplicate text filters via:
    1. Free Google Gemini 1.5 Flash REST generation (when GEMINI_API_KEY is present).
    2. 4-stage combinatorial dynamic weaving with post-specific context anchoring.
    3. Jaccard word-overlap anti-repetition guardrails.
    """

    def __init__(self):
        self._recent_comments_cache: List[str] = []

    def generate(self, post_text: str, author: str, keyword: str = "") -> str:
        clean_text = self._sanitize_text(post_text)
        recent_history = self._get_recent_history()

        # 1. Free Google Gemini Generation (100% bespoke, bypasses all duplicate filters)
        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        if gemini_key:
            try:
                ai_reply = self._generate_with_gemini(clean_text, author, keyword, gemini_key)
                if ai_reply and 20 <= len(ai_reply) <= 260:
                    if not self._is_too_similar(ai_reply, recent_history):
                        self._record_generated(ai_reply)
                        add_log("INFO", f"Generated unique Gemini reply for Facebook post by {author}")
                        return ai_reply
            except Exception as e:
                add_log("WARN", f"Facebook Gemini generation notice: {str(e)[:80]}")

        # 2. Optional OpenAI generation if configured
        use_ai = os.getenv("USE_AI_COMMENTS", "false").lower() in ("true", "1", "yes")
        openai_key = getattr(config, "openai_api_key", None) or os.getenv("OPENAI_API_KEY", "")
        if use_ai and openai_key and openai_key.strip():
            try:
                ai_comment = self._generate_with_llm(clean_text, author, keyword, openai_key)
                if ai_comment and 20 <= len(ai_comment) <= 260:
                    if not self._is_too_similar(ai_comment, recent_history):
                        self._record_generated(ai_comment)
                        add_log("INFO", f"Generated OpenAI comment for Facebook discussion by {author}")
                        return ai_comment
            except Exception as e:
                add_log("WARN", f"Facebook LLM notice: {str(e)[:80]}")

        # 3. Dynamic 4-stage Context-Matched Synthesizer (Anti-Hash Guarantee)
        synthesized = self._synthesize_dynamic_reply(clean_text, recent_history)
        self._record_generated(synthesized)
        add_log("INFO", f"Synthesized unique reply for Facebook discussion by {author}: \"{synthesized[:45]}...\"")
        return synthesized

    def _synthesize_dynamic_reply(self, clean_text: str, recent_history: List[str]) -> str:
        lower = clean_text.lower()

        # Extract context bridge matching the specific discussion topic
        anchor_map = [
            ("leetcode", "Grinding LeetCode patterns under real interview timing is tough."),
            ("system design", "Navigating system design trade-offs on the fly is what senior panels look for."),
            ("dsa", "Getting comfortable with core DSA patterns takes steady practice."),
            ("mock interview", "Simulating real timed interviews through mock practice makes a huge difference."),
            ("star method", "Using the STAR framework with clear metrics helps answers land much better."),
            ("behavioral", "Behavioral rounds carry way more decision weight than most engineers realize."),
            ("react", "Frontend architecture and state trade-offs come up constantly in live loops."),
            ("python", "Clean, readable Python code really shines in timed coding screens."),
            ("java", "Writing clear object-oriented helpers in Java keeps live interviews structured."),
            ("rejected", "Getting rejected after putting in weeks of prep stings, even when it's just headcount shifts."),
            ("offer", "Reaching the offer stage in this hiring market is a huge accomplishment."),
            ("faang", "Big tech interview loops test stamina just as much as technical depth.")
        ]

        context_bridge = ""
        for term, bridge in anchor_map:
            if term in lower:
                context_bridge = bridge
                break

        if any(k in lower for k in ["leetcode", "dsa", "coding", "algorithm", "python", "java", "react", "javascript"]):
            category = "coding"
        elif any(k in lower for k in ["system design", "architecture", "microservice", "database", "aws", "cloud"]):
            category = "system_design"
        elif any(k in lower for k in ["behavioral", "star method", "hr", "conflict", "manager"]):
            category = "behavioral"
        elif any(k in lower for k in ["offer", "salary", "compensation", "negotiat"]):
            category = "offer"
        else:
            category = "job_hunt"

        pool = CATEGORY_POOLS.get(category, CATEGORY_POOLS["job_hunt"])

        for _ in range(10):
            hook = random.choice(HOOKS)
            advice = random.choice(pool)
            sign_off = random.choice(SIGN_OFFS) if not context_bridge else ""

            parts = [p for p in [hook, context_bridge, advice, sign_off] if p]
            result = " ".join(parts).strip()

            if not self._is_too_similar(result, recent_history):
                return result

        return f"{random.choice(HOOKS)} {random.choice(pool)}".strip()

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

    def _generate_with_gemini(self, post_text: str, author: str, keyword: str, api_key: str) -> Optional[str]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={api_key}"
        prompt = (
            f"You are an experienced software engineer participating in a Facebook developer/career group.\n"
            f"Write an authentic, supportive, 1-to-2 sentence comment replying directly to this post.\n"
            f"Author/Group: {author}\n"
            f"Post: \"{post_text[:300]}\"\n\n"
            f"Rules:\n"
            f"- Directly reference the specific topic or struggle mentioned in the post.\n"
            f"- Sound completely natural like a helpful peer engineer.\n"
            f"- Strictly NO links, NO promotional spam, NO hashtags, NO sales pitches.\n"
            f"- Keep it under 40 words."
        )
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.75, "maxOutputTokens": 75}
        }
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data["candidates"][0]["content"]["parts"][0]["text"].strip().strip('"')

    def _generate_with_llm(self, post_text: str, author: str, keyword: str, api_key: str) -> Optional[str]:
        try:
            prompt = (
                f"You are a professional software engineer and career mentor on Facebook. "
                f"Write a brief, insightful, supportive 1-2 sentence comment reacting to this post about '{keyword}'. "
                f"Share actionable technical interview advice or encouragement. "
                f"Keep it authentic, non-promotional, under 220 characters. No hashtags, no links.\n\n"
                f"Post by {author}: \"{post_text[:300]}\"\n\n"
                f"Comment:"
            )
            payload = {
                "model": "gpt-4o-mini",
                "messages": [
                    {"role": "system", "content": "You are a professional software engineer and career mentor."},
                    {"role": "user", "content": prompt}
                ],
                "max_tokens": 90,
                "temperature": 0.7
            }
            req = urllib.request.Request(
                "https://api.openai.com/v1/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
            )
            with urllib.request.urlopen(req, timeout=12) as response:
                res_data = json.loads(response.read().decode("utf-8"))
                return res_data["choices"][0]["message"]["content"].strip().strip('"')
        except Exception:
            return None


generator = FacebookCommentGenerator()
