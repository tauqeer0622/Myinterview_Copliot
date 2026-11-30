import os
import sys
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.stdout.reconfigure(line_buffering=True)
sys.path.insert(0, BASE_DIR)
from linkedin_engine.browser_controller import controller

controller.ensure_active(headless=False)
page = controller.page
page.goto('https://www.linkedin.com/in/tejaswikondoju/', wait_until='domcontentloaded')
time.sleep(3.0)

# Click More
page.evaluate("""() => {
    const btn = Array.from(document.querySelectorAll('button')).find(b => (b.innerText || '').trim() === 'More' && b.getBoundingClientRect().top > 80 && b.getBoundingClientRect().left < 650);
    if (btn) btn.click();
}""")
time.sleep(1.2)

# Click Connect
page.locator('a[role="menuitem"]:has-text("Connect")').first.click()
time.sleep(2.0)

# Click a:has-text("Add a note")
add_note_anchor = page.locator('a:has-text("Add a note"), button:has-text("Add a note")').first
print("Add a note visible:", add_note_anchor.is_visible(), flush=True)
add_note_anchor.click()
time.sleep(2.0)

screenshot_path = os.path.join(BASE_DIR, "scratch_textarea_visible.png")
page.screenshot(path=screenshot_path)
print(f"Saved {screenshot_path}", flush=True)

# Inspect textarea and send button
form_info = page.evaluate("""() => {
    const ta = document.querySelector('textarea');
    const all = Array.from(document.querySelectorAll('button, a'));
    const sendBtns = all.filter(el => (el.innerText || '').trim().includes('Send')).map(el => ({
        tag: el.tagName,
        text: (el.innerText || '').trim(),
        aria: el.getAttribute('aria-label'),
        className: el.className
    }));
    return {
        textarea_found: !!ta,
        textarea_tag: ta ? ta.tagName : null,
        textarea_id: ta ? ta.id : null,
        textarea_name: ta ? ta.name : null,
        send_buttons: sendBtns
    };
}""")
import json
print(json.dumps(form_info, indent=2), flush=True)
controller.stop()

