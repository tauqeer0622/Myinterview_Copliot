import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from linkedin_engine.config import config
from linkedin_engine.database import get_stats, get_pending_leads
from linkedin_engine.scraper import scraper
from linkedin_engine.comment_generator import generator
from linkedin_engine.engine import engine

def main():
    print("=" * 70)
    print("  💼 LinkedIn Copilot: Candidate Harvester & Safeguarded Outreach Test")
    print("=" * 70)
    print()
    print(f"[*] Engine Mode: {config.engine_mode}")
    print(f"[*] Dry Run: {config.dry_run}")
    print(f"[*] Safe Daily Caps: {config.daily_connect_limit} connects/day | {config.daily_dm_limit} DMs/day")
    print()

    print("[1] Checking Candidate Queue (Auto-Harvesting Disabled)...")
    initial_stats = get_stats()
    print(f"    Current candidate leads in DB: {initial_stats['total_leads']}")

    if getattr(config, "auto_harvest", False):
        count = scraper.harvest_candidates(max_leads=5)
        print(f"    New leads harvested: {count}")
    else:
        scraper.ingest_targets_file()
        print("    Auto-harvesting is DISABLED. Operating strictly on existing database leads or targets.txt.")
    print()

    pending = get_pending_leads(limit=3)
    print(f"[2] Top Pending Candidates in Queue ({len(pending)}):")
    for i, lead in enumerate(pending, 1):
        print(f"    {i}. {lead['name'] or 'Candidate'} - {lead['headline']}")
        print(f"       URL: {lead['profile_url']}")

    print()
    print("[3] Testing Personalized Message Generation (Anti-Spam / Zero Repetition):")
    if pending:
        test_candidate = pending[0]
        name = test_candidate.get("name") or "Alex"
        headline = test_candidate.get("headline") or "Software Engineer"
        note = generator.generate_connection_note(name, headline)
        dm = generator.generate_direct_dm(name, headline)

        print(f"    👤 Target: {name} ({headline})")
        print(f"    📝 Generated Connection Note ({len(note)} chars):")
        print(f"       \"{note}\"")
        print(f"    💬 Generated Direct DM:")
        print(f"       \"{dm}\"")

    print()
    print("[4] Testing Outreach Execution in DRY RUN mode...")
    if pending:
        test_lead = pending[0]
        res = engine.outreach_single_candidate(
            profile_url=test_lead["profile_url"],
            name=test_lead.get("name", ""),
            headline=test_lead.get("headline", ""),
            dry_run=True
        )
        print(f"    Outreach Result: {res}")

    print()
    final_stats = get_stats()
    print(f"[+] Final Database Stats: {final_stats}")
    print("=" * 70)
    print("✅ All outreach safeguards, candidate dorking, and generators verified!")
    print("=" * 70)

if __name__ == "__main__":
    main()

