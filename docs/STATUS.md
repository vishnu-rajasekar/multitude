# Multitude status

**Updated:** 28 October 2026, about 02:05 GMT, by Claude (Claude Code, Opus 5.5).
**Branch:** `main` in the project's own git repo (local only, nothing pushed).
**Phase:** M0 done in substance; first executable slice (MT-08) working; Release 3 pieces started.
**Deadline:** application on 31 October 2026. Scope is a convincing pilot, not a complete product.

## What exists and was checked

| Area | State | Evidence |
|---|---|---|
| Data (MT-02) | Three vacant R6 HPD lots in East New York plus 791 lots and 741 buildings around them, from MapPLUTO 26v2 and NYC building footprints. Raw files frozen with checksums. | `docs/DATA_REGISTER.md`, `data/sample/raw/sources.json`; polygon vs PLUTO area within 0 to 5.6%; CRS test against EPSG:2263 |
| Contract (MT-03) | Pydantic models are the single source; JSON Schema and TypeScript types generated; check fails on drift. | `backend/multitude/contracts.py`, `scripts/export_schema.py`, `scripts/check.sh` |
| Metrics (MT-04) | GFA by level union, geometric FAR, coverage, open ground, facade by facing, lot-line walls, checks with pass/fail/unassessed. | `backend/tests/test_metrics.py` control cases; eval E1 |
| Grammar (MT-05) | Two families (perimeter court, parallel bars) and 8 named operations with stable IDs, traces and locks. | `backend/tests/test_grammar.py`; evals E4 (100% inside lot, no overlaps, 240 random cases) and E5 (100% locks preserved, 58 pairs) |
| Solar (MT-09 part) | NOAA sun position, prism shadows, clear-sky sun hours on open ground for 21 Mar and 21 Dec, empty-site reference. | pvlib agreement max 0.013 deg altitude (E2); analytical shadow (E3); about 0.6 to 1.3 s per option |
| Strategies (MT-09 part) | 7 passive / external wall rules, each conditions, action, mechanism, calculated, missing inputs, next check. | Shown in UI; rules mostly "unassessed" where weather data is missing, by design |
| Study graph | Each study hashed on exactly the inputs it reads; reruns only what changed and says why; geometry marked stale when grammar-relevant brief fields change. | `backend/tests/test_api.py`; eval E8 5/5 |
| API + service | FastAPI over explicit commands; projects autosaved as JSON and reload as current. | `backend/tests/test_api.py` |
| Web app (MT-06/08) | React + TypeScript + MapLibre; sites, brief, design, explore/develop modes, locks, metrics, checks, sun map, strategies, trace, compare tray. | Headless Chrome run, no console errors; `docs/screens/01-04` |
| Rhino (MT-11) | Rhino 8 Python client bakes an option from the API onto named layers with mass IDs as user text. | Run in live Rhino 8: 4 closed solids in metres; `docs/screens/05-rhino-bake.jpg` |
| Rhino panel (MT-12) | C# Rhino 8 plugin: dockable panel hosting the React app; bake via `multitude://` link interception. | Loaded in live Rhino 8.15; generated and baked from inside the panel (6 masses, 31 context) |
| Harness | `scripts/check.sh` (lint, tests, contract drift, web build, evals); git pre-commit hook runs the fast checks. | Hook has already blocked two bad commits |

## Not done / known limits

- Zoning: FAR cap 2.43 is the PLUTO ResidFAR field, declared not verified. No height, setback, yard or
  City of Yes rules are encoded. No statutory floor area.
- Solar is clear-sky geometric sun only. No weather file yet, so thermal mass, Trombe wall and
  ventilation strategies stay "unassessed".
- Facade sun exposure (per elevation, with context) is not calculated yet; strategies say so.
- Party walls are not deducted from facade area; lot-line walls are reported separately.
- Court width uses the narrow side of the court's bounding rectangle; misleading for L-shaped courts.
- Rhino panel tested on macOS only; Windows (WebView2) untested.
- Printable decision sheet / export not built yet (MT-10).
- No user testing yet. No second-site transfer test (all three lots were in view when rules were written).
- Codex review not yet run (scheduled after 04:07).

## Next actions (in order)

1. Codex review of the whole repo (after 04:07), then fix findings.
2. MT-10: printable decision sheet for the selected option; README demo script.
3. Facade sun hours per elevation to ground the R1/R2/R6 strategies.
