# Multitude task ledger

Status as of 4 Nov 2026. Owner "Claude" means Claude Code in this repo. Codex is the
reviewer for now (no live channel; reviews are run with the Codex CLI and recorded in
`docs/reviews/`).

| ID | Task | Owner | Status | Evidence / notes |
|---|---|---|---|---|
| MT-01 | Workspace and foundation | Claude | done | Own git repo, layout, uv + pnpm, check script, pre-commit hook |
| MT-02 | NYC parcel/context sample | Claude | done | `docs/DATA_REGISTER.md`; 3 candidates; raw files with checksums |
| MT-03 | Shared contracts and experiment spec | Claude | done, needs review | `contracts.py`; Codex review pending |
| MT-04 | Authoritative geometric metrics | Claude | done, needs review | control-case tests, eval E1 |
| MT-05 | Reference options and smallest grammar | Claude | done, needs review | court + bars families, 8 operations, locks; evals E4, E5 |
| MT-06 | Static UI composition | Claude | done | superseded by the working app |
| MT-07 | Close M0 and re-estimate | Claude | done | see `docs/STATUS.md` |
| MT-08 | Browser-to-backend slice | Claude | done | load site, change parameter, generate, metrics, compare, autosave/reload |
| MT-09 | Solar and passive/EWS study | Claude | done | solar, facade sun, 7 rules; climate rules now read the TMY3 weather file (MT-23) |
| MT-10 | Portfolio demo and decision sheet | Claude | sheet done; demo write-up next | `/sheet.html`; `test_sheet.py` |
| MT-11 | Rhino Python client | Claude | done | verified in live Rhino 8 |
| MT-12 | Rhino dockable panel (C#, hosts the web app) | Claude | done (macOS), fixes pending live test | first build verified live; review fixes built, need Rhino restart to test |
| MT-13 | Codex review of the repo | Codex (run by Claude) | 3 rounds done, all findings fixed | `docs/reviews/` |
| MT-14 | Design repair (minimal change keeping locks) | Claude | done | `service.repair`, `test_repair.py` |
| MT-15 | Facade sun per elevation | Claude | done | `facade_sun.py`, `test_facade_sun.py`; used by strategies R1, R2, R6 |
| MT-16 | Macro workflow chart (6 pages: Site, Rules, Brief, Design, Evaluate, Decide) | Claude | done, agreed with the user | `/workflow.html`; data in `web/src/workflow/data.ts`; doubles as the progress map |
| MT-17 | Site page: dark citywide map, filters, search, pick a lot | Claude | done | 585 vacant R6/R7 lots; site packs fetched on first pick (`data/city.py`) |
| MT-18 | Rules page: zoning envelope and maximum floor area (ZR, City of Yes) | Claude | done, needs review | `zoning.py`, `test_zoning.py`; R6/R7 only; not checked by a zoning professional |
| MT-19 | Brief page: target floor area up to the maximum | Claude | done (display); recipes do not yet aim at it | `BriefPage.tsx` |
| MT-20 | Spatial verbs (Operative Design) | Claude | done, first batch | `verbs.py`, `test_verbs.py`; 10 prism verbs; palette and typed commands |
| MT-21 | Rhino-like browser viewport | Claude | done | `viewport/engine.ts`; four views, Rhino navigation, gumball, snaps, command line; hand edits become options |
| MT-22 | Use-case pages and cleaner UI | Claude | done | `App.tsx`, `study.ts`, `pages/`; `check.sh --ui` walks every page |
| MT-23 | Climate from a weather file | Claude | done | `climate.py`, NREL TMY3 JFK; R4, R5, R6 calculated |
| MT-24 | Structure screen study | Claude | done | `structure.py`, `test_structure.py`; rules of thumb, labelled |
| MT-25 | Codex review rounds 4 and 5 | Codex (run by Claude) | round 4 done and fixed; round 5 waiting for the Codex usage limit to reset | `docs/reviews/` |
| MT-26 | Recipe from the envelope, aimed at the brief's target floor area | Claude | done | `fill.py`, `test_fill.py`; fill buttons on Brief and Design |
| MT-27 | Export .3dm and .glb from the browser | Claude | done | `viewport/export.ts`; browser check reads the .3dm back with Python rhino3dm |
| MT-28 | Edits as replayable steps: rebuilding keeps verbs and hand edits | Claude | done, needs review | `edits.py`, `test_edits.py`, eval E10; decision D16 |
| MT-29 | Fast rebuild: previews, deferred studies, only changed masses redrawn | Claude | done, needs review | `service.py`, `study.ts`, eval E11; decision D17 |
| MT-30 | Rhino-style commands: prompts with options, autocomplete, repeat, typed points, object snaps by name, push a wall | Claude | done, needs review | `viewport/engine.ts`, `viewport/Viewport.tsx`; browser check |
| MT-31 | Grid snap on a construction plane lined up with the lot | Claude | done | `engine.ts`; browser check lands drags and drawn corners on the grid |
| MT-32 | Rayon-like look, folding trays, history tray | Claude | done | `index.css`, `ui.tsx`, `pages/EditList.tsx`; light and dark |
| MT-33 | Check hackathon projects for anything to borrow | Claude | done | D15: nothing reusable as code; the modifier-stack idea used |
| MT-34 | Rhino navigation: the wheel only zooms, free rotation, view keys, drag an object to move it | Claude | done, needs the user's hands | D19; `engine.ts`; browser check |
| MT-35 | Regenerate button; recipe settings preview until kept | Claude | done | D18; `study.ts`, `DesignPage.tsx`; browser check |
| MT-36 | Draw keeps the massing; model on top of any recipe | Claude | done | D18; `service.py`, `test_edits.py`; browser check |
| MT-37 | Passages and lowered sides on several elevations at once | Claude | done | `grammar.py`, `contracts.py`; old projects still load |
| MT-38 | Clean plans from bent lot lines; every Fill storey inside the envelope | Claude | done, needs review | D20; `zoning.py`, `fill.py`, `test_fill.py` |
| MT-39 | Verbs panel floats over the views, so opening it moves nothing | Claude | done | `Viewport.tsx`, `viewport.css`; browser check compares view size |
| MT-40 | Climate diagrams: sun path, wind rose, year maps, psychrometric chart | Claude | done | `climate.py`, `ClimateCharts.tsx`, `test_performance.py`; browser check |
| MT-41 | Annual daylight in seconds, checked against Radiance | Claude | done, needs review | D21; `daylight.py`, `scripts/daylight_bench.py`, eval E12 |
| MT-42 | Heating, cooling and overheating, checked against EnergyPlus | Claude | done, needs review | D21; `energy.py`, `performance.py`, `scripts/energy_bench.py`, eval E13 |
| MT-43 | Research: faster simulation; response on USD BRep | Claude | done | `docs/SIMULATION_RESEARCH.md`, D21, D22 |
| MT-44 | Case study update and demo recording for a PDF and a website | Claude | done | `docs/CASE_STUDY.md`, `scripts/record_demo.py`, `docs/demo/` |
| MT-46 | Logo for the website and the Rhino plug-in | Claude | done; panel icon needs a Rhino restart to see | `docs/brand/`, `scripts/build_logo.py`, `LogoMark` in `ui.tsx`, `Resources/multitude.ico` |
| MT-47 | v1.0.1 step 1: Rhino fidelity on existing tools (Undo inside commands, curves as objects, ExtrudeCrv, CPlane per view, Planar, Quad snap) | Claude | done, needs the user's hands | D23; `curves.py`, `test_curves.py`; browser checks `check_undo_inside_commands`, `check_curves`, `check_cplanes`; `scripts/saved_projects.py` (1,889 saved options unchanged). Vertex snap moved to step 2 (it needs solids) |
| MT-48 | v1.0.1 step 2: solids with Manifold, Rhino deformations, Booleans on any shape, Array, upright ExtrudeCrv, Vertex snap | Claude | done, needs the user's hands | D24; `solid.py`, `solid_edits.py`, `test_solid.py`; browser check `check_solids`. Face push and pull on sloped masses not done. After the user's check-in (4 Nov): Planar off by default, underlined option letters, curves in front of the grid, Puncture Align and Angle, new commands on the tool rail; browser check `check_option_letters` |
| MT-55 | The four daylight gaps (8 Nov): open sites and other windows checked (E12c), Foton measured, EN 17037 view out, sunlight and glare, demo re-recorded | Claude | done | D25 addenda; `en17037.py`, `test_en17037.py`; E12c; browser check of the EN parts |
| MT-54 | Daylight accuracy (8 Nov): light off the street where it sees the sky, neighbours' walls lit by what they face; black-ground tables; Foton read | Claude | done | D25 addendum; E12 6.7 to 3.6; `test_performance.py` street and wall tests |
| MT-53 | Evaluation reopened (8 Nov): floor heatmaps, windows and WWR, envelope systems with ABECE values, both standards, Lexington demo | Claude | done | D25; `windows.py`, `envelope.py`, `test_windows.py`, `test_envelope.py`, `test_standards.py`; evals E12, E12b, E13; browser checks for the cut, windows and facade |
| MT-49 | v1.0.1 step 3: verb definitions made of primitives; the 30 book verbs and 5 aggregations; eval E14 | Claude | planned | `docs/GRAMMAR.md` |
| MT-50 | v1.0.1 step 4: verbs as blocks (place with prompts, panel, VerbEdit with its own Undo, update all or save as new, shared library, RecordVerb) | Claude | planned | user check-in after this step |
| MT-51 | v1.0.1 step 5: grammar (derivations, lot and envelope limits, explore, refine, combine, archive); evals E15 to E18 | Claude | planned | |
| MT-52 | v1.0.1 step 6: Explore mode on the Design page; docs | Claude | planned | user check-in after this step |
| MT-45 | More room types; "check with Radiance"; shaded rooms against EnergyPlus; wind | Claude | parked (user, 3 Nov: design method first) | `docs/SIMULATION_RESEARCH.md` next steps |

## Task record template

```text
ID:
Status: unstarted | claimed | in progress | review | done | blocked
Owner:
Branch/worktree:
Goal:
Inputs and dependencies:
Files owned:
Files explicitly shared, with coordination rule:
Acceptance criteria:
Implementation notes:
Checks actually run and results:
Reviewer and findings:
Open questions / missing evidence:
Next action:
```

## Review handoff template

```text
From / to:
Task and commit/files to review:
Design or contract question:
What changed:
Evidence available:
Known limits:
Requested output:
Files the reviewer may edit:
```

Optional independent work should not create competing definitions of units, metrics or state. Agree on the contract first, then assign implementation boundaries.
