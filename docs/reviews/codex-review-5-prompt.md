Fifth-round review, narrow scope. Your round-4 report is docs/reviews/2026-10-28-codex-review-4.md;
Claude's response is the "Round 4" section of docs/reviews/2026-10-28-response.md. Review only
`git diff d64f81a..HEAD`. Read-only: do not modify files. Run tests if your sandbox allows.

1. For each of the 22 round-4 findings, say: fixed, partial or wrong, with evidence (rerun your
   counterexamples where you can).
2. Look for defects introduced by these changes, especially: zoning.setback_issues and the
   corner-portion coverage; the "complete" flag and the envelope verdict; solar sun_hours with
   (footprint, top, base) blockers; geometry.to_rings canonical start (anything that relied on
   the old ring order, e.g. lock checks across saved projects); the viewport undo signature in
   engine.ts; study.ts applyBrief ticket logic.
3. Also review the two additions since: backend/multitude/fill.py (fill the envelope to a target:
   can it exceed the zoning maximum, break the envelope or coverage, or misreport its trimming?)
   and the plan depth change in geometry.mass_depth; web/src/viewport/export.ts (.3dm and .glb:
   units, orientation, holes, layers).
4. Check the response table and NOTEBOOK entries 38 to 40 for overclaims.
5. Only report findings you are confident about. If nothing new and serious remains, say so.

Output Markdown: `## Verdicts` (table), `## New findings` (severity, File, Problem, Evidence,
Suggested fix), `## Checks run`. Plain language, no em dashes.
