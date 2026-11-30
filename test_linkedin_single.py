import os
import sys
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.stdout.reconfigure(line_buffering=True)
sys.path.insert(0, BASE_DIR)
from linkedin_engine.browser_controller import controller
from linkedin_engine.database import add_log

print("=== STARTING LINKEDIN SINGLE CANDIDATE END-TO-END VERIFICATION ===", flush=True)
success = controller.ensure_active(headless=False)
if not success:
    print("FAILED to launch LinkedIn browser controller!", flush=True)
    sys.exit(1)

test_url = "https://www.linkedin.com/in/tejaswikondoju/"
candidate_name = "Tejaswi Kondoju"
headline = "Looking for opportunities | DEvops Engineer"

print(f"\n[1/3] Visiting and evaluating candidate: {candidate_name} ({test_url})", flush=True)

res = controller.outreach_to_candidate(
    profile_url=test_url,
    candidate_name=candidate_name,
    headline=headline,
    dry_run=False
)

print("\n=== OUTREACH EXECUTION RESULT ===", flush=True)
print(res, flush=True)

if res.get("success"):
    print("\n[2/3] Verifying reflection in LinkedIn Invitation Manager...", flush=True)
    try:
        controller.page.goto("https://www.linkedin.com/mynetwork/invitation-manager/sent/", timeout=35000, wait_until="domcontentloaded")
        time.sleep(5.0)

        # Inspect sent invitations list
        sent_items = controller.page.evaluate("""() => {
            const items = Array.from(document.querySelectorAll('ul.invitation-card-list li, .mn-invitation-list li, [data-view-name*="invitation"]'));
            return items.slice(0, 5).map(li => (li.innerText || '').trim().replace(/\\n+/g, ' | '));
        }""")

        print("\n[3/3] Recent Sent Invitations on LinkedIn:", flush=True)
        for idx, item in enumerate(sent_items):
            print(f"  [{idx+1}] {item[:150]}", flush=True)

        # Check if candidate name is present
        page_text = controller.page.inner_text("body").lower()
        if "tejaswi" in page_text:
            print("\n🎉 VERIFIED: 'Tejaswi Kondoju' is confirmed present in LinkedIn Sent Invitations!", flush=True)
        else:
            print("\n⚠️ Note: Name not directly matched in top 5 text snippets, check sent items above.", flush=True)

    except Exception as ex:
        print(f"Error checking invitation manager: {ex}", flush=True)

print("\n=== VERIFICATION FINISHED ===", flush=True)
time.sleep(5.0)
controller.stop()
