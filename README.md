# Multitude

A feasibility and design tool for housing in New York: pick a vacant lot anywhere in the city,
see what the zoning allows, set a brief, shape options in a Rhino-like 3D viewport or with spatial
verbs, and study each option for zoning, sun, climate, facade and structure. Every number says
what kind of number it is and where it came from, unknowns stay unknown, and changing an input
reruns exactly the studies that depend on it. Pilot for a portfolio application (October 2026).

Start with `START_HERE.md`, `AGENTS.md` and `docs/STATUS.md`. For a guided walkthrough see
`docs/DEMO.md`; the overview chart is at `/workflow.html`; the case study is `docs/CASE_STUDY.md`.
The build log, written for learning, is `NOTEBOOK.md`.

## The six pages

1. **Site**: dark citywide map of 585 vacant R6/R7 lots; filter, search, pick.
2. **Rules**: FAR, heights, setbacks, rear yard, coverage from the Zoning Resolution (City of Yes,
   Dec 2024), with section numbers and a 3D envelope.
3. **Brief**: target floor area under the zoning maximum, programme values.
4. **Design**: Rhino-style viewport (four views, gumball, grid and object snaps, a command line with prompts), ten spatial verbs, a history of edits that rebuilds keep
   from Operative Design, recipes (fill the envelope, court, bars), explore and repair.
5. **Evaluate**: climate (NREL TMY3 weather file), facade sun and strategies, structure screen.
6. **Decide**: comparison, decision sheet, .3dm and .glb export, bake into Rhino.

## Run

Needs Python 3.12+ with [uv](https://docs.astral.sh/uv/), Node 22 with pnpm.

```sh
uv sync                                  # Python deps
(cd web && pnpm install && pnpm build)   # web app
uv run uvicorn multitude.api:app --port 8000
# open http://127.0.0.1:8000
```

Development with hot reload: run the API as above and `cd web && pnpm dev` (Vite proxies `/api`).
The site map loads basemap tiles from OpenFreeMap, so it needs an internet connection; the first
pick of a lot downloads its surroundings from NYC Open Data.

## Check

```sh
scripts/check.sh          # lint, tests, contract drift, web build, evals
scripts/check.sh --fast   # what the pre-commit hook runs
scripts/check.sh --ui     # everything, plus walk all six pages in headless Chrome (needs Chrome):
                          # draws a mass, runs a verb and undo, fills the envelope, exports and
                          # reads back the .3dm, reloads, and fails on any console error
uv run python evals/run_evals.py   # evals only; report in evals/report.md
```

Install the pre-commit hook once: `ln -sf ../../scripts/pre-commit .git/hooks/pre-commit`.

## Rhino

- Dockable panel (C#, Rhino 8): `rhino/MultitudePanel/`, see its README. It hosts the same app and
  bakes options as solids on named layers.
- Python client: start the API, then run `rhino/multitude_rhino.py` in the ScriptEditor.
- Without Rhino: download the .3dm from the Decide page.

## Layout

```
backend/multitude/   contracts, data adapters (nyc, city), zoning, grammar and fill recipes,
                     verbs, metrics, solar, facade sun, climate, structure, strategies,
                     study graph, service commands, HTTP API
backend/tests/       control cases with hand-worked answers, regression tests, API tests
evals/               measured quality, history in evals/history.jsonl
web/                 React + TypeScript app: pages, MapLibre maps, three.js viewport, workflow chart
rhino/               Rhino clients
data/                frozen NYC sample, citywide candidates, weather file (each with sources)
docs/                handoff, status, tasks, decisions, data register, reviews, demo, screenshots
```

## Data

NYC DCP MapPLUTO 26v2 and NYC building footprints (NYC Open Data, DCP ArcGIS service); NREL TMY3
weather for JFK (U.S. DOE EnergyPlus library); OpenFreeMap tiles (OpenStreetMap data); the NYC
Zoning Resolution text. Free public data; see `docs/DATA_REGISTER.md` for exact sources, retrieval
times, checksums and limits.
