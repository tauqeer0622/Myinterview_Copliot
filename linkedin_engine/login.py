import os
import sys
import time
import threading

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from linkedin_engine.browser_controller import controller
from linkedin_engine.database import add_log


def main():
    print("=" * 65)
    print("  💼 LinkedIn Interactive Login Helper")
    print("=" * 65)
    print()
    print("[*] Launching visual Google Chrome window...")

    if not controller.start(headless=False):
        print("❌ Failed to start browser. Please check Chrome/Playwright installation.")
        return

    try:
        controller.page.goto("https://www.linkedin.com/login", timeout=45000)
    except Exception as e:
        print(f"Notice: {e}")

    print()
    print("-----------------------------------------------------------------")
    print("  INSTRUCTIONS:")
    print("  1. Log into your LinkedIn account in the opened Chrome window.")
    print("  2. Complete any 2FA, SMS, or email confirmation prompts.")
    print("  3. Make sure you can see your LinkedIn feed / home page.")
    print("  4. The browser will STAY OPEN. Take as much time as you need!")
    print("  5. When you are finished, press ENTER here (or close the browser).")
    print("-----------------------------------------------------------------")
    print()

    stop_event = threading.Event()

    def wait_for_enter():
        try:
            input("\n👉 Press ENTER here once you have finished logging in: \n")
        except Exception:
            pass
        stop_event.set()

    input_thread = threading.Thread(target=wait_for_enter, daemon=True)
    input_thread.start()

    while not stop_event.is_set():
        if not controller.is_alive():
            print("\n[*] Browser window closed by user.")
            break
        time.sleep(1.0)

    is_logged = controller.is_logged_in()
    print()
    if is_logged:
        print("✅ SUCCESS: You are logged into LinkedIn!")
        print("   Your session is securely saved in linkedin_engine/browser_data.")
        add_log("INFO", "Interactive LinkedIn login session verified successfully.")
    else:
        print("⚠️ Warning: Login status could not be verified automatically.")
        print("   If you logged in, your session cookies may still be stored.")
        add_log("WARN", "Interactive LinkedIn login finished without explicit session confirmation.")

    print("\nClosing browser...")
    try:
        controller.stop()
    except Exception:
        pass
    time.sleep(0.5)
    print("[*] Done. You can now start LinkedIn Copilot automation!")


if __name__ == "__main__":
    main()

