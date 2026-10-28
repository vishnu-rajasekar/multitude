## Verdict per finding

Reviewed through commit `839fb4f`. Most fixes are correct, but findings 5, 9 and 11 remain partial.

| # | Verdict | Note |
|---|---|---|
| 1 | Correct and complete | `grammar.geometry_hash` now includes physical height and base. The height-change regression passed using in-memory storage. |
| 2 | Correct and complete | The cutter now crosses the wing. The four-side square regression and E4 passed, including its applied-passage checks. |
| 3 | Correct and complete | Locked masses retain stored footprints, storeys, height and base. The conflict is reported and lock validation compares these fields. A downstream facade defect remains, described below. |
| 4 | Correct and complete | The metrics key now includes lock requirements and relevant parent geometry. The missing-lock regression passed using in-memory storage. |
| 5 | Partial | Final geometry receives a court-width check, but the closing operation can erase a valid court. See new finding below. |
| 6 | Correct and complete | Missing depth thresholds return `unassessed`; brief validation rejects zero denominators and invalid physical dimensions. Relevant regressions passed. |
| 7 | Correct and complete | The fixed radius is removed. All supplied context reaches the per-building reach filter. The distant-wall regression passed. |
| 8 | Correct and complete | The baseline key includes context, site geometry, location, sampling settings and adapter version. The changed-context regression passed. |
| 9 | Partial | Option responses have project guards, but `newProject` and `openProject` still install responses unconditionally (`App.tsx:60–76`). Start A, then B, and finish A last: A can replace B. With project creation, the selected site can remain B while the project belongs to A. |
| 10 | Correct and complete | Exploration picks explicitly call `generate(p, 'explore')`, avoiding the captured development mode. Verified by code inspection. |
| 11 | Partial | URL restoration loads the saved brief, comparisons and `p.selected`. However, `openOption` only changes React state (`App.tsx:116`); its GET request does not persist selection. Opening A from comparisons after generating B, then reloading, restores B. |
| 12 | Correct and complete | Both clients begin the undo record before creating layers or deleting objects, and close it in `finally`. Verified by inspection; live undo remains unverified. |
| 13 | Correct and complete | The destination serial is captured before fetching and resolved afterward. A closed document cancels baking. Verified by inspection; no live Rhino check. |
| 14 | Correct and complete | Both clients now construct holed planar faces and extrude them. Verified by inspection; I did not independently repeat the reported Rhino volume checks. |
| 15 | Correct and complete | Lot-line area uses segment intersection length within the stated tolerance. The partial-contact regression passed. |

The response document overclaims in three places:

- “Every async result” is guarded is false for project creation and loading.
- Restoring the “selected option” is incomplete when selection changed through the comparison tray.
- The opening claim that every finding has a regression test is broader than the listed evidence. Several entries rely on inspection or manual checks. The table’s explicit Rhino testing limits are appropriately stated.

The reported solar agreement should remain limited to the cases compared. It does not establish equivalence for footprints containing holes.

## New findings

### [severity: medium] Court measurement erases valid narrow courts

**File:** `backend/multitude/metrics.py:172`

**Problem:** Expanding the footprint by 6 m fills courts up to 12 m wide. Shrinking afterward cannot recreate the lost hole. This produces false failures, including at the default minimum width.

**Evidence:** On a 32 × 32 m site with 10 m wings, generation produces a 12 × 12 m court. Metrics returned `court_area=None` and `court_width: fail`. A 14 m court passed.

**Suggested fix:** Preserve existing court holes and close passage openings separately. Add controls at, below and above the 12 m threshold, with and without passages.

### [severity: medium] Vectorised shadows omit shade cast into footprint holes

**File:** `backend/multitude/solar.py:151`

**Problem:** Non-convex shadows include the original footprint and swept exterior edges. Interior edges are omitted, so courtyard walls can fail to cast shadows into their own voids.

**Evidence:** For a 20 × 20 m footprint with a central 10 × 10 m hole, height 1 m, azimuth 270° and altitude 45°, point `(5.5, 10)` is shaded. The scalar `shadow` function confirms this, but `sun_hours` awarded the full 0.25 h timestep.

**Suggested fix:** Sweep interior rings as well as exterior rings, or use another exact decomposition. Add holed-footprint controls against the scalar path.

### [severity: medium] Locked geometry receives changing facade quantities

**File:** `backend/multitude/metrics.py:119`

**Problem:** Facade calculations still multiply storey outlines by the current brief’s floor height. Locked masses now retain their original physical height, so geometry and reported facade area can disagree.

**Evidence:** Locking all four wings of a 60 m square preserved every mass at 12 m. Changing the brief’s floor height from 3 m to 4 m increased reported total facade area from 4,800 m² to 6,400 m².

**Suggested fix:** Calculate exposed walls from stored physical elevations. Until mixed floor heights are supported, report affected quantities as unassessed rather than using the brief’s height.

### [severity: medium] Repair reports zero disruption for substantial height changes

**File:** `backend/multitude/service.py:390`

**Problem:** Disruption compares footprint unions by storey index, ignoring physical elevations. It is described as built-volume disruption.

**Evidence:** On Elton, after changing floor height from 3 m to 4 m, repair returned a candidate with `disruption=0.0` and `changes=[]`. Rebuilding it raised all four masses from 12 m to 16 m.

**Suggested fix:** Compare geometry across physical elevation intervals and normalise by original volume, or explicitly describe this as a floor-area measure and report height changes separately.

This calculation predates the reviewed diff, but is an additional defect in the requested repair review area.

### [severity: medium] Decision sheets conceal study execution errors

**Files:** `backend/multitude/sheet.py:34`; `web/src/sheet.tsx:146`

**Problem:** Alternative summaries report failed checks without execution states or freshness. The sheet displays freshness but never renders study errors. An errored study can therefore appear current, with “none” under failures.

**Evidence:** Replacing a metrics run with an error run while retaining its input hash produced `metrics: current` and `fails=[]`. The payload contained the error, but the sheet’s rendering code does not display it.

**Suggested fix:** Display execution state and error details separately from freshness. Include missing, stale and errored states in alternative summaries.

## Checks run

- Read the required project records, original findings, response, diff, affected implementation, tests and evals.
- Both permitted `uv` commands failed because the sandbox denied access to the uv cache.
- Direct pytest with bytecode, cache writing and file capture disabled: **25 passed; 7 setup errors** because temporary storage was unavailable.
- Ran those seven test functions with in-memory file storage: **7 passed**. Actual disk persistence was not verified.
- Ran all nine eval functions with project saving and report/history writes disabled: **9 passed**.
- Compared vectorised shadows against the scalar implementation for **60,000 convex/simple-concave point-step cases: no mismatches**. The separate holed-footprint control failed as described above.
- Ran targeted controls for narrow courts, locked facade quantities, repair height changes and sheet error reporting.
- No browser interaction, web build or live Rhino checks.
- Modified no files. HEAD advanced during review; the later commits added documentation, which I also inspected.