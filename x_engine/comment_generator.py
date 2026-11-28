import os
import random
import re
import json
import ssl
import urllib.request
from typing import Optional, List, Dict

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
            "Asking 'What is the biggest bottleneck preventing the team from shipping faster?' always sparks the most candid, revealing conversations."
        ]
        def get_random_curated_comment(recent_history=None):
            return random.choice(CURATED_JOB_INTERVIEW_COMMENTS)


# Categorized advice pool for semantic matching
CATEGORY_POOLS: Dict[str, List[str]] = {
    "coding": [
        "Communicating thought process out loud before writing code is 80% of what interviewers grade on.",
        "Clarifying edge cases and constraints first prevents getting stuck halfway through implementation.",
        "When the optimal solution doesn't immediately click, communicating a working brute force first keeps momentum alive.",
        "Testing your code manually with a trace table before declaring you're finished makes a huge positive impression.",
        "Understanding the underlying sliding window or BFS pattern is what actually transfers under interview pressure.",
        "Writing clean, modular helper functions in an interview makes debugging 10x easier under pressure.",
        "Handling interviewer hints gracefully is such an underrated signal. They want to see how coachable you are."
    ],
    "system_design": [
        "For system design, anchoring on throughput and data flow before picking databases saves so much time.",
        "Great point on trade-offs. Interviewers want to see why you chose consistency over availability, not a single 'perfect' answer.",
        "Back-of-the-envelope calculations right at the start set the tone for the entire system design loop.",
        "Always asking about deployment frequency and CI/CD maturity reveals the true engineering culture of the team.",
        "Inquiring about how the team handles on-call rotations and technical debt gives you the real picture."
    ],
    "behavioral": [
        "The STAR method is gold, but candidates always rush the 'Result' section. Concrete metrics are what interviewers remember.",
        "Having 4-5 versatile foundational stories mapped out that can pivot to fit conflict, failure, or leadership questions is a lifesaver.",
        "Authenticity stands out so much. Speaking honestly about real challenges builds instant rapport with hiring teams.",
        "Talking through a genuine failure and what you concretely changed afterward is often more impressive than an effortless success story.",
        "Keep answers under 2-3 minutes max. Deliver the core takeaway and let the interviewers ask follow-ups.",
        "Framing conflict as 'disagree and commit' with objective data instead of personal tension shows true team maturity."
    ],
    "job_hunt": [
        "Job hunting in this market is an endurance sport. Getting ghosted or rejected is almost always about internal headcounts, not your intrinsic worth.",
        "Pacing yourself is crucial. Submitting tailored, high-effort applications with warm reach-outs beats spraying generic resumes every time.",
        "Interview stamina is real. Doing realistic mock interviews under timed conditions builds muscle memory and calms nerves.",
        "Don't let a bad first round derail your confidence for the rest of the loop. Panels evaluate independently.",
        "Treat every rejected interview loop as free real-time data collection. Refine those tricky questions that night.",
        "Taking intentional rest days during the job hunt prevents burnout. You can't show energy in an interview on an empty battery."
    ],
    "offer": [
        "Never accept on the spot. Always express genuine gratitude and ask for 48-72 hours to review the full compensation package.",
        "Total compensation matters more than base salary alone. Always scrutinize equity vesting schedules, bonuses, and benefits.",
        "Negotiating is standard business practice. Companies almost never pull an offer just because a candidate respectfully asked for alignment.",
        "Having competing offers or even active interview loops in late stages is the strongest leverage you have.",
        "If base salary is strictly band-locked, ask for a signing bonus, additional equity, or a dedicated review cycle at 6 months."
    ]
}

NATURAL_HOOKS: List[str] = [
    "From experience,",
    "The biggest thing that helped me:",
    "One pattern I see a lot in loops:",
    "A good mental model here:",
    "Honestly,",
    "An effective trick for this:",
    "One practical nuance:",
    "What usually helps in these screens:",
    "A clean way to approach this:",
    "Worth noting:"
]

SIGN_OFFS: List[str] = [
    "Keep pushing!",
    "You've got this.",
    "Rooting for you on the next one!",
    "Good luck with the loops.",
    "Hope the next round goes much smoother!",
    "",
    "",
    ""
]


