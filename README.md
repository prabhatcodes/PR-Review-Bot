# PR Review Bot

A GitHub Action that reviews pull requests for logic issues and posts one
consolidated comment. Semgrep handles the lint-shaped findings; a
`gemini-3.6-flash` call handles the judgment-shaped ones. The check is
informational only — it never blocks a merge.

## How it works

On `pull_request` (opened, synchronize):

1. The Action checks out the PR and diffs it against the base branch with
   `git diff -U15` — 15 lines of context captures most function bodies
   without needing a language-aware parser.
2. Semgrep runs against the changed files (ruleset `p/ci` by default; set
   `SEMGREP_PACKS` to add language packs, e.g. `p/ci,p/python`). Findings are
   filtered to only the lines the diff actually touched.
3. One prompt is built from the diff hunks plus the filtered Semgrep findings,
   with a fixed instruction to comment on logic issues, not style — Semgrep
   already owns style.
4. One Gemini call per PR returns a structured list of findings, validated
   against a Pydantic schema. One retry on validation failure; if that also
   fails, nothing is posted and the failure is logged.
5. The findings are posted as a single consolidated PR comment with file:line
   references. Reruns on the same PR update the existing comment.
6. The job always exits 0.

## Setup

1. Add the workflow (`.github/workflows/pr-review.yml`), the `reviewbot/`
   package, and `requirements.txt` to the repo.
2. Add a `GEMINI_API_KEY` repo secret (an API key from Google AI Studio).
3. That's it — `GITHUB_TOKEN` is provided by the Action automatically.

## Design decisions

**One batched call per PR, not one per function.** Free-tier Gemini daily
request caps are tight enough that per-function calls would burn a day's quota
on a single large PR. Batching also gives the model the whole change instead
of functions in isolation, which produces better logic comments — it's a quota
fix and a quality improvement at the same time. If a diff is too large for the
prompt budget, the largest hunks are kept and the posted comment says the
review was partial; content is never dropped silently.

**No merge gating.** Precision isn't high enough to justify blocking merges,
so the check is assistive: it always exits 0 and no branch protection rule
references it. That call gets revisited if the measured precision (see
Evaluation) clears a bar where a false block is rarer than a caught bug.

**One consolidated comment, not inline review comments.** Inline comments
require mapping findings to the PR's diff position numbers, which is fiddly
and easy to get subtly wrong. A consolidated comment with file:line references
gets nearly all the value with far less to break.

## Evaluation

`eval/replay_historical_prs.py` runs the same pipeline (Semgrep + one batched
Gemini call) over a list of already-merged PRs and writes every finding to a
CSV with an empty `verdict` column:

```bash
GITHUB_TOKEN=... GEMINI_API_KEY=... python eval/replay_historical_prs.py --prs-file prs.txt --out eval/results.csv
```

Comment usefulness can't be scored automatically, so the verdict column is
filled in by hand — `useful`, `duplicate-of-linter`, or `not useful` — after
reading each comment against its PR. Then:

```bash
python eval/score.py eval/results.csv
```

prints the breakdown. The usefulness percentage belongs here once the labeling
pass over the target repos is done; it is deliberately not filled in before
that.

## Limitations and next steps

- **Hunk-based context, not AST-based extraction.** `-U15` context is a
  deliberate scope cut: a tree-sitter extractor that pulls full function
  boundaries per language is the named next step, not the original plan gone
  missing.
- **No inline comments.** Consolidated-only for now; mapping findings to diff
  positions for inline review comments is the second named increment.
- **No merge gating**, per the precision call above.
- The replay harness fetches diffs via the GitHub API, which serves 3 lines of
  context rather than the Action's 15, so replayed reviews see slightly less
  surrounding code than live ones.
