# Multitude

A small feasibility and design tool: from a real NYC lot and a residential brief to authored massing
options, with geometry metrics, a sun study and passive/external-wall strategy prompts. Every number
says what kind of number it is, unknowns stay unknown, and changing an input marks exactly the
affected studies stale. Pilot for a portfolio application (October 2026).

Start with `START_HERE.md`, `AGENTS.md` and `docs/STATUS.md`. For a guided walkthrough see `docs/DEMO.md`. The build log, written for learning,
is `NOTEBOOK.md`.

## Run

Needs Python 3.12+ with [uv](https://docs.astral.sh/uv/), Node 22 with pnpm.

```sh
uv sync                                  # Python deps
(cd web && pnpm install && pnpm build)   # web app
uv run uvicorn multitude.api:app --port 8000
# open http://127.0.0.1:8000
```

Development with hot reload: run the API as above and `cd web && pnpm dev` (Vite proxies `/api`).

## Check

```sh
scripts/check.sh          # lint, tests, contract drift, web build, evals
scripts/check.sh --fast   # what the pre-commit hook runs
scripts/check.sh --ui     # everything, plus drive the built app in headless Chrome (needs Chrome)
uv run python evals/run_evals.py   # evals only; report in evals/report.md
```

Install the pre-commit hook once: `ln -sf ../../scripts/pre-commit .git/hooks/pre-commit`.

## Rhino

- Python client (Rhino 8): start the API, then run `rhino/multitude_rhino.py` in the ScriptEditor.
  It bakes the selected option as extrusions on `Multitude::` layers.
- Dockable panel (C#): in progress, see `docs/TASKS.md` MT-12.

## Layout

```
backend/multitude/   contracts, data adapter, grammar, metrics, solar, strategies, study graph,
                     service commands, HTTP API
backend/tests/       control cases and end-to-end API tests
evals/               measured quality, history in evals/history.jsonl
web/                 React + TypeScript + MapLibre app; types generated from the contract
rhino/               Rhino clients
data/sample/         frozen raw NYC data and the processed study area
docs/                handoff, status, tasks, decisions, data register, screenshots
```

## Data

NYC Department of City Planning MapPLUTO 26v2 and NYC building footprints, via NYC Open Data and
DCP's public ArcGIS service. Free public data; see `docs/DATA_REGISTER.md` for exact sources,
retrieval times and limits.
