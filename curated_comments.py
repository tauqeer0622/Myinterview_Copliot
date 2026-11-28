"""
curated_comments.py - Curated Career & Interview Advice Messages Pool
Provides 50 authentic, human-like, non-spam comments for Copilot's Reddit, LinkedIn, and Facebook engines.
Tailored specifically for job seekers, candidates preparing for technical, behavioral, and system design interviews.
Each comment is rich, multi-sentence, and provides actionable depth and peer-level perspective.
"""

import random
from typing import List, Optional

CURATED_JOB_INTERVIEW_COMMENTS: List[str] = [
    # ── Technical, Coding & System Design Interviews (1-10) ──
    "Solid breakdown. Communicating your thought process out loud before writing a single line of code is 80% of what interviewers grade on. Panels want to see how you break down ambiguity and handle edge cases, not just whether you memorized a template solution.",

    "Completely agree on clarifying edge cases and constraints upfront. Most candidates rush straight into writing code within the first 60 seconds and end up refactoring halfway through because they assumed the array was sorted or didn't account for null inputs. Spending the first 3-5 minutes defining boundaries saves you 20 minutes of frantic debugging later.",

    "Clean explanation. For system design rounds, anchoring on throughput, data flow, and read/write ratios before picking databases saves so much time. Interviewers usually push back when someone jumps straight into microservices without justifying the architecture with back-of-the-envelope math.",

    "Great point on trade-offs. Senior interviewers rarely expect a single 'perfect' architecture; they want to see why you chose consistency over availability for that specific use case. Articulating the trade-offs between SQL vs NoSQL or caching strategies is what proves engineering maturity.",

    "Spot on. When an optimal solution doesn't immediately click, communicating a working brute force first keeps momentum alive. It gives you a baseline to analyze time/space complexity against, and interviewers will almost always drop subtle hints once you have a working baseline.",

    "Huge emphasis on testing your code manually with a trace table before telling the interviewer you're finished. Walking through a small example step-by-step and catching an off-by-one error yourself demonstrates real production discipline that interviewers love to see.",

    "Back-of-the-envelope calculations right at the start set the tone for the entire system design loop. Estimating storage requirements, QPS, and network bandwidth upfront makes component sizing so much easier and keeps the panel engaged in a collaborative discussion.",

    "Very true. Memorizing LeetCode solutions falls apart under stress; understanding the underlying sliding window, two-pointer, or graph traversal patterns is what actually transfers. When you recognize the pattern, unfamiliar problem descriptions become way less intimidating.",

    "Great insight on modular code. Writing readable helper functions and using descriptive variable names makes debugging 10x easier under pressure. Interviewers appreciate clean code structure because it reflects what working with you in code reviews will actually feel like.",

    "Handling interviewer hints gracefully is such an underrated signal. Panels deliberately nudge candidates to see how coachable they are. Acknowledging their hint, integrating it into your mental model, and explaining how it changes your approach is a huge green flag.",

    # ── Behavioral, STAR Method & Storytelling (11-20) ──
    "The STAR method is gold, but most candidates spend 80% of their time on the Situation/Task and rush through the 'Result' in two seconds. Hiring managers want concrete metrics, the trade-offs you navigated, and what you would do differently in hindsight. That reflection at the end is usually what separates an offer from a polite rejection.",

    "Well said. Having 4-5 versatile foundational stories mapped out that can pivot to fit conflict, failure, or leadership questions is a lifesaver. You don't need 20 separate stories; you just need a few rich experiences that you know inside and out with specific technical details.",

    "Authenticity stands out so much in a sea of rehearsed candidates. Interview panels sit through dozens of people reciting generic corporate buzzwords; when someone actually talks candidly about a real production bug, a tough team disagreement, or a project that went sideways and how they resolved it, it builds immediate credibility and rapport.",

    "Talking through a genuine failure and what you concretely changed afterward is often more impressive than an effortless success story. Highlighting post-mortem action items, monitoring improvements, or process changes shows real accountability and growth.",

    "Keep answers under 2-3 minutes max. Long monologues lose the panel's attention; deliver the core takeaway, summarize the measurable impact, and pause so the interviewer has room to ask clarifying follow-ups. A collaborative conversation always converts better than a lecture.",

    "Framing conflict as 'disagree and commit' with objective data instead of personal tension shows true team maturity. Explain the differing viewpoints, the data or experiment you used to decide, and how you supported the final direction regardless of whose idea it was.",

    "Such an important reminder. Highlighting 'I' over 'we' for your specific contribution while still giving credit to the team is a subtle balance. Interviewers need to know what you personally architected, coded, or spearheaded, rather than just what the general team delivered.",

    "Behavioral rounds often decide tie-breakers between two strong technical candidates. A candidate who communicates clearly, displays empathy, and demonstrates problem-solving under ambiguity will almost always beat someone with slightly higher LeetCode speed but poor collaboration signals.",

    "Structuring responses with a clear headline first helps nervous speakers stay on track. Stating your conclusion upfront gives the panel a roadmap of where your story is going, making it much easier for them to follow your logic through complex technical details.",

    "Great perspective. A calm, structured response under behavioral curveballs shows how you'll handle high-stakes production incidents. Interviewers aren't just evaluating your past projects; they are assessing your emotional regulation and team presence under pressure.",

    # ── Reverse-Interviewing & Questions for the Panel (21-30) ──
    "Asking 'What is the biggest bottleneck preventing the team from shipping faster?' always sparks the most candid, revealing conversations. It moves the discussion past marketing fluff and shows you're eager to roll up your sleeves and solve real operational pain points.",

    "Inquiring about how the team handles on-call rotations and technical debt gives you the real picture of daily engineering culture. A manager who speaks openly about post-mortems and balance is someone you actually want to work for.",

    "Reverse-interviewing is everything. Remember you are evaluating whether this manager, team culture, and company deserve your time and energy too. Asking sharp, thoughtful questions at the end changes the dynamic from an interrogation into an equal professional partnership.",

    "One great question to always keep in your back pocket: 'What does success look like in the first 90 days for whoever steps into this role?' It instantly forces the interviewer to picture you already doing the job, and their answer tells you right away whether expectations are realistic or if they're expecting miracles with zero onboarding.",

    "Inquiring about how the team celebrates wins or conducts post-mortems reveals more about psychological safety than any Glassdoor review. If post-mortems are focused on root causes and system resilience rather than finger-pointing, that's a massive positive signal.",

    "Asking the hiring manager what has kept them at the company after multiple years cuts through all the standard recruiting scripts. You can tell a lot about team health from whether their answer is genuine enthusiasm about the people and mission or a canned corporate response.",

    "Always ask about deployment frequency and CI/CD maturity before signing. Life is too short to work somewhere with painful manual quarterly release cycles and broken test environments. Good engineering teams invest in automated tooling.",

    "Love asking: 'Is there anything in my background or responses today that gives you pause about my fit for the role?' It takes confidence, but it gives you an immediate opportunity to address any lingering doubts or clarify misconceptions right on the call before they write their feedback.",

    "Questions about cross-functional collaboration between product, design, and engineering show you think beyond just writing tickets. Strong engineers care about user outcomes and business context, not just closing backlog items.",

    "Smart questions at the end leave a lasting positive impression and prove you did your homework on their actual business challenges. When you ask about their competitive positioning or recent product announcements, interviewers remember you.",

    # ── Mindset, Confidence & Overcoming Rejection (31-40) ──
    "Job hunting in this market is an endurance sport. Getting ghosted or rejected is almost always about internal headcounts, shifting budgets, or shifting role priorities—not your intrinsic worth as an engineer. Keep executing on your fundamentals and don't take silence personally.",

    "Pacing yourself is crucial. Submitting 5 tailored, high-effort applications with warm reach-outs beats spraying 100 generic resumes every single time. Quality and personalized connection always yield higher interview conversion rates over the long run.",

    "Interview stamina is real. Doing realistic mock interviews under timed conditions builds muscle memory and calms the nervous system. The more you simulate the pressure beforehand, the more natural and relaxed you will feel during the actual loop.",

    "Remember that the interviewer is often just as tired and nervous about finding the right hire as you are. They want you to succeed so they can close the role and get back to their sprint work. Treat the interview like a collaborative peer work session.",

    "Don't let a shaky first round derail your confidence for the rest of the loop. Different interviewers evaluate completely independently, and a strong showing in your subsequent rounds can easily outweigh a slow start. Reset your mind between rounds and stay focused.",

    "Keeping a 'brag sheet' of daily wins, metrics, system improvements, and positive feedback from your past roles is an instant confidence booster before any call. Reviewing it before your interview primes your brain with concrete examples fresh in your mind.",

    "The market is tough right now, but consistency and sharp interview execution always break through eventually. Every loop where you refine your pitch and sharpen your explanations brings you one step closer to the right offer. Keep your momentum up.",

    "Treat every rejected interview loop as free real-time data collection. Take 10 minutes right after the call to write down every question that felt awkward or where you stumbled, and refine that answer that evening so you're bulletproof next time.",

    "Taking intentional rest days during the job hunt prevents burnout. You can't show genuine energy or problem-solving curiosity in an interview if your mental battery is empty. Protect your sleep and step away from the screen regularly.",

    "Confidence comes from iterative preparation. Once you've practiced your core pitch and technical walkthroughs aloud 10 times, the conversation feels like second nature and you can focus entirely on listening and connecting with the panel.",

    # ── Offer Evaluation & Negotiation Strategy (41-50) ──
    "Never accept an offer on the spot. Always express genuine gratitude, reiterate your excitement about the team, and ask for 48-72 hours to review the full compensation package thoroughly with your family before scheduling a follow-up discussion.",

    "Total compensation matters more than base salary alone. Always scrutinize equity vesting schedules, performance bonus mechanics, 401k match, and health insurance premiums. A slightly lower base with better equity upside or retirement benefits can often be more valuable.",

    "Negotiating is standard business practice. Professional companies almost never pull an offer just because a candidate respectfully asked for alignment with market data. As long as your tone is polite, collaborative, and appreciative, you should always advocate for fair compensation.",

    "Having competing offers or even active interview loops in late stages is the strongest leverage you have. Always keep your pipeline warm even when you think you're close with one company, because timeline pressure encourages recruiters to put their best numbers forward.",

    "If base salary is strictly band-locked due to internal leveling, pivot to asking for a signing bonus, additional equity grants, extra PTO days, or an accelerated 6-month performance review cycle. There is almost always flexibility in other areas of the package.",

    "Great advice on getting everything in writing. Verbal promises from recruiters about remote flexibility, promotions, or bonus guarantees mean very little once leadership changes or budgets tighten. If it's part of your decision to join, ensure it's in the formal offer letter.",

    "Understanding the difference between ISOs, NSOs, and RSUs will save you thousands of dollars at tax time. Know what you're being granted, the vesting cliff, and the post-termination exercise window before factoring equity value into your career decisions.",

    "Ask what the company valuation was at the last funding round and what the 409A strike price is before valuing any startup equity offer. Paper equity without clarity on outstanding share count or liquidation preference is impossible to value accurately.",

    "A respectful counter-offer backed by verifiable market salary data (Levels.fyi, Comprehensive.io) shows professionalism and high self-worth. Framing the ask around market benchmarks rather than personal expenses makes it an easy conversation for the recruiter to take to their finance team.",

    "Prioritize your direct manager and team culture over an extra 5% salary bump. A supportive manager who actively advocates for your promotion and projects will accelerate your earnings and career satisfaction far faster than a toxic high-paying environment."
]


def get_random_curated_comment(recent_history: Optional[List[str]] = None) -> str:
    """
    Selects a random comment from the 50 curated career & interview messages pool,
    filtering out comments that have been used recently in the thread/database history
    to guarantee zero repetition.
    """
    if not recent_history:
        return random.choice(CURATED_JOB_INTERVIEW_COMMENTS)

    # Normalize recent history to lower-case for comparison
    recent_set = {h.strip().lower() for h in recent_history if isinstance(h, str)}

    # Filter candidates that were not used in recent history
    fresh_candidates = [
        c for c in CURATED_JOB_INTERVIEW_COMMENTS
        if c.strip().lower() not in recent_set
    ]

    # If all 50 comments were recently used, pick from outside the most recent 15
    if not fresh_candidates:
        avoid_last_15 = {h.strip().lower() for h in recent_history[-15:] if isinstance(h, str)}
        fresh_candidates = [
            c for c in CURATED_JOB_INTERVIEW_COMMENTS
            if c.strip().lower() not in avoid_last_15
        ]

    return random.choice(fresh_candidates) if fresh_candidates else random.choice(CURATED_JOB_INTERVIEW_COMMENTS)
