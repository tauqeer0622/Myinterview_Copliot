import os
import sys
import time

sys.stdout.reconfigure(line_buffering=True)
sys.path.insert(0, 'd:/Copilot')
from linkedin_engine.browser_controller import controller

controller.ensure_active(headless=False)
page = controller.page

test_url = "https://www.linkedin.com/in/tejaswikondoju/"
print(f"Navigating to {test_url}...", flush=True)
page.goto(test_url, wait_until="domcontentloaded", timeout=35000)
time.sleep(3.0)

print("Current URL:", page.url, flush=True)
print("Page Title:", page.title(), flush=True)
page.screenshot(path="d:/Copilot/scratch_profile_load.png")
print("Saved d:/Copilot/scratch_profile_load.png", flush=True)

# Print all buttons in main
buttons = page.evaluate("""() => {
    return Array.from(document.querySelectorAll('button, a[role="button"]')).slice(0, 20).map(b => ({
        tag: b.tagName,
        text: (b.innerText || '').trim().replace(/\\n+/g, ' '),
        aria: b.getAttribute('aria-label')
    })).filter(b => b.text || b.aria);
}""")
import json
print("Buttons on page:", flush=True)
print(json.dumps(buttons, indent=2), flush=True)

controller.stop()

