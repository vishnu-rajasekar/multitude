# Multitude status

**Updated:** 28 October 2026, about 09:36 GMT, by Claude (Claude Code, Opus 5.5).
**Branch:** `main` in the project's own git repo (local only, nothing pushed).
**Deadline:** application on 31 October 2026. Scope is a convincing pilot, not a complete product.
**Phase:** Release 1 to 3 pilot slice working end to end; three Codex review rounds done and
fixed; facade sun added.

## What exists and was checked

| Area | State | Evidence |
|---|---|---|
| Data (MT-02) | Three vacant R6 HPD lots in East New York plus 791 lots and 741 buildings, MapPLUTO 26v2 and NYC building footprints. Raw files frozen with checksums. | `docs/DATA_REGISTER.md`; polygon vs PLUTO area within 0 to 5.6%; CRS test against EPSG:2263 |
| Contract (MT-03) | Pydantic models are the single source; JSON Schema and TypeScript generated; check fails on drift; brief values validated. | `contracts.py`, `scripts/export_schema.py`, `scripts/check.sh` |
| Metrics (MT-04) | GFA by level union, FAR, coverage, open ground, facade by facing, lot-line wall length, court clear width, checks with pass/fail/unassessed. | control-case tests; eval E1 |
| Grammar (MT-05) | Court and bars families, 8 operations, stable IDs, traces, locks that keep footprint, storeys, height and base. | tests; E4 (100% inside lot, no overlap, 37/37 passages open the court); E5 (100% locks kept with random floor heights) |
| Solar (MT-09, MT-15) | NOAA sun position, exact prism shadows (holes included), clear-sky sun hours on open ground and on walls by facing; whole study area as context. | pvlib agreement 0.013 deg (E2); analytical shadow (E3); facade controls from sun geometry; generate plus all studies about 0.8 s |
| Strategies (MT-09) | 7 passive / external wall rules: conditions, action, mechanism, calculated, missing, next check. | in UI and sheet; most climate rules "unassessed" without a weather file, by design |
| Study graph | Each study keyed on exactly what it reads (including heights and locks); reruns only what changed and says why; geometry stale when grammar-relevant brief fields change. | API tests; E8 5/5 |
| Repair | Exhaustive search of a declared neighbourhood keeping family and locks, ranked by volume disruption; honest "none exists" only when exhaustive. | `test_repair.py` |
| Web app (MT-08) | React + TypeScript + MapLibre: sites, brief, explore/develop, locks, repair, metrics, checks, sun map, strategies, trace, compare tray, saved-study picker, reload restores the study. | headless Chrome run, no console errors; `docs/screens/` |
| Decision sheet (MT-10) | Printable page per option with SVG plan, evidence, unknowns, sources and alternatives. | `test_sheet.py`; `docs/screens/06-decision-sheet.png` |
| Rhino (MT-11, MT-12) | Python client and C# Rhino 8 dockable panel hosting the React app; bake via `multitude://` link; holes kept; one undo record per bake. | Panel loaded in live Rhino 8.15; generate and bake from inside the panel; hole volumes verified via the Python client |
| Review | Three Codex rounds: 15, then 5 new, then 2 new findings; all reproduced and fixed. | `docs/reviews/` (reports, briefs, response) |
| Harness | `scripts/check.sh` (lint, 42 tests, contract drift, web build, 9 evals; `--ui` drives the app in headless Chrome); pre-commit hook runs the fast checks. | hook has blocked several bad commits; `--ui` added after a collapsed map passed every other check |

## Not done / known limits

- Zoning: FAR cap 2.43 is the PLUTO ResidFAR field, declared not verified. No height, setback, yard or
  City of Yes rules. No statutory floor area.
- Solar is clear-sky geometric sun only; no weather file, so thermal mass, Trombe and ventilation
  strategies stay "unassessed". Facade sun is a per-facing average, not per window.
- Shade from buildings outside the downloaded study area is not included (matters only at low sun).
- Party walls are not deducted from facade areas.
- Rhino: the rebuilt C# plugin (undo scope, document targeting, holes) builds but has not been run
  live, because the loaded Rhino process still holds the old plugin and closing it was not allowed.
  Undo of a bake not verified live. Windows (WebView2) untested.
- No automated test for the web race-condition fix; checked by reading and one browser run.
- No user testing. No transfer test on an unseen site.

## Next actions

1. Restart Rhino (user) and rerun the panel test with the new plugin; check undo by hand.
2. Portfolio case study draft (conflict, rules, model, alternatives, validation, limits).
3. One or two designers try the demo task (`docs/DEMO.md`); record feedback.
4. Optional: NYC weather file (EPW) to move thermal mass / ventilation rules off "unassessed".
