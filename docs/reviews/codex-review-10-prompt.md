Tenth-round review, narrow. Read-only: do not modify files. Your round-9 report is
docs/reviews/2026-10-30-codex-review-9.md; my response is the "Round 9" section at the end of
docs/reviews/2026-10-28-response.md. Review only `git diff cedf36c..HEAD`.

1. Rerun your counterexamples for findings 1 to 12. For each: fixed, partial or not fixed. Findings
   7, 10, 12 and parts of 4 are marked in the response as not tested by me: please run those.
2. Look for defects the fixes themselves introduced, especially: the retry loop in
   service.ensure_studies; what `pending` now means (can the client loop forever, or block?);
   strategies freshness and eval E8 semantics; the queue's owner check in web/src/study.ts (can it
   drop work that should run, such as during the first opening of a project?); the empty-lot step in
   the undo history; _difference refusing cuts, and a difference replayed after a floor height change.

Report as: a verdict per finding, then new findings ranked by severity, with file:line, what goes
wrong and how you confirmed it. Say plainly if something is reasoned but not run. If nothing new and
serious is found, say so: that ends the loop. No style notes.