class XCommentGenerator:
    """
    Generates high-value, authentic, non-spam replies to career & interview tweets on X.
    Prevents 'Probable Spam' flagging via:
    1. Strict contextual relevance filter (rejects crypto, medical, news, off-topic tweets).
    2. Context-aware category matching (coding, system design, behavioral, job search).
    3. Natural conversational variation hooks (anti-hash fingerprinting).
    4. Optional free Gemini API or OpenAI API integration for 100% unique per-tweet replies.
    """

    def __init__(self):
        self._recent_comments_cache: List[str] = []

    def is_relevant(self, post_text: str) -> bool:
        """Verify the tweet is genuinely about coding, tech interviews, software engineering, or tech job search."""
        if not post_text or len(post_text.strip()) < 15:
            return False

        lower = post_text.lower()

        # Hard exclusions: crypto, medical, academic dishonesty, NSFW
        excluded = [
            "crypto", "bitcoin", "btc", "eth", "solana", "usmle", "medical", "doctor",
            "nursing", "forex", "airdrop", "giveaway", "betting", "casino", "assignment help",
            "essay writer", "homework help", "sugar daddy", "whatsapp"
        ]
        if any(ex in lower for ex in excluded):
            return False

        # Must match at least one tech/interview/career keyword
        tech_signals = [
            "interview", "leetcode", "dsa", "coding", "algorithm", "system design",
            "software engineer", "developer", "sde", "frontend", "backend", "fullstack",
            "mock interview", "star method", "behavioral", "hiring", "job search", "job hunt",
            "rejection", "rejected", "ghosted", "offer", "recruiter", "resume", "faang",
            "technical screen", "online assessment", "oa test"
        ]
        return any(sig in lower for sig in tech_signals)

    def generate(self, post_text: str, author: str, keyword: str = "") -> Optional[str]:
        clean_text = self._sanitize_text(post_text)

        # 1. Relevance check - prevents replying to irrelevant posts that trigger spam flags
        if not self.is_relevant(clean_text):
            add_log("INFO", f"Tweet by @{author} is not relevant to tech/interview topics. Skipping to protect account reputation.")
            return None

        recent_history = self._get_recent_history()

        # 2. Free Gemini API Generation (Best anti-spam: 100% unique, per-tweet bespoke reply)
        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        if gemini_key:
            try:
                ai_reply = self._generate_with_gemini(clean_text, author, keyword, gemini_key)
                if ai_reply and 15 <= len(ai_reply) <= 220:
                    if not self._is_too_similar(ai_reply, recent_history):
                        self._record_generated(ai_reply)
                        add_log("INFO", f"Generated unique Gemini reply for @{author}: \"{ai_reply[:45]}...\"")
                        return ai_reply
            except Exception as e:
                add_log("WARN", f"Gemini generation notice: {str(e)[:80]}")

        # 3. OpenAI Generation (if configured)
        openai_key = getattr(config, "openai_api_key", None) or os.getenv("OPENAI_API_KEY", "").strip()
        use_ai = os.getenv("USE_AI_COMMENTS", "false").lower() in ("true", "1", "yes")
        if (use_ai or openai_key) and openai_key:
            try:
                ai_reply = self._generate_with_openai(clean_text, author, keyword, openai_key)
                if ai_reply and 15 <= len(ai_reply) <= 220:
                    if not self._is_too_similar(ai_reply, recent_history):
                        self._record_generated(ai_reply)
                        add_log("INFO", f"Generated OpenAI reply for @{author}")
                        return ai_reply
            except Exception as e:
                add_log("WARN", f"OpenAI generation notice: {str(e)[:80]}")

        # 4. Context-Matched Dynamic Category Synthesis (Fallback when no AI key is provided)
        chosen_comment = self._get_contextual_fallback(clean_text, recent_history)
        self._record_generated(chosen_comment)
        add_log("INFO", f"Selected context-matched reply for @{author}: \"{chosen_comment[:45]}...\"")
        return chosen_comment

    def _get_contextual_fallback(self, clean_text: str, recent_history: List[str]) -> str:
        """
        Synthesizes a semantically linked, non-duplicate reply using 4-part combinatorial weaving:
        [Conversational Hook] + [Tweet-Specific Context Anchor] + [Tailored Advice] + [Encouraging Sign-off]
        Defeats exact-match and LSH hash filters while maximizing X semantic relevance.
        """
        lower = clean_text.lower()

        # 1. Extract specific context anchors directly from parent tweet
        anchor_map = [
            ("dynamic programming", "Dynamic programming patterns take real time before they click."),
            ("leetcode", "LeetCode grinding under interview timing is a completely different beast."),
            ("graph", "Graph traversal problems (BFS/DFS) trip up even senior devs under timed pressure."),
            ("recursion", "Thinking through recursive base cases clearly makes everything else easier."),
            ("system design", "System design trade-offs are what senior engineering panels care about most."),
            ("database", "Picking between SQL and NoSQL trade-offs early keeps the design clean."),
            ("microservice", "Discussing microservice boundaries and failure isolation really stands out."),
            ("behavioral", "Behavioral loops carry way more weight than most engineers expect."),
            ("star method", "Structuring stories with crisp metrics using the STAR framework is huge."),
            ("ghosted", "Getting ghosted after multiple rounds is exhausting and rarely reflects skill."),
            ("rejected", "Getting rejected in late rounds stings, even when it's just headcount shifts."),
            ("offer", "Getting to the offer stage is a massive win in this hiring market."),
            ("salary", "Comp negotiation feels intimidating, but hiring teams expect it."),
            ("faang", "Big tech interview loops test endurance just as much as raw coding ability."),
            ("mock interview", "Simulating real interview pressure with mock sessions changes everything."),
            ("resume", "Tailoring resume bullet points to measurable impact gets past screens fast.")
        ]

        context_bridge = ""
        for term, bridge in anchor_map:
            if term in lower:
                context_bridge = bridge
                break

        # 2. Determine best matching advice bucket
        if any(k in lower for k in ["leetcode", "dsa", "coding", "algorithm", "time complexity", "recursion", "array", "tree", "graph", "dp", "dynamic programming"]):
            category = "coding"
        elif any(k in lower for k in ["system design", "architecture", "microservice", "database", "throughput", "latency", "scale"]):
            category = "system_design"
        elif any(k in lower for k in ["behavioral", "star method", "hr", "culture", "conflict", "manager"]):
            category = "behavioral"
        elif any(k in lower for k in ["offer", "salary", "compensation", "negotiat", "rsu", "equity", "package"]):
            category = "offer"
        else:
            category = "job_hunt"

        pool = CATEGORY_POOLS.get(category, CATEGORY_POOLS["job_hunt"])

        # 3. Synthesize candidates and reject any phrase too similar to recent history
        for _ in range(10):
            base_advice = random.choice(pool)
            hook = random.choice(NATURAL_HOOKS)
            sign_off = random.choice(SIGN_OFFS) if not context_bridge else ""

            parts = [p for p in [hook, context_bridge, base_advice, sign_off] if p]
            synthesized = " ".join(parts).strip()

            # Keep within crisp tweet reply length (under 240 chars)
            if len(synthesized) > 240 and context_bridge:
                synthesized = f"{hook} {context_bridge} {sign_off}".strip()

            if not self._is_too_similar(synthesized, recent_history):
                return synthesized

        return f"{random.choice(NATURAL_HOOKS)} {random.choice(pool)}".strip()

    def _sanitize_text(self, text: str) -> str:
        text = re.sub(r'https?://\S+', '', text)
        text = re.sub(r'@\w+', '', text)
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
        """Calls Google Gemini 1.5 Flash via native REST endpoint for zero-repetition contextual replies."""
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={api_key}"
        prompt = (
            f"You are a helpful software engineering mentor and interview prep peer on Tech Twitter.\n"
            f"Write an authentic, casual, 1-to-2 sentence reply directly addressing this tweet.\n"
            f"Author: @{author}\n"
            f"Tweet: \"{post_text[:280]}\"\n\n"
            f"Guidelines:\n"
            f"- Sound like a real software engineer on Twitter/X.\n"
            f"- Share a practical, sharp insight on coding interviews, system design trade-offs, behavioral STAR method, or job search resilience.\n"
            f"- Directly address the specific situation mentioned in the tweet.\n"
            f"- Strictly NO links, NO product promotion, NO hashtags, NO corporate jargon.\n"
            f"- Keep it between 15 and 30 words max."
        )
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.75, "maxOutputTokens": 65}
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode('utf-8'),
            headers={'Content-Type': 'application/json'}
        )
        with urllib.request.urlopen(req, timeout=8, context=_ssl_context) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
            return text.strip('"').strip("'")

    def _generate_with_openai(self, post_text: str, author: str, keyword: str, api_key: str) -> Optional[str]:
        from openai import OpenAI
        client = OpenAI(api_key=api_key)

        prompt = (
            f"You are a seasoned software engineering mentor on Tech Twitter.\n"
            f"Write an authentic, sharp 1-sentence reply to this tweet.\n"
            f"Author: @{author}\n"
            f"Tweet: \"{post_text[:280]}\"\n\n"
            f"Guidelines:\n"
            f"- Sound like a real senior engineer or peer on Tech Twitter.\n"
            f"- Directly acknowledge what they said.\n"
            f"- Practical advice on coding rounds, system design, or interview mindset.\n"
            f"- No links, no promotional hashtag spam, no sales tone.\n"
            f"- Length: 15 to 25 words max."
        )

        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
            max_tokens=65
        )
        return response.choices[0].message.content.strip().strip('"')


generator = XCommentGenerator()


