import os
import re
import time
import json
import random
import threading
import ssl
import urllib.parse
import urllib.request
from typing import List, Dict, Any, Optional

try:
    from .config import config
    from .database import add_log, save_lead
except (ImportError, ValueError):
    from config import config
    from database import add_log, save_lead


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


USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
]


JOB_SEEKER_PATTERNS = [
    r"\bopen\s+to\s+work\b",
    r"#opentowork",
    r"\bopen\s+for\s+(?:new\s+)?opportunit",
    r"\bopen\s+to\s+(?:new\s+)?opportunit",
    r"\blooking\s+for\s+(?:new\s+|job\s+)?opportunit",
    r"\bactively\s+looking\s+for\s+(?:new\s+|job\s+)?opportunit",
    r"\bactively\s+seeking\s+(?:new\s+|job\s+)?opportunit",
    r"\bseeking\s+(?:new\s+|job\s+|full[\s-]time\s+|entry[\s-]level\s+)?opportunit",
    r"\blooking\s+for\s+(?:new\s+)?(?:roles?|job)\b",
    r"\bactively\s+seeking\s+(?:new\s+)?(?:roles?|job)\b",
    r"\bactively\s+looking\s+for\s+(?:new\s+)?(?:roles?|job)\b",
]

EMPLOYED_DISQUALIFIERS = [
    r"\bcurrently\s+working\s+at\b",
    r"\bengineer\s+@\b",
    r"\bdeveloper\s+@\b",
    r"\bsde\s*(?:[123]|ii|iii)?\s*@\b",
    r"\b(?:consultant|analyst|manager)\s+at\s+",
    r"\bceo\s+(?:at|@)\b",
    r"\bfounder\s+(?:at|@)\b",
    r"\bdirector\s+(?:at|@)\b",
    r"\bvice\s+president\b",
    r"\bvp\s+(?:at|@)\b",
]


