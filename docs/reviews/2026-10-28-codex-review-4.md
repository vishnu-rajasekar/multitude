## Summary

Reviewed `git diff 3a9f54c..HEAD` at `d64f81a`, without modifying files. The stacked floor-area and overlap fixes pass their controls, but significant defects remain in zoning checks, raised geometry, edit ordering and undo. Several normal interactions can return errors, replace the displayed edit or produce misleading results. I ran 54 tests successfully and all nine eval functions with persistence disabled; those checks do not cover the counterexamples below.

## Findings

### [severity: high] Raising an unsupported mass breaks the API response

**File:** `backend/multitude/structure.py:186`

**Problem:** An unsupported raised mass produces an infinite cantilever distance. The result is marked successfully executed, but the API cannot serialize it.

**Evidence:** Created a manual mass with `base_m=3` and no support. Its structure run returned `exec_state="ok"`. Passing `_option_view()` to the API’s JSON response class raised `ValueError: Out of range float values are not JSON compliant: inf`. The viewport’s Lift command can create this geometry.

**Suggested fix:** Represent absent support explicitly, with a failed check and a finite or null value. Verify the complete HTTP response for this case.

### [severity: high] An older brief response can replace a newer manual edit

**File:** `web/src/study.ts:147`

**Problem:** `applyBrief()` captures the displayed option and later installs it without checking the option-choice counter. The viewport remains editable while this request runs.

**Evidence:** In an isolated execution of the actual hook, started a brief update on option A, completed a manual edit producing B, then completed the older brief request. The displayed option changed from B back to A. `manualEdit()` checks `choice.current`; `applyBrief()` does not.

**Suggested fix:** Guard brief-result installation with the current project session and option revision. Refresh the currently selected option rather than the option captured before the request.

### [severity: high] Previewing another lot mixes two sites in one active study

**File:** `web/src/study.ts:89`

**Problem:** Preview replaces `site` and `zoning` while retaining the active project, brief, options and local viewport geometry.

**Evidence:** In the hook control, started project P on lot A, then previewed C. State contained project P, displayed site C and local geometry A. Navigation remains enabled because `pid` is still set. Subsequent edits still target P.

**Suggested fix:** Keep the preview lot separate from the active project site. Install project site, zoning and local geometry together when starting or opening a study.

### [severity: high] The envelope accepts buildings without the required upper setback

**File:** `backend/multitude/zoning.py:336`

**Problem:** Setbacks are cut from the lot boundary, independently of the building’s base wall. This misses the minimum setback that still applies when the base wall is recessed.

