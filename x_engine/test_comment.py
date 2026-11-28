import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from x_engine.comment_generator import generator
from x_engine.browser_controller import browser_controller


def main():
    print("=" * 60)
    print("  X Copilot Engine: Contextual Reply Generation Test")
    print("=" * 60)

    sample_tweet = "Have a final round system design interview with a tier-1 tech company next Monday. Any advice on how to structure the 45 minutes?"
    author = "dev_prep"
    keyword = "system design interview"

    print(f"Target Author: @{author}")
    print(f"Target Keyword: {keyword}")
    print(f"Tweet Content: \"{sample_tweet}\"\n")

    reply = generator.generate(sample_tweet, author, keyword)
    print("Generated Reply:\n", reply)

    res = browser_controller.post_reply(
        tweet_id="1234567890",
        tweet_url="https://x.com/dev_prep/status/1234567890",
        reply_text=reply,
        dry_run=True
    )
    print("\nDry Run Post Result:", res)


if __name__ == "__main__":
    main()

