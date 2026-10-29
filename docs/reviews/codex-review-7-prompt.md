Seventh-round review, narrow scope. Your round-6 report is docs/reviews/2026-10-29-codex-review-6.md;
Claude's response is the "Round 6" section of docs/reviews/2026-10-28-response.md. Review only
`git diff aa27b64..HEAD`. Read-only: do not modify files. Run tests if your sandbox allows.

1. For F1, F2, F3 and the fill coverage fix, say: fixed, partial or wrong, with evidence. Rerun
   your counterexamples.
2. Look for defects introduced by these changes only (study.ts install helper; the station set
   in zoning.setback_issues; the permissive coverage bound; fill._over_coverage/_fit_coverage).
3. This is the stopping round: if nothing new and serious remains, say so plainly.

Keep the report under about 800 words. Output Markdown: `## Verdicts` (table), `## New findings`
(severity, File, Problem, Evidence, Suggested fix), `## Checks run`. Plain language, no em dashes.
