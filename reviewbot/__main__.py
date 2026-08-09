import json
import os
import sys
import traceback

from . import comments, diffs, model, scan


def run():
    with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as f:
        event = json.load(f)
    pr = event["pull_request"]
    base_sha = pr["base"]["sha"]
    number = pr["number"]
    repo = os.environ["GITHUB_REPOSITORY"]
    token = os.environ["GITHUB_TOKEN"]

    hunks = diffs.parse_diff(diffs.git_diff(base_sha))
    if not hunks:
        print("no reviewable changes in this diff")
        return

    files = sorted({h.path for h in hunks if os.path.exists(h.path)})
    findings = scan.touched_only(scan.run_semgrep(files), hunks)

    kept, truncated = model.select_hunks(hunks)
    review = model.request_review(model.build_prompt(kept, findings, truncated))
    if review is None:
        return
    if not review.findings:
        print("no findings, nothing posted")
        return

    body = comments.format_comment(review, truncated)
    comments.post_comment(repo, number, body, token)
    print(f"posted {len(review.findings)} findings to PR #{number}")


def main():
    try:
        run()
    except Exception:
        traceback.print_exc()
    # Findings are informational; the check never fails the build.
    sys.exit(0)


if __name__ == "__main__":
    main()
