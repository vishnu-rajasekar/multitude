Fourth-round review of the Multitude repository, as an independent senior reviewer (computational
design, zoning, geometry, building physics screening, full-stack). Claude Code wrote this code on
28 Oct 2026 after the user agreed a new plan. Review `git diff 3a9f54c..HEAD` (the earlier code was
reviewed in rounds 1 to 3). Read docs/STATUS.md, docs/DECISIONS.md (D11 to D14) and
docs/DATA_REGISTER.md first. Read-only: do not modify files. Run `uv run pytest -q` and
`uv run python evals/run_evals.py` if your sandbox allows.

Look hardest for real defects, not style:
1. Zoning (backend/multitude/zoning.py, tests/test_zoning.py). Compare against the Zoning
   Resolution text as amended 5 Dec 2024 (sections 23-22, 23-342, 23-362, 23-432, 23-433) if you
   can read it. Are the R6/R7 values, the wide-street 100 ft split, the per-edge setbacks, rear
   yards (interior lots only, 20 ft up to 75 ft, 30 ft above) and coverage applied correctly?
   Is street detection from lot polygons fooled by shapes like L-lots, through lots or lots
   facing parks? Is anything presented as more certain than it is?
2. Envelope and metric checks (metrics.py envelope_check, overlap_area, level_unions): any case
   where a mass outside the envelope passes, or a valid one fails? The floor area and overlap
   fixes for stacked masses: are they right, and did they break anything for grammar options?
3. Verbs (verbs.py, tests/test_verbs.py): wrong geometry, overlaps created, ids colliding,
   locked masses changed, sentences that misdescribe what happened.
4. Manual options and the study graph (service.manual_option, apply_verb, graph.py with the new
   structure study and climate hashing): anything left "current" when its inputs changed? Can a
   hand edit or verb produce an option id collision that shows the wrong results?
5. Structure (structure.py) and climate (climate.py, strategies R4 to R6): wrong arithmetic,
   unit errors, misread EPW columns, rules whose wording claims more than the calculation.
6. City data (data/city.py, sites.py, api prepare endpoint): sites outside the original study
   area, coordinate frame, missing data, anything that would crash or silently mislead.
7. Web app (web/src/study.ts, pages/*, viewport/engine.ts, viewport/Viewport.tsx): request
   ordering (stale responses installing state), the viewport's undo/redo against the server,
   selection feedback loops, gumball maths (axis drag plane, scale about origin, rotate snap),
   anything that would lose a user's edit.
8. Honesty: claims in docs/STATUS.md, NOTEBOOK.md entries 31 to 37, DATA_REGISTER or UI text that
   the code does not support.

Only report findings you are confident about, with evidence (what you read or ran). Output
Markdown only: `## Summary` (3 to 5 sentences), `## Findings` (each: `### [severity:
high|medium|low] title`, `File:` path:line, `Problem:`, `Evidence:`, `Suggested fix:`; most severe
first), `## Checks run`. Plain language, no em dashes.