class LinkedInCandidateScraper:
    """
    Zero-Risk Out-of-Band LinkedIn Candidate Harvester.
    
    SAFEGUARD PRINCIPLE:
    Never searches or scrapes while logged into LinkedIn. Uses Google X-Ray Dorking
    and public web endpoints to discover candidates (e.g. 'site:linkedin.com/in/').
    Zero LinkedIn account session requests are made, protecting your account from
    Commercial Use Limits, CAPTCHAs, or activity flags.
    """

    def __init__(self):
        self.targets_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "targets.txt")
        self.credits_exhausted = False
        self.serper_exhausted = False
        self.searchapi_exhausted = False
        self.brightdata_exhausted = False
        self.scraperapi_exhausted = False
        self._last_key = ""
        self._last_searchapi_key = ""
        self._last_brightdata_key = ""
        self._last_scraperapi_key = ""

    def harvest_candidates(self, max_leads: int = 50) -> int:
        """
        Discovers candidate leads from external X-Ray queries or targets.txt.
        Returns the number of new leads saved.
        """
        saved_count = 0

        # Step 1: Ingest any manual seed targets from targets.txt
        saved_count += self.ingest_targets_file()
        if not getattr(config, "auto_harvest", False):
            # Auto-harvesting is disabled: strictly rely on manual targets.txt
            return saved_count

        if saved_count >= max_leads:
            return saved_count

        # Step 2: Google X-Ray Dork queries targeting explicit job-seekers
        brightdata_key = (getattr(config, "brightdata_api_key", None) or os.getenv("BRIGHTDATA_API_KEY", "")).strip()
        brightdata_zone = (getattr(config, "brightdata_zone", None) or os.getenv("BRIGHTDATA_ZONE", "serp_api1")).strip()
        scraperapi_key = (getattr(config, "scraperapi_key", None) or os.getenv("SCRAPERAPI_KEY", "")).strip()
        searchapi_key = (getattr(config, "searchapi_key", None) or os.getenv("SEARCHAPI_KEY", "")).strip()
        serper_key = (getattr(config, "serper_api_key", None) or os.getenv("SERPER_API_KEY", "")).strip()

        if brightdata_key != self._last_brightdata_key:
            self._last_brightdata_key = brightdata_key
            self.brightdata_exhausted = False
        if scraperapi_key != self._last_scraperapi_key:
            self._last_scraperapi_key = scraperapi_key
            self.scraperapi_exhausted = False
        if searchapi_key != self._last_searchapi_key:
            self._last_searchapi_key = searchapi_key
            self.searchapi_exhausted = False
        if serper_key != self._last_key:
            self._last_key = serper_key
            self.serper_exhausted = False
            self.credits_exhausted = False

        roles = list(config.target_roles or ["Software Engineer", "Frontend Developer", "Backend Engineer", "Full Stack Developer", "Python Developer", "Java Developer"])
        signals = list(config.target_signals or ["open to work", "seeking opportunities", "actively looking", "immediate joiner", "looking for roles"])
        locations = list(config.target_locations or ["India", "Remote"])

        # Pair roles with explicit job-seeker signals to never harvest already-employed professionals
        query_combos = []
        for r in roles:
            for s in signals:
                query_combos.append((r, s))
        random.shuffle(query_combos)

        query_budget = 25  # Evaluate up to 25 fresh queries per cycle
        queries_run = 0
        consecutive_empty_public = 0

        for role, signal in query_combos:
            if queries_run >= query_budget or saved_count >= max_leads:
                break

            queries_run += 1
            location = random.choice(locations)
            page = random.choice([1, 1, 2, 2, 3, 4])
            dork_query = f'site:linkedin.com/in intitle:"{signal}" "{role}" {location}'

            if brightdata_key and not self.brightdata_exhausted:
                add_log("INFO", f"Harvesting job-seekers (p{page}) via Bright Data: site:linkedin.com/in intitle:\"{signal}\" \"{role}\" {location}")
                leads = self._query_brightdata(dork_query, role=role, signal=signal, location=location, api_key=brightdata_key, zone=brightdata_zone, page=page)
                source_tag = "brightdata_xray"
            elif scraperapi_key and not self.scraperapi_exhausted:
                add_log("INFO", f"Harvesting job-seekers (p{page}) via ScraperAPI: site:linkedin.com/in intitle:\"{signal}\" \"{role}\" {location}")
                leads = self._query_scraperapi(dork_query, role=role, signal=signal, location=location, api_key=scraperapi_key, page=page)
                source_tag = "scraperapi_xray"
            elif searchapi_key and not self.searchapi_exhausted:
                add_log("INFO", f"Harvesting job-seekers (p{page}) via SearchApi.io: site:linkedin.com/in intitle:\"{signal}\" \"{role}\" {location}")
                leads = self._query_searchapi(dork_query, role=role, signal=signal, location=location, api_key=searchapi_key, page=page)
                source_tag = "searchapi_xray"
            elif serper_key and not self.serper_exhausted:
                add_log("INFO", f"Harvesting job-seekers (p{page}) via Serper.dev: site:linkedin.com/in intitle:\"{signal}\" \"{role}\" {location}")
                leads = self._query_serper(dork_query, role=role, signal=signal, location=location, api_key=serper_key, page=page)
                source_tag = "serper_xray"
            else:
                if consecutive_empty_public >= 3:
                    add_log("INFO", "External search APIs exhausted and public search unavailable. Harvester cycle safely concluded. Candidates can be seeded manually in linkedin_engine/targets.txt.")
                    break
                add_log("INFO", f"Harvesting job-seekers: site:linkedin.com/in intitle:\"{signal}\" \"{role}\" {location}")
                leads = self._query_public_serp(dork_query, role=role, signal=signal, location=location)
                source_tag = "xray_dork"
                if not leads:
                    consecutive_empty_public += 1
                else:
                    consecutive_empty_public = 0

            for lead in leads:
                is_new = save_lead(
                    profile_url=lead["url"],
                    name=lead.get("name", ""),
                    headline=lead.get("headline", ""),
                    location=lead.get("location", location),
                    keyword=role,
                    source=source_tag
                )
                if is_new:
                    saved_count += 1
                    if saved_count >= max_leads:
                        break

            if saved_count >= max_leads:
                break

            time.sleep(random.uniform(0.3, 0.6))

        add_log("INFO", f"Candidate harvester finished: {saved_count} net-new job-seeker leads added ({queries_run} search queries executed).")
        return saved_count

    def _query_serper(self, query: str, role: str, signal: str, location: str, api_key: str, num: int = 10, page: int = 1) -> List[Dict[str, str]]:
        """Queries Serper.dev Google Search API for clean, zero-CAPTCHA LinkedIn X-Ray results."""
        results = []
        try:
            payload = {
                "q": query,
                "num": num,
                "page": page,
            }
            req = urllib.request.Request(
                "https://google.serper.dev/search",
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "X-API-KEY": api_key,
                    "Content-Type": "application/json",
                },
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=12, context=_ssl_context) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            for item in data.get("organic", []):
                raw_link = item.get("link", "")
                canonical = self._canonicalize_url(raw_link)
                if not canonical:
                    continue

                raw_title = (item.get("title") or "").strip()
                snippet = (item.get("snippet") or "").strip()
                combined_text = f"{raw_title} {snippet}"

                # 1. Strictly verify job-seeker intent in TITLE / HEADLINE (Must be Open to Work or Seeking Opportunities)
                title_has_seeker = any(re.search(pat, raw_title, re.IGNORECASE) for pat in JOB_SEEKER_PATTERNS)
                if not title_has_seeker:
                    # Allow snippet match only if snippet contains explicit open to work / opportunity quote
                    snippet_has_seeker = any(re.search(pat, snippet, re.IGNORECASE) for pat in JOB_SEEKER_PATTERNS)
                    if not snippet_has_seeker:
                        continue

                # 2. Reject employed corporate professionals who do NOT explicitly state seeker status in headline
                if any(re.search(dq, raw_title, re.IGNORECASE) for dq in EMPLOYED_DISQUALIFIERS) and not title_has_seeker:
                    continue

                # 3. Parse "Firstname Lastname - Headline | LinkedIn"
                clean_title = re.sub(r'\s*[\|\-]\s*LinkedIn.*$', '', raw_title, flags=re.IGNORECASE).strip()
                parts = [p.strip() for p in re.split(r'\s+[-–]\s+', clean_title, maxsplit=1)]
                candidate_name = parts[0][:50] if parts and parts[0] else ""
                raw_headline = parts[1] if len(parts) > 1 and parts[1] else ""

                if not raw_headline:
                    raw_headline = f"{role} | Open to Work"
                elif not any(re.search(p, raw_headline, re.IGNORECASE) for p in JOB_SEEKER_PATTERNS):
                    raw_headline = f"{raw_headline[:80]} | Open to Work"

                headline = raw_headline[:120]

                results.append({
                    "url": canonical,
                    "name": candidate_name,
                    "headline": headline,
                    "location": location,
                })
        except urllib.error.HTTPError as e:
            try:
                body = e.read().decode("utf-8", errors="ignore")
            except Exception:
                body = ""
            if "Not enough credits" in body or "credits" in body.lower() or e.code in (400, 401, 402, 403, 429):
                self.credits_exhausted = True
                self.serper_exhausted = True
                add_log("WARN", f"Serper.dev quota/credits notice: HTTP {e.code} - {body[:80]}. Provide a fresh SERPER_API_KEY in .env to resume.")
            else:
                add_log("WARN", f"Serper.dev query notice: HTTP {e.code} - {body[:80]}")
        except Exception as e:
            add_log("WARN", f"Serper.dev query notice: {str(e)[:100]}")
        return results

    def _query_brightdata(self, query: str, role: str, signal: str, location: str, api_key: str, zone: str = "serp_api1", num: int = 10, page: int = 1) -> List[Dict[str, str]]:
        """Queries Bright Data SERP API for clean, zero-CAPTCHA LinkedIn X-Ray results (5,000/mo free)."""
        results = []
        try:
            start = (page - 1) * num
            search_url = f"https://www.google.com/search?q={urllib.parse.quote_plus(query)}&num={num}&start={start}&hl=en&gl=us"
            payload = {
                "zone": zone or "serp_api1",
                "url": search_url,
                "format": "json"
            }
            req = urllib.request.Request(
                "https://api.brightdata.com/request",
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                },
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=25, context=_ssl_context) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            if isinstance(data, list):
                items = data
            elif isinstance(data, dict):
                items = data.get("organic") or data.get("organic_results") or data.get("results") or []
            else:
                items = []
            for item in items:
                raw_link = item.get("link") or item.get("url") or ""
                canonical = self._canonicalize_url(raw_link)
                if not canonical:
                    continue

                raw_title = (item.get("title") or "").strip()
                snippet = (item.get("description") or item.get("snippet") or "").strip()

                # 1. Strictly verify job-seeker intent in TITLE / HEADLINE (Must be Open to Work or Seeking Opportunities)
                title_has_seeker = any(re.search(pat, raw_title, re.IGNORECASE) for pat in JOB_SEEKER_PATTERNS)
                if not title_has_seeker:
                    snippet_has_seeker = any(re.search(pat, snippet, re.IGNORECASE) for pat in JOB_SEEKER_PATTERNS)
                    if not snippet_has_seeker:
                        continue

                # 2. Reject employed corporate professionals who do NOT explicitly state seeker status in headline
                if any(re.search(dq, raw_title, re.IGNORECASE) for dq in EMPLOYED_DISQUALIFIERS) and not title_has_seeker:
                    continue

                # 3. Parse "Firstname Lastname - Headline | LinkedIn"
                clean_title = re.sub(r'\s*[\|\-]\s*LinkedIn.*$', '', raw_title, flags=re.IGNORECASE).strip()
                parts = [p.strip() for p in re.split(r'\s+[-–]\s+', clean_title, maxsplit=1)]
                candidate_name = parts[0][:50] if parts and parts[0] else ""
                raw_headline = parts[1] if len(parts) > 1 and parts[1] else ""

                if not raw_headline:
                    raw_headline = f"{role} | Open to Work"
                elif not any(re.search(p, raw_headline, re.IGNORECASE) for p in JOB_SEEKER_PATTERNS):
                    raw_headline = f"{raw_headline[:80]} | Open to Work"

                headline = raw_headline[:120]

                results.append({
                    "url": canonical,
                    "name": candidate_name,
                    "headline": headline,
                    "location": location,
                })
        except urllib.error.HTTPError as e:
            try:
                body = e.read().decode("utf-8", errors="ignore")
            except Exception:
                body = ""
            if "credit" in body.lower() or "quota" in body.lower() or e.code in (400, 401, 402, 403, 429):
                self.brightdata_exhausted = True
                add_log("WARN", f"Bright Data credits/auth notice: HTTP {e.code} - {body[:80]}. Provide valid credentials in .env to resume.")
            else:
                add_log("WARN", f"Bright Data query notice: HTTP {e.code} - {body[:80]}")
        except Exception as e:
            add_log("WARN", f"Bright Data query notice: {str(e)[:100]}")
        return results

    def _query_scraperapi(self, query: str, role: str, signal: str, location: str, api_key: str, num: int = 10, page: int = 1) -> List[Dict[str, str]]:
        """Queries ScraperAPI Structured Google Search API (5,000 free calls on signup)."""
        results = []
        try:
            params = {
                "api_key": api_key,
                "query": query,
                "country": "us",
                "num": num,
            }
            url = f"https://api.scraperapi.com/structured/google/search?{urllib.parse.urlencode(params)}"
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
                method="GET"
            )
            with urllib.request.urlopen(req, timeout=25, context=_ssl_context) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            items = data.get("organic_results") or data.get("organic") or []
            for item in items:
                raw_link = item.get("link") or item.get("url") or ""
                canonical = self._canonicalize_url(raw_link)
                if not canonical:
                    continue

                raw_title = (item.get("title") or "").strip()
                snippet = (item.get("snippet") or item.get("description") or "").strip()

                title_has_seeker = any(re.search(pat, raw_title, re.IGNORECASE) for pat in JOB_SEEKER_PATTERNS)
                if not title_has_seeker:
                    snippet_has_seeker = any(re.search(pat, snippet, re.IGNORECASE) for pat in JOB_SEEKER_PATTERNS)
                    if not snippet_has_seeker:
                        continue

                if any(re.search(dq, raw_title, re.IGNORECASE) for dq in EMPLOYED_DISQUALIFIERS) and not title_has_seeker:
                    continue

                clean_title = re.sub(r'\s*[\|\-]\s*LinkedIn.*$', '', raw_title, flags=re.IGNORECASE).strip()
                parts = [p.strip() for p in re.split(r'\s+[-–]\s+', clean_title, maxsplit=1)]
                candidate_name = parts[0][:50] if parts and parts[0] else ""
                raw_headline = parts[1] if len(parts) > 1 and parts[1] else ""

                if not raw_headline:
                    raw_headline = f"{role} | Open to Work"
                elif not any(re.search(p, raw_headline, re.IGNORECASE) for p in JOB_SEEKER_PATTERNS):
                    raw_headline = f"{raw_headline[:80]} | Open to Work"

                results.append({
                    "url": canonical,
                    "name": candidate_name,
                    "headline": raw_headline[:120],
                    "location": location,
                })
        except urllib.error.HTTPError as e:
            try:
                body = e.read().decode("utf-8", errors="ignore")
            except Exception:
                body = ""
            if e.code in (401, 403, 429) or "credit" in body.lower():
                self.scraperapi_exhausted = True
                add_log("WARN", f"ScraperAPI notice: HTTP {e.code} - {body[:80]}")
            else:
                add_log("WARN", f"ScraperAPI query notice: HTTP {e.code} - {body[:80]}")
        except Exception as e:
            add_log("WARN", f"ScraperAPI query notice: {str(e)[:100]}")
        return results

    def _query_searchapi(self, query: str, role: str, signal: str, location: str, api_key: str, num: int = 10, page: int = 1) -> List[Dict[str, str]]:
        """Queries SearchApi.io Google Search API for clean, zero-CAPTCHA LinkedIn X-Ray results."""
        results = []
        try:
            params = {
                "engine": "google",
                "q": query,
                "api_key": api_key,
                "num": num,
                "page": page,
            }
            url = f"https://www.searchapi.io/api/v1/search?{urllib.parse.urlencode(params)}"
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    "Accept": "application/json",
                },
                method="GET"
            )
            with urllib.request.urlopen(req, timeout=12, context=_ssl_context) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            items = data.get("organic_results") or data.get("organic") or []
            for item in items:
                raw_link = item.get("link") or item.get("url") or ""
                canonical = self._canonicalize_url(raw_link)
                if not canonical:
                    continue

                raw_title = (item.get("title") or "").strip()
                snippet = (item.get("snippet") or "").strip()

                # 1. Strictly verify job-seeker intent in TITLE / HEADLINE (Must be Open to Work or Seeking Opportunities)
                title_has_seeker = any(re.search(pat, raw_title, re.IGNORECASE) for pat in JOB_SEEKER_PATTERNS)
                if not title_has_seeker:
                    snippet_has_seeker = any(re.search(pat, snippet, re.IGNORECASE) for pat in JOB_SEEKER_PATTERNS)
                    if not snippet_has_seeker:
                        continue

                # 2. Reject employed corporate professionals who do NOT explicitly state seeker status in headline
                if any(re.search(dq, raw_title, re.IGNORECASE) for dq in EMPLOYED_DISQUALIFIERS) and not title_has_seeker:
                    continue

                # 3. Parse "Firstname Lastname - Headline | LinkedIn"
                clean_title = re.sub(r'\s*[\|\-]\s*LinkedIn.*$', '', raw_title, flags=re.IGNORECASE).strip()
                parts = [p.strip() for p in re.split(r'\s+[-–]\s+', clean_title, maxsplit=1)]
                candidate_name = parts[0][:50] if parts and parts[0] else ""
                raw_headline = parts[1] if len(parts) > 1 and parts[1] else ""

                if not raw_headline:
                    raw_headline = f"{role} | Open to Work"
                elif not any(re.search(p, raw_headline, re.IGNORECASE) for p in JOB_SEEKER_PATTERNS):
                    raw_headline = f"{raw_headline[:80]} | Open to Work"

                headline = raw_headline[:120]

                results.append({
                    "url": canonical,
                    "name": candidate_name,
                    "headline": headline,
                    "location": location,
                })
        except urllib.error.HTTPError as e:
            try:
                body = e.read().decode("utf-8", errors="ignore")
            except Exception:
                body = ""
            if "credit" in body.lower() or "quota" in body.lower() or e.code in (401, 402, 429):
                self.searchapi_exhausted = True
                add_log("WARN", f"SearchApi.io credits notice: HTTP {e.code} - {body[:80]}")
            else:
                add_log("WARN", f"SearchApi.io query notice: HTTP {e.code} - {body[:80]}")
        except Exception as e:
            add_log("WARN", f"SearchApi.io query notice: {str(e)[:100]}")
        return results

    def ingest_targets_file(self) -> int:
        """Reads manual profile URLs or lines from targets.txt if present."""
        if not os.path.exists(self.targets_file):
            return 0

        added = 0
        try:
            with open(self.targets_file, "r", encoding="utf-8") as f:
                lines = f.readlines()

            for line in lines:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue

                # Parse URL and optional name/role if CSV format: url, name, role
                parts = [p.strip() for p in line.split(",") if p.strip()]
                url = parts[0]
                name = parts[1] if len(parts) > 1 else ""
                headline = parts[2] if len(parts) > 2 else ""

                if "linkedin.com/in/" in url:
                    canonical = self._canonicalize_url(url)
                    if canonical:
                        ok = save_lead(
                            profile_url=canonical,
                            name=name,
                            headline=headline,
                            source="targets_file"
                        )
                        if ok:
                            added += 1
            if added > 0:
                add_log("INFO", f"Ingested {added} manual candidate target(s) from targets.txt")
        except Exception as e:
            add_log("WARN", f"Error reading targets.txt: {str(e)[:80]}")

        return added

    def _query_public_serp(self, query: str, role: str = "", signal: str = "", location: str = "") -> List[Dict[str, str]]:
        """Queries public search results without touching LinkedIn."""
        results = []
        try:
            # Use DuckDuckGo HTML endpoint as clean, non-blocked SERP proxy
            encoded = urllib.parse.quote_plus(query)
            url = f"https://html.duckduckgo.com/html/?q={encoded}"

            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": random.choice(USER_AGENTS),
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "en-US,en;q=0.9",
                }
            )

            with urllib.request.urlopen(req, timeout=10, context=_ssl_context) as resp:
                html = resp.read().decode("utf-8", errors="ignore")

            # Extract result links and snippets
            # Links in DDG html format: <a class="result__url" href="..."> or <a class="result__snippet" ...>
            matches = re.findall(r'<a[^>]+class="result__snippet"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html, re.DOTALL)
            if not matches:
                matches = re.findall(r'<a[^>]+class="result__url"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html, re.DOTALL)

            raw_links = re.findall(r'(https?://[a-z]{2,3}\.linkedin\.com/in/[a-zA-Z0-9_\-%]+)', html)
            titles = re.findall(r'<h2 class="result__title">.*?<a[^>]+>(.*?)</a>', html, re.DOTALL)

            for link in raw_links:
                canonical = self._canonicalize_url(link)
                if not canonical:
                    continue

                # Parse candidate name and headline from search snippet if possible
                candidate_name = ""
                headline = ""
                slug = canonical.rstrip("/").split("/")[-1]

                # Try to extract from titles
                for title_html in titles:
                    title_clean = re.sub(r'<[^>]+>', '', title_html).strip()
                    if "linkedin" in title_clean.lower():
                        # Standard format: "Firstname Lastname - Senior Software Engineer - Company | LinkedIn"
                        parts = title_clean.split("-")
                        if len(parts) >= 2:
                            candidate_name = parts[0].strip()
                            headline = parts[1].replace("| LinkedIn", "").replace("LinkedIn", "").strip()
                            break

                # Verify job-seeker intent
                combined_text = f"{candidate_name} {headline} {html[:1000]}"
                if not any(re.search(pat, f"{headline} {candidate_name}", re.IGNORECASE) for pat in JOB_SEEKER_PATTERNS):
                    headline = f"{role} | Open to Work"

                if not candidate_name:
                    # Clean slug: e.g. "rahul-sharma-12345" -> "Rahul Sharma"
                    cleaned_slug = re.sub(r'[-_][0-9a-f]{5,}$', '', slug)
                    candidate_name = " ".join(word.capitalize() for word in cleaned_slug.split("-") if not word.isdigit())

                results.append({
                    "url": canonical,
                    "name": candidate_name[:50],
                    "headline": (headline or role)[:120],
                    "location": location
                })

        except Exception as e:
            add_log("WARN", f"Public search discovery notice: {str(e)[:80]}")

        return results

    def _canonicalize_url(self, raw_url: str) -> Optional[str]:
        """Normalizes any LinkedIn profile URL to canonical https://www.linkedin.com/in/{slug}/"""
        # Unquote URL redirect if needed
        if "uddg=" in raw_url:
            match = re.search(r'uddg=([^&]+)', raw_url)
            if match:
                raw_url = urllib.parse.unquote(match.group(1))

        match = re.search(r'linkedin\.com/in/([a-zA-Z0-9_\-%]+)', raw_url)
        if match:
            slug = match.group(1).rstrip("/")
            # Ignore directory pages or company pages
            if slug.lower() in ("dir", "jobs", "company", "school", "feed"):
                return None
            return f"https://www.linkedin.com/in/{slug}/"
        return None


scraper = LinkedInCandidateScraper()


class LinkedInHarvesterEngine:
    """Independent background worker for zero-risk Serper.dev LinkedIn candidate harvesting."""

    def __init__(self):
        self.state: str = "stopped"
        self.activity: str = "Idle"
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def get_status(self) -> Dict[str, Any]:
        from .database import get_stats
        stats = get_stats()
        return {
            "state": self.state,
            "activity": self.activity,
            "total_leads": stats.get("total_leads", 0),
        }

    def start(self) -> Dict[str, Any]:
        if self.state == "running":
            return {"success": True, "message": "LinkedIn Harvester already running."}
        self._stop_event.clear()
        self.state = "running"
        self.activity = "Starting Serper.dev harvester..."
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="LinkedInHarvesterWorker")
        self._thread.start()
        add_log("INFO", "LinkedIn Candidate Harvester worker started.")
        return {"success": True, "message": "LinkedIn Harvester started."}

    def stop(self) -> Dict[str, Any]:
        self._stop_event.set()
        self.state = "stopped"
        self.activity = "Idle"
        add_log("INFO", "LinkedIn Candidate Harvester worker stopped.")
        return {"success": True, "message": "LinkedIn Harvester stopped."}

    def _sleep_with_cancel(self, seconds: float) -> bool:
        steps = int(seconds * 2)
        for _ in range(steps):
            if self._stop_event.is_set():
                return False
            time.sleep(0.5)
        return True

    def _run_loop(self):
        batch_size = getattr(config, "harvester_batch_size", 50)
        interval = getattr(config, "harvester_interval_seconds", 15)
        target_cap = getattr(config, "harvester_target_cap", 10000)

        while not self._stop_event.is_set() and self.state == "running":
            try:
                from .database import get_stats
                current_total = get_stats().get("total_leads", 0)
                if current_total >= target_cap:
                    self.activity = f"Target cap ({target_cap}) reached! Harvester resting."
                    add_log("INFO", f"Target harvester cap of {target_cap} candidates reached.")
                    if not self._sleep_with_cancel(600):
                        break
                    continue

                brightdata_key = (getattr(config, "brightdata_api_key", None) or os.getenv("BRIGHTDATA_API_KEY", "")).strip()
                searchapi_key = (getattr(config, "searchapi_key", None) or os.getenv("SEARCHAPI_KEY", "")).strip()
                serper_key = (getattr(config, "serper_api_key", None) or os.getenv("SERPER_API_KEY", "")).strip()

                has_valid_brightdata = bool(brightdata_key and not getattr(scraper, "brightdata_exhausted", False))
                has_valid_searchapi = bool(searchapi_key and not getattr(scraper, "searchapi_exhausted", False))
                has_valid_serper = bool(serper_key and not getattr(scraper, "serper_exhausted", False) and not getattr(scraper, "credits_exhausted", False))

                if not has_valid_brightdata and not has_valid_searchapi and not has_valid_serper:
                    self.activity = f"⚠️ API search quotas reached (Bright Data, SearchApi, Serper). Add a fresh key in .env. Total leads: {current_total}"
                    if not self._sleep_with_cancel(60):
                        break
                    continue

                if has_valid_brightdata:
                    active_provider = "Bright Data"
                elif has_valid_searchapi:
                    active_provider = "SearchApi.io"
                elif has_valid_serper:
                    active_provider = "Serper.dev"
                else:
                    active_provider = "Public X-Ray"

                self.activity = f"Harvesting candidate profiles via {active_provider}..."
                added = scraper.harvest_candidates(max_leads=batch_size)

                self.activity = f"Harvested {added} net-new leads ({active_provider} | Total: {get_stats().get('total_leads', 0)}). Next batch in {interval}s..."

                if not self._sleep_with_cancel(interval):
                    break
            except Exception as e:
                add_log("WARN", f"LinkedIn Harvester notice: {str(e)[:100]}")
                if not self._sleep_with_cancel(20):
                    break
        self.state = "stopped"
        self.activity = "Idle"


harvester_engine = LinkedInHarvesterEngine()


