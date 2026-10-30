Eleventh-round review, very narrow. Read-only: do not modify files. Your round-10 report is
docs/reviews/2026-10-30-codex-review-10.md; my response is the "Round 10" section at the end of
docs/reviews/2026-10-28-response.md. Review only the diff from the commit whose message starts
"Review round 9" to HEAD.

1. Rerun your three counterexamples: the delayed studies answer, A to B and back to A, and the refused
   wall push. Fixed, partial or not fixed.
2. Check the fixes for new defects: can briefRev make studies retry forever or never run? Can a
   stale `openSession` in a callback made before a project finished opening drop work that should run,
   in particular the first edits and studies after opening? Can `subWaiting` stick, leaving a face with
   no arrow?

Report a verdict per item, then any new findings ranked, with file:line and how you confirmed them. Say
plainly if something is reasoned but not run. If nothing new and serious is found, say so: that ends
the loop. No style notes.
