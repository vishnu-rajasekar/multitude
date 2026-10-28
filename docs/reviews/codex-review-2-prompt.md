Second-round review. You reviewed this repository earlier; your findings are in
docs/reviews/2026-10-28-codex-review.md and Claude's response is in
docs/reviews/2026-10-28-response.md. Review the changes since commit ff5ecde
(`git diff ff5ecde..HEAD`). Read-only: do not modify files. You may run `uv run pytest -q` and
`uv run python evals/run_evals.py` if your sandbox allows.

1. For each of your 15 findings, say whether the fix is correct and complete, partial, or wrong,
   with evidence (what you read or ran).
2. Look for new defects introduced by the fixes, especially in: the passage operation and court
   width measurement (grammar.py, metrics.py), the vectorised shadow code in solar.py (convex hull
   and parallelogram pieces), the graph "locks" dependency, the new repair search (service.repair),
   the decision sheet (sheet.py, web/src/sheet.tsx), and the web App.tsx project/URL handling.
3. Check that docs/reviews/2026-10-28-response.md does not overclaim.

Output Markdown: `## Verdict per finding` (table: #, verdict, note), `## New findings` (same format as
before: severity, File, Problem, Evidence, Suggested fix; only confident ones), `## Checks run`.
Plain language, no em dashes.
