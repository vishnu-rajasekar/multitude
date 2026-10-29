Eighth-round review, very narrow. Your round-7 report is docs/reviews/2026-10-29-codex-review-7.md;
Claude's response is the "Round 7" section of docs/reviews/2026-10-28-response.md. Review only
`git diff 7caf7b0..HEAD`. Read-only: do not modify files.

1. N1: rerun your serialize, migrate, freshness and refresh counterexamples for F2 and F3. Fixed,
   partial or wrong?
2. scripts/check_versions.py: can a method change in a study module still slip through with an
   unchanged version (for example a module it imports that is not listed)? Is anything listed
   wrongly?
3. This is the stopping round: if nothing new and serious remains, say so plainly.

Keep it under about 500 words. Output Markdown: `## Verdicts`, `## New findings`, `## Checks run`.
Plain language, no em dashes.
