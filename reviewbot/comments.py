import requests

API = "https://api.github.com"

# Hidden marker so reruns on the same PR update the existing comment
# instead of stacking a new one per push.
MARKER = "<!-- pr-review-bot -->"


def format_comment(review, truncated):
    findings = sorted(review.findings, key=lambda f: (f.file, f.line))
    lines = [MARKER, ""]
    plural = "s" if len(findings) != 1 else ""
    lines.append(f"{len(findings)} finding{plural} on this diff:")
    lines.append("")
    for f in findings:
        lines.append(f"- **{f.file}:{f.line}** ({f.severity}) {f.comment}")
    if truncated:
        lines.append("")
        lines.append(
            "_The diff was too large to review in full; only the largest hunks were checked._"
        )
    return "\n".join(lines)


def post_comment(repo, pr_number, body, token):
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }
    comments_url = f"{API}/repos/{repo}/issues/{pr_number}/comments"

    existing = requests.get(
        comments_url, headers=headers, params={"per_page": 100}, timeout=30
    )
    existing.raise_for_status()
    previous = next(
        (c for c in existing.json() if MARKER in (c.get("body") or "")), None
    )

    if previous:
        resp = requests.patch(
            f"{API}/repos/{repo}/issues/comments/{previous['id']}",
            headers=headers,
            json={"body": body},
            timeout=30,
        )
    else:
        resp = requests.post(comments_url, headers=headers, json={"body": body}, timeout=30)
    resp.raise_for_status()
