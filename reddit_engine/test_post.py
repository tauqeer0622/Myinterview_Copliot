import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from reddit_engine.engine import engine


def main():
    print("=" * 60)
    print("  Reddit Copilot Engine: Discussion Commenting Test")
    print("=" * 60)

    sample_post = "Struggling with technical coding rounds. Keep getting nervous during live coding and freezing up on basic data structure questions. Any tips?"
    author = "PrepCandidate99"
    keyword = "coding interview"
    target_sub = "cscareerquestions"

    print(f"Target Subreddit: r/{target_sub}")
    print(f"Target Discussion Author: u/{author}")
    print(f"Target Keyword: {keyword}")
    print(f"Discussion Snippet: \"{sample_post}\"")
    print("\nExecuting dry run test...")

    res = engine.comment_single_discussion(
        target_subreddit=target_sub,
        post_text=sample_post,
        author=author,
        keyword=keyword,
        dry_run=True
    )
    print("\nResult:", res)


if __name__ == "__main__":
    main()
