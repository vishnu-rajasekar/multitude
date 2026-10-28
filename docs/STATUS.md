# Multitude status

**Updated:** 28 October 2026, about 23:30 GMT (review round 4 fixed by about 23:20), by Claude (Claude Code, Opus 5.5).
**Branch:** `main` in the project's own git repo (local only, nothing pushed).
**Deadline:** application on 31 October 2026. Scope is a convincing pilot, not a complete product.
**Phase:** the user reviewed the workflow chart and agreed the plan. The app is now six pages by
use case, with citywide site search, zoning from the Zoning Resolution, a Rhino-like viewport,
spatial verbs, a weather file and a structure screen. Codex review round 4 found 22 defects; all were reproduced and fixed (see `docs/reviews/2026-10-28-response.md`).

## What exists and was checked

| Area | State | Evidence |
|---|---|---|
| Workflow (MT-16) | Chart of the six pages, coloured by who acts, marked by status; 22 of 27 steps working. | `/workflow.html`, `docs/screens/00-workflow.png` |
| Site (MT-17) | Dark citywide map (OpenFreeMap), 585 vacant R6/R7 lots, filters and search; first pick downloads a site pack with sources. | browser check; `data/city/` |
| Rules (MT-18) | R6/R7 limits from ZR text (FAR, base and max height, per-edge setbacks, rear yard, coverage), wide-street portions, standard or affordable track, 3D envelope, "not encoded" list. | `test_zoning.py` (8 hand-worked lots); envelope check in metrics |
| Brief (MT-19) | Target floor area slider under the zoning maximum; programme values with where they came from. | browser check |
| Design (MT-20, MT-21) | Rhino-like viewport (four views, navigation, window/crossing selection, gumball, snaps, command line); hand edits and 10 spatial verbs become options with every study; recipes, explore, repair, locks. | `test_manual.py`, `test_verbs.py`; browser check draws a box and runs a notch |
| Evaluate (MT-23, MT-24) | Climate (TMY3 JFK: degree days, daily range, cool nights, ventilation hours, wind; sun on ground), facade (wall sun by facing, 4 rules), structure (spans, depth, clear height, cores, cantilevers). | `test_climate.py`, `test_structure.py`; eval E8 6/6 |
| Decide | Comparison table, decision sheet, Rhino bake or download. | `test_sheet.py`; browser check |
| Study graph | Four studies, each keyed on exactly what it reads. | E8 6/6 (incl. structural system change reruns only structure) |
| Harness | `scripts/check.sh` (lint, 85 tests, contract drift, web build, 9 evals; `--ui` walks all six pages with hard assertions); pre-commit hook. | hook blocked a long-line commit this session |
| Rhino (MT-11, MT-12) | Python client; C# dockable panel hosting the app. | rebuilt plugin still needs a live retest after a Rhino restart |

## Bugs found and fixed this session

- Floor area ignored a mass's base height (lifted or stacked masses counted from the ground).
- The overlap check compared plans only, so stacked masses failed it.
- Both were found by the new verb tests; both have regression tests.

## Not done / known limits

- Zoning: R6 and R7 only; read from the text by Claude, not checked by a zoning professional.
  Uncertain data (unconfirmed frontage, street widths near 75 ft, through lots, corner-lot land
  beyond 100 ft of a street) marks the analysis incomplete: envelope passes then read
  "unassessed". All three East New York demo lots are in this last case (23-344 not encoded).
  Street widths measured from lot polygons, not the official City Map. Street wall location,
  towers, through-lot yards, overlays, special districts and MIH areas not encoded.
- The fill recipe starts from the envelope and meets the target; the court and bar recipes do
  not aim at the target (they remain for exploring and repair).
- Verbs: straight extrusions only (no skew, twist, bend, smooth taper).
- Structure and climate rules are rules of thumb; no energy, daylight or wind comfort model.
- Rhino: the rebuilt plugin (undo, document targeting, holes) is not yet tested live.
- The viewport has no automated test of mouse dragging (gumball); the browser check covers
  typed commands, selection by command and the four views.
- No user testing.

## Next actions

1. Short Codex round 5 to confirm the round 4 fixes. Brief written (`docs/reviews/codex-review-5-prompt.md`); the first attempt stopped because the Codex account hit its usage limit (resets 29 Oct about 03:04). Retry then; no credits bought.
2. Export .3dm and .glb (MT-27): written and building, buttons on Decide; NOT yet verified. Next: download in the browser check and read the .3dm back with Python rhino3dm (added as a dev dependency).
3. Restart Rhino (user) and retest the panel; check one undo per bake.
4. Case study draft for the application; designers try the demo task.