**Evidence:** A 21 m tall R6 wide-street building, recessed 10 ft from the street throughout its height, passed `envelope_check()` without any upper step. [ZR 23-433(a)](https://zr.planning.nyc.gov/article-ii/chapter-3/23-433) allows reductions for recessed base walls but retains a minimum 7 ft setback. This example has zero setback from its base wall.

**Suggested fix:** Check upper walls against the actual base-wall geometry. Treat the site envelope as an outer bound rather than sufficient evidence of setback compliance.

### [severity: high] Streets below 75 ft receive wide-street allowances

**File:** `backend/multitude/zoning.py:153`

**Problem:** Subtracting 0.5 m from the threshold turns measurement tolerance into additional development permission.

**Evidence:** A synthetic street exactly 22.5 m wide, approximately 73.82 ft, was classified as wide. A 900 m² R6 lot consequently received 2,700 m² capacity instead of 1,980 m². The general threshold is 75 ft. [ZR 12-10](https://zr.planning.nyc.gov/article-i/chapter-2/12-10)

**Suggested fix:** Apply the actual threshold. Mark measurements near it uncertain and require confirmation before applying higher limits.

### [severity: high] Missing neighbouring polygons can remove a required rear yard

**File:** `backend/multitude/zoning.py:127`

**Problem:** Absence of a neighbouring polygon is treated as evidence of a street. Missing data can therefore change the lot type and remove yard restrictions.

**Evidence:** Removing only the rear neighbour from the rectangular interior-lot control changed its classification to `through`. The rear edge became an unknown-width street and the rear-yard limit became `not_applicable`. The warning describes unknown width as receiving lower limits, although removing the rear yard is more permissive.

**Suggested fix:** Separate inferred frontage from confirmed streets. When frontage or data completeness is uncertain, leave affected zoning checks unassessed or require an explicit frontage assignment.

### [severity: high] Corner allowances are applied beyond the corner portion

**File:** `backend/multitude/zoning.py:367`

**Problem:** A single lot-wide classification grants 100% coverage and removes rear yards throughout a corner lot, regardless of its extent.

**Evidence:** A 50 × 50 m lot facing intersecting south and west streets received 100% coverage across all 2,500 m² and an unrestricted ground envelope. [ZR 12-10](https://zr.planning.nyc.gov/article-i/chapter-2/12-10) limits the corner portion to the area bounded by the street lines and parallels 100 ft from them. Remaining portions require separate treatment, including the conditions in [23-344](https://zr.planning.nyc.gov/article-ii/chapter-3/23-344).

**Suggested fix:** Partition corner, interior and through portions before applying coverage and yards. Mark unsupported configurations unassessed.

### [severity: high] Explore and Repair omit the new zoning checks

**File:** `backend/multitude/service.py:329`

**Problem:** Search calls `run_metrics()` without the project’s zoning analysis. Repair does the same at line 540.

**Evidence:** For BBL `3044520130`, Explore with budget 40 and seed 1 shortlisted `opt-2ef1a910bf` with no failing checks. Evaluating the identical option with `zoning=p.zoning` failed the envelope check.

**Suggested fix:** Supply the same zoning analysis and acceptance criteria used when opening or generating an option.

### [severity: high] Raised masses are evaluated with incorrect solar geometry

**File:** `backend/multitude/solar.py:215`

**Problem:** Ground solar calculations ignore `base_m`. Facade blockers use the top elevation but extend downward to ground, which also misrepresents raised solids.

**Evidence:** Moving a 3 m high mass from base 0 to base 30 m produced identical ground sun values at every sample point. `facade_sun.py:70–82` similarly represents blockers using only their top elevation. These existing methods became insufficient when the new manual tools and verbs introduced raised masses.

**Suggested fix:** Calculate shadows from solids with both bottom and top elevations. Until supported, mark affected solar results unassessed. Revise D13’s claim that every study is exact for these extrusions.

### [severity: high] Panel locks do not protect masses from verbs or viewport edits

**File:** `web/src/study.ts:161`

**Problem:** The panel’s Lock button changes only the separate `locks` array. Viewport editing and backend verbs enforce `Mass.locked`.

**Evidence:** `toggleLock()` updates `locks`, but `applyVerb()` sends only the option ID, targets and parameters. `verbs.apply()` checks the stored mass flag. `DesignPage.tsx:53` also passes the original masses to the viewport without applying the panel locks.

**Suggested fix:** Use one authoritative lock state and propagate it consistently to recipes, verbs and viewport editing.

### [severity: medium] R7 wide-street FAR is understated

**File:** `backend/multitude/zoning.py:55`

**Problem:** Standard R7-1 and R7-2 portions within 100 ft of a wide street receive FAR 3.44 instead of 4.00.

**Evidence:** The 900 m² wide-street control returned capacity of 3,096 m². The applicable table gives 3,600 m², with 3.44 applying to the other portions. [ZR 23-22](https://zr.planning.nyc.gov/article-ii/chapter-3/23-22)

**Suggested fix:** Set standard `R7-wide` FAR to 4.00 and add R7 controls for both sides of the 100 ft boundary.

### [severity: medium] Saving untouched locked geometry produces a false lock failure

**File:** `backend/multitude/service.py:206`

**Problem:** Manual saving reserializes every footprint, including locked ones. This changes ring ordering, while the lock check compares coordinate lists literally.

**Evidence:** Generated a bars option on `3044480001`, marked its unchanged masses locked and submitted them to `manual_option()`. The lock check failed. The polygon’s starting vertex had changed, although its shape had not.

**Suggested fix:** Preserve locked parent footprints verbatim. Use a stable geometric comparison where appropriate, while separately checking identifiers and heights.

### [severity: medium] Undo skips the state immediately before a server verb

**File:** `web/src/viewport/Viewport.tsx:62`

**Problem:** Server verb results replace viewport masses without adding the preceding state to undo history.

**Evidence:** Executed the actual Engine methods in isolation: changed five storeys to six, installed a seven-storey server result, then called Undo. It returned directly to five storeys. With no preceding local edit, Undo has no entry for the verb at all.

**Suggested fix:** Record server verbs in the same undo history as local edits, or implement undo using option history. Distinguish acknowledgements of local edits from new server operations.

### [severity: medium] Structure reports clear height from the brief rather than the stored building

**File:** `backend/multitude/structure.py:102`

**Problem:** The screen uses the current brief’s floor height even when the option retains different physical heights. Manual geometry remains labelled current.

**Evidence:** A stored five-storey, 15 m mass evaluated with a 4 m brief reported approximately 3.464 m clear height. Its actual storey height remains 3 m, giving approximately 2.464 m under the same allowances.

**Suggested fix:** Calculate clear height per mass from `height_m / floors`. Show proposed brief dimensions separately from the evaluated geometry.

### [severity: medium] Unknown services depth silently becomes zero

**File:** `backend/multitude/structure.py:103`

**Problem:** `services_zone_m.value or 0.0` converts missing information into additional clear height and a passing check.

**Evidence:** With services depth set to null, the control reported 2.714 m clear height and passed.

**Suggested fix:** Preserve the unknown value and mark dependent clear-height results unassessed. Validate negative services allowances as well.

### [severity: medium] Core area depends on how identical geometry is split into masses

**File:** `backend/multitude/structure.py:106`

**Problem:** Core counts are summed across masses, then every core is multiplied by the largest storey count. Vertically stacked pieces are treated as separate full-height core requirements.

**Evidence:** One 100 m² five-storey mass reported one core and a 35% core share. Splitting the identical solid into a two-storey lower mass and three-storey upper mass reported two cores and 42%.

**Suggested fix:** Calculate allowances by elevation and connected floorplate, with explicit assumptions about core continuity. At minimum, weight each mass’s allowance by its own storeys.

### [severity: medium] Height and roof metrics remain incorrect for stacked options

**File:** `backend/multitude/metrics.py:178`

**Problem:** Maximum height ignores base elevation, and roof area sums every mass footprint, including buried interfaces.

**Evidence:** A three-storey mass at base 15 m reported maximum height 9 m instead of 24 m. Two equal 100 m² stacked masses reported 200 m² roof area instead of 100 m². The height value also feeds the declared-height check and strategy inputs.

**Suggested fix:** Use maximum `base_m + height_m` for height. Calculate exposed roof surfaces by subtracting geometry occupying the space above each top face.

### [severity: medium] Citywide multipart lots silently lose land

**File:** `backend/multitude/sites.py:48`

**Problem:** The citywide path uses `from_geojson()`, which retains only the largest polygon of a MultiPolygon.

**Evidence:** The local pack for `1021050051` records 744.27 m², but `site_polygon()` and zoning use 679.13 m², losing 65.13 m². For `1021780600`, 374.15 m² disappears. Eleven committed city candidates contain multiple polygon parts.

**Suggested fix:** Support all parts or explicitly reject multipart sites. Do not silently calculate capacity and boundaries from one fragment.

### [severity: medium] Merge deletes volume from stacked masses

**File:** `backend/multitude/verbs.py:197`

**Problem:** Merge combines the minimum base with the maximum individual storey count. That does not preserve the vertical extent of stacked inputs.

**Evidence:** Merged equal 100 m² footprints comprising two storeys at base 0 and three storeys at base 6 m. Volume fell from 1,500 to 900 m³, and the top fell from 15 to 9 m. The sentence described this simply as merging the masses.

**Suggested fix:** Union solids by height band, or reject incompatible vertical extents until that operation is supported.

### [severity: medium] Extrude fails on ordinary rotated masses

**File:** `backend/multitude/verbs.py:212`

**Problem:** Extrude uses a 1 cm strip at the compass extreme to determine the attachment width. On a rotated rectangle, this captures a corner sliver.

**Evidence:** Rotated the tested 40 × 20 m block by 30 degrees and applied default Extrude. The addition measured approximately 0.092 m², described as “added 0 m2”. `manual_option()` rejects it because it is below 1 m².

**Suggested fix:** Select an actual boundary segment or construct the extrusion from an explicit attachment interval. Detect unsupported attachment geometry before creating the mass.

### [severity: medium] Map extrusions use relative height as absolute top elevation

**File:** `web/src/MapView.tsx:90`

**Problem:** MapLibre receives `height_m` as the top elevation and `base_m` as the bottom elevation.

**Evidence:** `service.option_geojson()` supplies relative mass height separately from base. A mass at base 15 m with height 9 m therefore receives a top below its base. Other raised masses display too short.

**Suggested fix:** Set extrusion height to `base_m + height_m`.

### [severity: low] The declared eight-hour night window counts nine EPW hours

**File:** `backend/multitude/climate.py:77`

**Problem:** The 22:00–06:00 calculation includes EPW hour 22, which covers the preceding hour.

**Evidence:** EPW numbers hours by their ending time. [EnergyPlus data dictionary](https://bigladdersoftware.com/epx/docs/24-1/auxiliary-programs/energyplus-weather-file-epw-data-dictionary.html#field-hour) The code selects 828 summer records instead of 736. Using hours 23–24 and 1–6 changes the cool-night share from 24.15% to 25.27%. R5 still fails its 30% threshold.

**Suggested fix:** Convert EPW hours into explicit time intervals before selecting the night window, then update the reported figure.

## Checks run

- Read the required project records, D11–D14, NOTEBOOK entries 31–37, relevant implementation and tests, and the requested diff.
- Compared the five requested zoning sections with NYC’s primary text. The [official Article II export](https://zr.planning.nyc.gov/sites/default/files/article/39/Article%20II.pdf) identifies their amendment date as 5 December 2024.
- Attempted `uv run pytest -q` and `uv run python evals/run_evals.py`. Both were blocked by sandbox access to uv’s cache.
- Used the existing virtual environment with bytecode, pytest capture and cache writes disabled: **54 tests passed**. Five additional regression tests requiring temporary files were deselected; other persistence-dependent test files were not run.
- Executed **E1–E9 in memory**, with `service.save()` disabled and report/history writes omitted. All reported pass; E6 and E7 are informational.
- Ran targeted Python controls and isolated executions of the actual TypeScript hook and Engine for the counterexamples above. No live browser or mouse-drag testing was performed.
- No files were modified by this review.