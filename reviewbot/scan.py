import json
import os
import subprocess


def run_semgrep(paths, cwd=None):
    if not paths:
        return []
    packs = os.environ.get("SEMGREP_PACKS", "p/ci")
    cmd = ["semgrep", "scan", "--json", "--quiet", "--disable-version-check"]
    for pack in packs.split(","):
        cmd += ["--config", pack.strip()]
    cmd += list(paths)

    proc = subprocess.run(
        cmd, capture_output=True, text=True, cwd=cwd, encoding="utf-8", errors="replace"
    )
    if proc.returncode not in (0, 1):
        raise RuntimeError(f"semgrep exited {proc.returncode}: {proc.stderr[-2000:]}")

    data = json.loads(proc.stdout)
    findings = []
    for result in data.get("results", []):
        findings.append(
            {
                "path": result["path"].replace("\\", "/"),
                "start": result["start"]["line"],
                "end": result["end"]["line"],
                "rule": result["check_id"],
                "message": result["extra"].get("message", "").strip(),
            }
        )
    return findings


def touched_only(findings, hunks):
    added_by_path: dict[str, set[int]] = {}
    for hunk in hunks:
        added_by_path.setdefault(hunk.path, set()).update(hunk.added)

    kept = []
    for finding in findings:
        added = added_by_path.get(finding["path"])
        if added and any(n in added for n in range(finding["start"], finding["end"] + 1)):
            kept.append(finding)
    return kept
