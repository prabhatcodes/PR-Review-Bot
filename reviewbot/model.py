import os
import sys
from typing import Literal

from google import genai
from google.genai import types
from pydantic import BaseModel, ValidationError

MODEL = "gemini-3.6-flash"

# Rough character budget for the diff portion of the prompt; large enough for
# almost any PR, small enough to stay clear of the model's context window.
PROMPT_BUDGET = 300_000

INSTRUCTIONS = (
    "Review this pull request diff for logic problems: wrong conditionals, "
    "off-by-one errors, swallowed exceptions, missing edge cases, incorrect "
    "error handling, race conditions, misused APIs. Skip style, formatting, "
    "naming, and anything a linter would catch.\n\n"
    "Static analysis findings on the changed lines are listed after the diff. "
    "They are already reported elsewhere - do not repeat them, but use them as "
    "context if they point at a deeper problem.\n\n"
    "For each finding give the file path, the line number in the new version "
    "of the file, a severity (info, suggestion, or concern), and a short "
    "comment saying what is wrong and why it matters. Write the comment the "
    "way a terse human reviewer would. If the diff has no logic problems, "
    "return an empty findings list."
)


class Finding(BaseModel):
    file: str
    line: int
    severity: Literal["info", "suggestion", "concern"]
    comment: str


class Review(BaseModel):
    findings: list[Finding]


def select_hunks(hunks, budget=PROMPT_BUDGET):
    if sum(len(h.render()) for h in hunks) <= budget:
        return list(hunks), False

    kept, used = [], 0
    for hunk in sorted(hunks, key=lambda h: h.line_count, reverse=True):
        size = len(hunk.render())
        if used + size > budget:
            continue
        kept.append(hunk)
        used += size
    kept.sort(key=lambda h: (h.path, h.new_start))
    return kept, True


def build_prompt(hunks, semgrep_findings, truncated):
    parts = [INSTRUCTIONS, "", "## Diff"]
    for hunk in hunks:
        parts.append(f"\n### {hunk.path}")
        parts.append(hunk.render())
    if truncated:
        parts.append("\n(The full diff did not fit; only the largest hunks are shown.)")

    parts.append("\n## Static analysis findings")
    if semgrep_findings:
        for f in semgrep_findings:
            parts.append(f"- {f['path']}:{f['start']} {f['rule']}: {f['message']}")
    else:
        parts.append("(none)")
    return "\n".join(parts)


def request_review(prompt) -> Review | None:
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=Review,
        temperature=0.2,
    )

    last_error = None
    for _ in range(2):
        response = client.models.generate_content(
            model=MODEL, contents=prompt, config=config
        )
        try:
            return Review.model_validate_json(response.text or "")
        except ValidationError as err:
            last_error = err

    print(f"response failed schema validation twice, giving up: {last_error}", file=sys.stderr)
    return None
