import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from linkedin_engine.engine import engine


def main():
    print("=" * 60)
    print("  LinkedIn Copilot Engine: Discussion Commenting Test")
    print("=" * 60)

    sample_post = "Preparing for a staff software engineer interview loop next month. What are the key areas hiring managers evaluate during system design and technical leadership rounds?"
    author = "Alex Rivera"
    keyword = "system design interview"

    print(f"Target Author: {author}")
    print(f"Target Keyword: {keyword}")
    print(f"Discussion Snippet: \"{sample_post}\"")
    print("\nExecuting dry run test...")

    res = engine.comment_single_discussion(
        post_text=sample_post,
        author=author,
        keyword=keyword,
        dry_run=True
    )
    print("\nResult:", res)


if __name__ == "__main__":
    main()

