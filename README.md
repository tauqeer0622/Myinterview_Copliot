# MyInterview Copilot — Multi-Platform Growth Automation Suite
### Targeted Audience: Job Seekers, Software Engineers, Career Switchers & Candidates
**Product Website:** [https://myinterviewcopilot.com](https://myinterviewcopilot.com)

---

## 1. Overview & Strategy Pivot

This repository contains the ported and adapted multi-platform autonomous growth architecture for **Copilot (MyInterview Copilot)**, covering:
1. **Facebook (`facebook_engine`)**: Autonomous discussion discovery & commenting under job search, LeetCode, software engineering, and interview preparation posts.
2. **X / Twitter (`x_engine`)**: Anti-spam, high-visibility contextual replies on tech career and interview threads (`-filter:replies` with strict thread density checks).
3. **Reddit (`reddit_engine`)**: Discovers and comments under active career, LeetCode, system design, and job search discussions across top subreddits (`r/cscareerquestions`, `r/jobs`, `r/interviews`, `r/resumes`, `r/careerguidance`, `r/ITCareerQuestions`) with human typing cadence and anti-spam pacing.
4. **LinkedIn (`linkedin_engine`)**: Safeguarded professional career & interview engagement with strict 8/day limits, 6–12 min human pacing, layoff/grief sensitivity shield, and instant checkpoint circuit breakers.

All platforms use **real visual Google Chrome browser sessions (`headless=False`)** powered by Playwright with persistent browser user profiles (`browser_data`), realistic typing cadence, dwell time simulation, and automated circuit breakers for anti-ban resilience.

---

## 2. Directory Structure

```
d:\Copilot\
├── facebook_engine/
│   ├── browser_data/           # Persistent Facebook Chrome profile & cookies
│   ├── __init__.py
│   ├── browser_controller.py   # Playwright visual controller (Lexical editor, human typing)
│   ├── comment_generator.py    # Zero-token curated advice pool + optional OpenAI LLM
│   ├── config.py               # Pydantic schema for Facebook settings
│   ├── database.py             # SQLite audit trail (facebook_data.db)
│   ├── engine.py               # Discovery & search rotation loop + circuit breakers
│   ├── login.py                # 1-click interactive login helper
│   └── test_post.py            # Single-discussion comment test utility
│
├── x_engine/
│   ├── browser_data/           # Persistent X Chrome profile & cookies
│   ├── __init__.py
│   ├── browser_controller.py   # Stealth Playwright controller + GraphQL interception
│   ├── comment_generator.py    # Anti-repetition career reply generator
│   ├── config.py               # Pydantic schema for X settings
│   ├── database.py             # SQLite audit trail (x_data.db)
│   ├── engine.py               # Search & reply loop + 24h cooldown + session rests
│   ├── media_manager.py        # Cheat sheet / guide card attachment manager
│   ├── login.py                # 1-click interactive login helper
│   └── test_comment.py         # Single-reply test utility
│
├── reddit_engine/
│   ├── browser_data/           # Persistent Reddit Chrome profile & cookies
│   ├── __init__.py
│   ├── browser_controller.py   # Modern Reddit (Shreddit) controller + flair handling
│   ├── config.py               # Pydantic schema for Reddit settings
│   ├── database.py             # SQLite audit trail (reddit_data.db)
│   ├── engine.py               # Subreddit distribution loop + karma health gates
│   ├── login.py                # 1-click interactive login helper
│   └── test_post.py            # Single-post test utility
│
├── linkedin_engine/
│   ├── __init__.py
│   ├── browser_controller.py   # Safeguarded LinkedIn controller
│   ├── comment_generator.py    # Zero-token curated advice pool + LLM
│   ├── config.py               # Pydantic schema for LinkedIn settings
│   ├── database.py             # SQLite audit trail (linkedin_data.db)
│   ├── engine.py               # Human pacing & circuit breaker loop
│   ├── login.py                # 1-click interactive login helper
│   └── test_comment.py         # Test commenting utility
│
├── discord_engine/
│   ├── __init__.py
│   ├── browser_controller.py   # Playwright visual channel harvester
│   ├── config.py               # Target channels & intent keywords
│   ├── database.py             # SQLite audit trail (discord_data.db)
│   ├── engine.py               # Autonomous scraping loop
│   ├── login.py                # 1-click interactive Discord login helper
│   ├── member_scanner.py       # High-speed Adaptive Prefix search tree
│   └── test_scrape.py          # SQLite database verification test
│
├── curated_comments.py         # 50 authentic, high-value career & interview comments
├── discord_communities.html    # Verified 25+ Discord Student & Job Seeker Hub directory
├── main.py                     # Unified multi-platform orchestration manager
├── requirements.txt            # Python dependencies (Playwright, Pydantic, etc.)
├── .env.example                # Documented configuration template
├── .env                        # Active environment variables
│
├── login_facebook.bat          # Interactive Facebook login launcher
├── login_x.bat                 # Interactive X (Twitter) login launcher
├── login_reddit.bat            # Interactive Reddit login launcher
├── login_linkedin.bat          # Interactive LinkedIn login launcher
├── login_discord.bat           # Interactive Discord login launcher
├── test_facebook.bat           # Facebook dry-run test
├── test_x.bat                  # X dry-run test
├── test_reddit.bat             # Reddit dry-run test
├── test_linkedin.bat           # LinkedIn dry-run test
├── test_discord.bat            # Discord candidate scraper test
├── open_discord_directory.bat  # Opens interactive Discord directory in browser
├── start_dashboard.bat         # Launches Dashboard and opens browser at http://localhost:8080
└── start_all.bat               # Starts all engines concurrently with live telemetry
```

---

## 3. Targeted Keywords & Audience Alignment

### Facebook Engine
* **Focus:** Tech interview preparation, LeetCode problem solving, behavioral interview tips (STAR method), resume audits, tech layoffs, and job hunt endurance.
* **Positive Keywords:** `interview preparation, coding interview, leetcode, system design interview, behavioral interview, job search tech, software engineer hiring, tech interview tips, mock interview, resume review, career switch tech, tech recruiter, job offer negotiation, FAANG interview, data structures and algorithms, frontend interview, backend interview, job interview questions, star method interview, technical interview`
* **Negative Filters:** `giveaway, airdrop, dm me, whatsapp, crypto, forex, earn $500, sugar daddy, assignment help, essay writer, homework help, onlyfans, telegram link, adult, casino, bet, pump, signals`

### X (Twitter) Engine
* **Focus:** Tech Twitter discussions on software engineering loops, system design trade-offs, salary negotiation, mock interviews, and recruiter communication.
* **Positive Keywords:** `interview prep, coding interview, system design interview, leetcode, technical interview, behavioral questions, job interview tips, hiring software engineers, tech recruiter, mock interview, resume tips, job hunt tech, star method interview, junior developer job, senior engineer interview, tech interview loop`
* **Thread Density Limit:** `<= 15 replies` to bypass Twitter's "Show probable spam" quality fold and guarantee top placement.

### Reddit Engine
* **Focus:** Engaging on active software engineering, job hunt, and interview preparation threads.
* **Target Subreddits:** `r/cscareerquestions`, `r/jobs`, `r/interviews`, `r/resumes`, `r/recruitinghell`, `r/ITCareerQuestions`, `r/careerguidance`
* **Positive Keywords:** `interview prep, coding interview, system design interview, leetcode, technical interview, behavioral interview, job search tech, software engineer hiring, tech interview tips, mock interview, resume review, career switch tech, tech recruiter, job offer negotiation, star method interview`
* **Thread Density Controls:** Filters out saturated threads (`<= 40 comments`) and posts with negative/spam keywords.
* **Karma & Age Gates:** Automatically inspects account health via Reddit's `.json` API with circuit breaker protections.

### LinkedIn Engine (Safeguarded)
* **Focus:** Professional software engineering loops, technical interview coaching, and behavioral STAR prep.
* **Safeguards Enforced:**
  * Ultra-safe daily cap: `<= 8 comments/day`.
  * Human pacing delay: `6 to 12 minutes` between actions.
  * Reading dwell time: `35 to 65 seconds` on the post before commenting.
  * Layoff & Sensitivity Shield: Automatically skips posts containing `layoff, laid off, firing, severance, rip, condolences, funeral, cancer, grief`.
  * Author Cooldown: Maximum 1 comment per creator every `7 days`.
  * Real Visual Chrome: Persistent profile, non-headless, zero data-center proxies.
  * Circuit Breaker: Immediate halt on identity checkpoints or verification prompts.

---

## 4. Curated 50-Message Career & Interview Pool

All four engines (Facebook, X, Reddit, and LinkedIn) utilize [`curated_comments.py`](curated_comments.py) divided into 5 core pillars (10 comments each):
1. **Technical, Coding & System Design Interviews (1-10)**
2. **Behavioral, STAR Method & Storytelling (11-20)**
3. **Reverse-Interviewing & Questions to Ask the Panel (21-30)**
4. **Mindset, Confidence & Overcoming Rejection (31-40)**
5. **Offer Evaluation & Negotiation Strategy (41-50)**

Each engine includes an **anti-repetition Jaccard/word-overlap check** against recent database history, ensuring 100% variety with zero AI token consumption. Optional dynamic LLM comments via OpenAI GPT-4o-mini can be activated by setting `USE_AI_COMMENTS=true` in `.env`.

---

## 5. Quick Start Guide

### Step 1: Install Dependencies
```powershell
pip install -r requirements.txt
playwright install chromium
```

### Step 2: One-Time Account Authentication
Run the interactive login helpers to log into each platform in a visual Chrome browser. Your session cookies and tokens will be permanently saved in `./browser_data` for hands-free automation:
* Facebook: Double-click `login_facebook.bat`
* X (Twitter): Double-click `login_x.bat`
* Reddit: Double-click `login_reddit.bat`
* LinkedIn: Double-click `login_linkedin.bat`

### Step 3: Test Dry Runs
Verify that comment generation and browser navigation operate properly without publishing live:
* `test_facebook.bat`
* `test_x.bat`
* `test_reddit.bat`
* `test_linkedin.bat`

### Step 4: Launch Automation Suite
Double-click `start_all.bat` to launch the multi-platform automation command center and web dashboard.


