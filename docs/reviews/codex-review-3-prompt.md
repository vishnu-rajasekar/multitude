Third-round review, narrow scope. Your round-2 report is docs/reviews/2026-10-28-codex-review-2.md;
Claude's response is the "Round 2" section of docs/reviews/2026-10-28-response.md. Review only
`git diff 839fb4f..HEAD`. Read-only: do not modify files. Run tests if your sandbox allows.

1. For each round-2 item (findings 5, 9, 11 and the five new findings, plus the three overclaims),
   say: fixed, partial or wrong, with evidence.
2. Look for defects introduced by these changes, especially metrics.height_bands and
   volume_difference, the court measurement with passages, solar.sun_hours hole sweeping,
   sheet.py/sheet.tsx error display, App.tsx request tickets, and service.select.
3. Only report findings you are confident about. If nothing new and serious remains, say so
   plainly.

Output Markdown: `## Verdicts` (table), `## New findings` (severity, File, Problem, Evidence,
Suggested fix), `## Checks run`. Plain language, no em dashes.
