You are reviewing the Multitude repository as an independent senior reviewer (computational design,
geometry, building physics screening, full-stack). Claude Code wrote all of it in one session.
Read AGENTS.md, docs/STATUS.md, docs/TASKS.md, docs/DATA_REGISTER.md and docs/DECISIONS.md first,
then the code. You may run read-only commands, including `uv run pytest -q` and
`uv run python evals/run_evals.py`, but do not modify files.

Look hardest for real defects, not style:
1. Geometry: backend/multitude/geometry.py (mitre_inset, facing_of, clean_outline), grammar.py
   (perimeter_court wings, open_passage, parallel_bars, clip_to_lot, apply_locks), metrics.py
   (level-union GFA, facade by facing incl. court holes, lot-line walls, court width, bar spacing).
   Are areas, orientations and IDs right? Any case where geometry leaves the lot, overlaps, or a
   lock is silently changed?
2. Solar: solar.py (NOAA sun position, shadow of prisms, sun hours, context filtering by reach).
   Any wrong sign, timezone, or a case where the reach filter drops a shadow that should count?
3. Study graph and freshness: graph.py and service.py. Does anything stay "current" when an input
   it depends on changed? Does reuse across parent/child options ever show a wrong result?
4. Repair and explore in service.py: is "No passing variant exists in this neighbourhood" only
   stated when that is true? Is the disruption measure correct?
5. API and web app (backend/multitude/api.py, web/src): wrong state handling, stale views,
   race conditions, contract drift.
6. Rhino: rhino/multitude_rhino.py and rhino/MultitudePanel/*.cs: layer clearing, unit scaling,
   threading, URL interception.
7. Honesty: any claim in docs/STATUS.md, README.md, NOTEBOOK.md or the UI text that the code or
   evidence does not support.

Output Markdown only, in this format:
## Summary (3 to 5 sentences)
## Findings
For each finding: `### [severity: high|medium|low] short title`, then `File:` path:line,
`Problem:`, `Evidence:` (what you read or ran), `Suggested fix:`. Most severe first. Only include
findings you are confident about; say "uncertain" if you are not.
## What looks solid
## Checks you ran and their results
Use plain language, no em dashes.
