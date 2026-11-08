# Multitude status

**Updated:** 8 November 2026, by Claude (Claude Code, Opus 5.5).
**Branch:** `main` in the project's own git repo (local only, nothing pushed).
**Phase:** v1.0.1. On 3 and 4 Nov the user reset priorities: how a design is produced comes first;
climate and everything downstream is parked, and so is the Rhino plug-in. The plan has three layers:
Rhino-exact modelling (primitives), verbs one level above it that behave like Rhino blocks, and a
grammar that composes verbs to explore designs inside the lot and zoning envelope, without bias.
*Operative Design* (Di Mari and Yoo) is the source for the verbs. Plan and the user's decisions:
`docs/TASKS.md` MT-47 to MT-52 and `docs/DECISIONS.md` D23 onward.

## v1.0.1 progress

| Step | State | Evidence |
|---|---|---|
| 1. Rhino fidelity: Undo inside commands; curves as objects (Line, Polyline, Rectangle, Circle); ExtrudeCrv; a construction plane per view with CPlane (origin, 3Point, Elevation, Object, World, Lot, Previous); Planar toggle; Quad snap | done; needs the user's hands | `test_curves.py` (13); browser checks for Undo, curves and CPlanes; full browser check passes; every saved option rebuilds with the same id and geometry (`scripts/saved_projects.py`, 1,889 options) |
| 2. Solids (Manifold): sloped, twisted and bent masses; Twist, Bend, Taper, Shear, Array, BooleanUnion, BooleanDifference, BooleanSplit on any shape; upright ExtrudeCrv; Vertex snap; metrics by storey with exact lot and envelope checks; parked studies say "not run"; .3dm and .glb write meshes | done; needs the user's hands | D24; `test_solid.py` (18); browser check `check_solids`; saved options unchanged. Not done: face push and pull on a sloped mass |
| 3 to 6. Verb definitions, verbs as blocks, grammar, Explore mode | planned | |

Check-in after step 2 (4 Nov), the user's notes and what was done: Planar now starts off, as in
Rhino; prompt options have an underlined letter that chooses them (letter, then Enter); curves on
the grid now draw in front of it; Puncture takes Align (world, mass, CPlane) and Angle; Twist,
Bend, Taper, Shear, Array, BooleanUnion and BooleanSplit are on the tool rail, and Bend and Twist
are in the Verbs list (they run the Rhino commands until step 3 makes them book verbs). Browser
check `check_option_letters`. Still open: more of the user's hands on the modelling.

## Evaluation reopened (8 Nov, the user, after the demo)

The user found Evaluate "a gimmick" because only the massing could change its answers. Done, in
order (D25): heatmaps drawn like the user's reference image, on the floors, in ten bands; Notch
cuts the building's corner across wings; windows (four layouts, WWR per facing) with Radiance
tables per layout (E12b); the envelope (four facade systems, frames, glass; ISO 6946, 10077-1,
12631, 13788 with the user's ABECE values) feeding energy and daylight, with a section drawing;
US and European standards side by side (LM-83 and EN 17037, ASHRAE 55 and EN 16798-1); the demo
re-recorded on 1578 Lexington Avenue. Then, at the user's choice, daylight accuracy: light off the
street now counts only where the street sees the sky, and neighbours' walls are lit by what they
face. E12 went from 6.7 to 3.8 (limit 7), 2.6 on average over 191 rooms, about as close to strict
Radiance as Radiance's ordinary settings; other window layouts and open sites 1.8 to 4.2 (E12c).
EN 17037 view out, sunlight and glare per room. Foton measured on this Mac: CPU only, slower than
Radiance for the same error. Steps 3 to 6 of the verb plan wait for the user's word on
order.

## What exists and was checked

| Area | State | Evidence |
|---|---|---|
| Workflow (MT-16) | Chart of the six pages, coloured by who acts, marked by status; 27 of 30 steps working. | `/workflow.html`, `docs/screens/00-workflow.png` |
| Site (MT-17) | Dark citywide map (OpenFreeMap), 585 vacant R6/R7 lots, filters and search; first pick downloads a site pack with sources. | browser check; `data/city/` |
| Rules (MT-18) | R6/R7 limits from ZR text (FAR, base and max height, per-edge setbacks, rear yard, coverage), wide-street portions, standard or affordable track, 3D envelope, "not encoded" list. | `test_zoning.py` (8 hand-worked lots); envelope check in metrics |
| Brief (MT-19) | Target floor area slider under the zoning maximum; programme values with where they came from. | browser check |
| Design (MT-20, 21, 28-32) | Rhino-style viewport: four views, navigation, window/crossing selection, gumball (click a handle to type), command line with autocomplete, prompts and options, repeat on Enter or right-click, typed points, grid snap on a plane lined up with the lot, named object snaps, push a wall. 10 verbs ask their questions in the command line with a ghost. Every change is an edit in the History tray; rebuilding plays them again. | `test_edits.py`, `test_verbs.py`, evals E10, E11; browser check drags with the mouse |
| Evaluate (MT-23, MT-24, MT-40 to 42) | Climate board (sun path, wind rose, year maps, psychrometric chart), sun on ground, annual daylight, heating, cooling and overheating on assumed rooms in 3D, facade (wall sun by facing, 4 rules), structure (spans, depth, clear height, cores, cantilevers). | `test_climate.py`, `test_performance.py`, `test_structure.py`; evals E8, E12, E13 |
| Decide | Comparison table, decision sheet, Rhino bake, and .3dm / .glb written in the browser. | `test_sheet.py`; browser check downloads both files and reads the .3dm back with rhino3dm (metres, masses with storeys) |
| Study graph | Five studies, each keyed on exactly what it reads. | E8 6/6 (incl. structural system change reruns only structure) |
| Harness | `scripts/check.sh` (lint, version discipline, 222 tests, contract drift, web build, 13 evals; `--ui` walks all six pages with hard assertions); pre-commit hook. | hook blocked a long-line commit this session |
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
- Verbs: straight extrusions only (no skew, twist, bend, smooth taper). No kernel, on purpose (D15).
- An edit that targets a mass the recipe no longer makes is skipped and says why; it does not
  find a replacement mass. Switching family usually skips edits for that reason.
- Daylight and energy answer for one assumed room type with no blinds: early checks, not LEED, LM-83 or
  code results. Energy was compared with EnergyPlus only for rooms in open sky with no ground contact, and
  one factor was set on those same rooms. Per-room figures do not yet reward compactness. No wind model.
- Structure and climate rules are rules of thumb.
- Rhino: the rebuilt plugin (undo, document targeting, holes, bake rule, icon) is not yet tested live.
- Scale along an axis in the browser check is by typing; dragging is tested for move and push wall.
- While the sun study runs it competes with the next edit, so an edit can take up to about 650 ms
  in the browser check instead of about 200 ms.
- Trackpad input on a real Mac is untested: scroll zooms, pinch zooms, Option+scroll rotates, Shift+scroll pans. The browser check sends these events but is not a trackpad.
- No user testing beyond the author. Designers are planned as the project grows into a tool.

## Next actions

1. Retest the Rhino panel (user, later): the page inside it changed too, and the C# bake rule and panel icon have only been compiled. The same bake rule in the Python client was run in live Rhino on a hidden document.
2. Analysis next steps in `docs/SIMULATION_RESEARCH.md`: shaded rooms against EnergyPlus, room types, "check with Radiance", wind.
3. Designers try the demo task as the project grows into a tool.
