"""Replay the review pipeline over merged PRs and write the findings to a CSV.

Each finding gets a row with an empty `verdict` column. Fill that column in by
hand (useful / duplicate-of-linter / not useful) after reading the output,
then run eval/score.py to get the percentages.

    GITHUB_TOKEN=... GEMINI_API_KEY=... \\
    python eval/replay_historical_prs.py owner/repo#12 owner/repo#34 --out eval/results.csv
"""

import argparse
import csv
import os
import sys
import tempfile
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reviewbot import diffs, model, scan

API = "https://api.github.com"


def gh_get(url, token, accept="application/vnd.github+json", **kwargs):
    resp = requests.get(
        url,
        headers={"Authorization": f"Bearer {token}", "Accept": accept},
        timeout=60,
        **kwargs,
    )
    resp.raise_for_status()
    return resp


def replay(repo, number, token, workdir):
    pr_url = f"{API}/repos/{repo}/pulls/{number}"
    pr = gh_get(pr_url, token).json()
    # The API serves diffs with the default 3 lines of context, not the -U15
    # the live Action uses, so replayed prompts carry slightly less context.
    diff_text = gh_get(pr_url, token, accept="application/vnd.github.diff").text

    hunks = diffs.parse_diff(diff_text)
    if not hunks:
        return [], False

    head_sha = pr["head"]["sha"]
    fetched = []
    for path in sorted({h.path for h in hunks}):
        resp = requests.get(
            f"{API}/repos/{repo}/contents/{path}",
            params={"ref": head_sha},
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github.raw",
            },
            timeout=60,
        )
        if resp.status_code != 200:
            continue
        dest = Path(workdir, path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(resp.content)
        fetched.append(path)

    findings = scan.touched_only(scan.run_semgrep(fetched, cwd=workdir), hunks)
    kept, truncated = model.select_hunks(hunks)
    review = model.request_review(model.build_prompt(kept, findings, truncated))
    return (review.findings if review else []), truncated


def parse_ref(ref):
    repo, _, num = ref.partition("#")
    if not num.isdigit() or repo.count("/") != 1:
        raise argparse.ArgumentTypeError(f"expected owner/repo#number, got {ref!r}")
    return repo, int(num)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("prs", nargs="*", type=parse_ref, metavar="owner/repo#number")
    parser.add_argument("--prs-file", help="file with one owner/repo#number per line")
    parser.add_argument("--out", default="eval/results.csv")
    args = parser.parse_args()

    refs = list(args.prs)
    if args.prs_file:
        for line in Path(args.prs_file).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                refs.append(parse_ref(line))
    if not refs:
        parser.error("no PRs given")

    token = os.environ["GITHUB_TOKEN"]
    rows = []
    for repo, number in refs:
        print(f"replaying {repo}#{number}", flush=True)
        with tempfile.TemporaryDirectory() as workdir:
            try:
                findings, truncated = replay(repo, number, token, workdir)
            except Exception as err:
                print(f"  failed: {err}", file=sys.stderr)
                continue
        note = " (truncated diff)" if truncated else ""
        print(f"  {len(findings)} findings{note}")
        for f in findings:
            rows.append(
                {
                    "repo": repo,
                    "pr": number,
                    "file": f.file,
                    "line": f.line,
                    "severity": f.severity,
                    "comment": f.comment,
                    "verdict": "",
                }
            )

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh, fieldnames=["repo", "pr", "file", "line", "severity", "comment", "verdict"]
        )
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {len(rows)} rows to {out}")


if __name__ == "__main__":
    main()
