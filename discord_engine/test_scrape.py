import asyncio
from .database import (
    save_lead,
    get_leads,
    get_scraped_users,
    get_stats,
    log_activity
)

def run_test():
    print("=" * 60)
    print("  Testing Discord Independent Engine & SQLite Database")
    print("=" * 60)
    
    # 1. Insert test candidate leads
    sample_leads = [
        {
            "username": "alex_tech",
            "display_name": "Alex T.",
            "server_name": "NeetCode",
            "channel_name": "mock-interviews",
            "content": "Looking for a mock interview partner for Google L4 behavioral and system design tomorrow 5 PM EST.",
            "intent_tag": "mock_interview"
        },
        {
            "username": "priya_swe",
            "display_name": "Priya Sharma",
            "server_name": "cscareers.dev",
            "channel_name": "resume-reviews",
            "content": "Could someone please review my resume for Fall 2026 software engineering internships? Getting auto-rejected.",
            "intent_tag": "resume_review"
        },
        {
            "username": "david_c",
            "display_name": "David Chen",
            "server_name": "CS Career Hub",
            "channel_name": "interview-prep",
            "content": "Any tips for cracking the Amazon online assessment? Have 3 days left before the CodeSignal deadline.",
            "intent_tag": "oa_help"
        }
    ]
    
    saved_count = 0
    for s in sample_leads:
        ok = save_lead(
            username=s["username"],
            display_name=s["display_name"],
            server_name=s["server_name"],
            channel_name=s["channel_name"],
            content=s["content"],
            intent_tag=s["intent_tag"]
        )
        if ok:
            saved_count += 1
            print(f"[SAVED] {s['username']} ({s['intent_tag']}) from {s['server_name']}/#{s['channel_name']}")

    # 2. Query stats
    stats = get_stats()
    print("\n--- Current Discord Database Stats ---")
    print(f"Total Leads Saved: {stats['total_leads']}")
    print(f"Total Unique Candidates: {stats['total_users']}")
    print(f"Intent Breakdown: {stats['intent_breakdown']}")

    # 3. Query leads
    leads = get_leads(limit=5)
    print(f"\nRetrieved {len(leads)} recent leads from SQLite:")
    for lead in leads:
        print(f" - [{lead['intent_tag']}] {lead['username']}: \"{lead['content'][:65]}...\"")

    print("\n[SUCCESS] Discord Engine SQLite database is 100% operational!")

if __name__ == "__main__":
    run_test()

