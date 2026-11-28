import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from facebook_engine.engine import engine


def main():
    print("=" * 60)
    print("  Facebook Copilot Engine: Discussion Commenting Test")
    print("=" * 60)

    sample_post = "Anyone else feeling burnt out from technical interview prep? Did 50 leetcode problems and still stumbled on a basic tree traversal today."
    author = "DevCandidate"
    keyword = "interview preparation"

    print(f"Target Discussion Author: {author}")
    print(f"Target Keyword: {keyword}")
    print(f"Discussion Snippet: \"{sample_post}\"")
    print("\nExecuting dry run test...")

    res = engine.comment_single_discussion(
        target_group="feed",
        post_text=sample_post,
        author=author,
        keyword=keyword,
        dry_run=True
    )
    print("\nResult:", res)


if __name__ == "__main__":
    main()

