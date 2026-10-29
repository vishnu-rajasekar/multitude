## Verdicts

Reviewed `d64f81a..6b62b18`, read-only. **16 findings fixed, 6 partial. Serious defects remain.** No round-4 finding was shown to be wrong.

| # | Round-4 finding | Verdict | Evidence |
|---|---|---|---|
| 1 | Unsupported raised mass breaks JSON | Fixed | Full `_option_view()` serializes through `JSONResponse`, status 200. Cantilever fails with a null value. |
| 2 | Brief response replaces newer edit | Partial | Original ordering is guarded, but a pending manual edit still permits B → A replacement. N1. |
| 3 | Preview mixes sites | Fixed | Preview now updates `previewSite`; active study geometry, site and zoning remain separate. |
| 4 | Recessed base needs upper setback | Partial | Original counterexample now fails. Segmented street walls still bypass the check; mixed zoning portions can falsely fail. N2. |
| 5 | Streets below 75 ft counted wide | Fixed | The 22.5 m control receives narrow limits and `complete=false`. Verdict handling has a separate problem. N12. |
| 6 | Missing neighbour removes rear yard | Fixed | Removing the rear neighbour retains interior classification and the rear yard; analysis becomes incomplete. |
| 7 | Corner allowance covers whole lot | Partial | Aggregate allowance is reduced, but coverage is not checked separately on each portion. N3. |
| 8 | Explore and Repair omit zoning | Fixed | Both now supply zoning. In-memory search regression and independent checks of shortlisted options passed. |
| 9 | Raised masses have wrong solar geometry | Fixed | Bottom and top elevations are used. Original raised-block test passed; 27,000 independent ray comparisons matched. |
| 10 | Panel locks fail to protect geometry | Partial | Locking now reaches verbs and viewport. Unlocking a stored locked mass does not clear its effective lock. N11. |
| 11 | R7 wide-street FAR understated | Fixed | The 900 m² R7 control now returns 3,600 m² capacity. |
| 12 | Saving untouched locked geometry fails | Partial | Direct save regression passes. Regenerating an older saved parent can still invalidate unchanged child locks. N9. |
| 13 | Undo skips server verbs | Partial | Storey changes now enter history. Rotation, hole and height changes can still be skipped. N8. |
| 14 | Clear height uses brief height | Fixed | Uses each mass’s `height_m / floors`. Mismatched brief-height regression passed. |
| 15 | Unknown services depth becomes zero | Fixed | Null produces unknown clear height and an unassessed check. Negative allowance validation is present. |
| 16 | Stacked pieces inflate core allowance | Fixed | Whole and vertically split controls both report one core and the same core-area share. |
| 17 | Stacked height and roof metrics wrong | Fixed | Height includes base elevation; the stacked 100 m² control reports 100 m² exposed roof. |
| 18 | Multipart lots lose land | Fixed | Both reported lots raise `MultipartLot`; 11 of 585 city candidates are filtered out. |
| 19 | Merge deletes stacked volume | Fixed | Incompatible vertical extents are refused. Regression passed. |
| 20 | Extrude fails on rotated masses | Fixed | Rotated-block regression produces the expected approximately 160 m² addition. |
| 21 | Map uses relative height as top | Fixed | Extrusion top is now `base_m + height_m`. Source checked; no live map test performed. |
| 22 | Night window counts nine hours | Fixed | Window contains 736 summer hours. Cool-night share is 25.2717%. |

## New findings

**N1. High: The brief ticket still permits an older response to replace an edit**

**File:** [study.ts:158](/Users/apple/Desktop/DEV/Multitude/web/src/study.ts:158)

**Problem:** `choice.current` is sampled after two awaits. It can already include a manual request whose result has not arrived.

**Evidence:** Executed the actual hook with deferred API responses: start brief update, start manual edit, let brief capture its ticket and fetch A, complete manual edit B, then complete the brief fetch. Display changes B → A because both requests share the captured choice value.

**Suggested fix:** Track the installed option revision and pending choice requests. Install refreshed results only if the displayed option and revision still match the refresh request.

**N2. High: Setbacks are measured across unrelated walls and zoning portions**

**File:** [zoning.py:500](/Users/apple/Desktop/DEV/Multitude/backend/multitude/zoning.py:500)

**Problem:** One minimum base-wall distance and one minimum base-height limit are applied across the entire option.

**Evidence:** On a 30 × 30 m R6 wide-street lot, a flush 18 m wing lets a separate 21 m wing recessed 3.048 m pass without any upper step. The recessed wing constitutes half the street-wall width. Separately, on a 50 m deep lot split into wide and narrow portions, an 18 m flush wing entirely in the wide portion falsely fails at the narrow portion’s 13.716 m base limit. The rule permits separate treatment of street-wall portions. [ZR 23-433](https://zr.planning.nyc.gov/article-ii/chapter-3/23-433)

**Suggested fix:** Associate upper walls with their own base-wall segments and applicable zoning portions.

**N3. High: Unused corner coverage can subsidise excessive coverage elsewhere**

**File:** [zoning.py:410](/Users/apple/Desktop/DEV/Multitude/backend/multitude/zoning.py:410), [metrics.py:340](/Users/apple/Desktop/DEV/Multitude/backend/multitude/metrics.py:340)

**Problem:** The weighted lot-wide ratio does not enforce the separate portion limits.

**Evidence:** On the 50 × 50 m corner control, removing a 20 × 20 m square entirely from the corner portion leaves **100% of the 1,570.9696 m² remainder covered**. `lot_coverage` nevertheless passes: overall coverage is 84%, below the averaged 87.4322% limit. NYC’s definition explicitly allocates coverage to each portion separately. [ZR 12-10](https://zr.planning.nyc.gov/article-i/chapter-2/12-10)

**Suggested fix:** Store the portion polygons and intersect the building footprint with each before assessing coverage.

**N4. High: Older projects retain permissive zoning and acquire `complete=true`**

**File:** [contracts.py:280](/Users/apple/Desktop/DEV/Multitude/backend/multitude/contracts.py:280), [service.py:282](/Users/apple/Desktop/DEV/Multitude/backend/multitude/service.py:282)

**Problem:** Older serialized analyses default to complete. Loading or updating an unchanged housing track does not regenerate their zoning.

**Evidence:** Reconstructed an older project for `3044480001` using the baseline adapter and omitted the newly added field. After loading and updating its brief, coverage remained 100% and completeness was true. A full-lot option passed both envelope and coverage. Fresh analysis gives approximately 88.49% coverage and `complete=false`.

**Suggested fix:** Version and migrate saved analyses. Recompute older zoning before using it for current checks; missing completeness must not imply confirmed completeness.

**N5. High: Fill can add a storey above the maximum height**

**File:** [fill.py:146](/Users/apple/Desktop/DEV/Multitude/backend/multitude/fill.py:146)

**Problem:** The partial-storey top-up can reuse an upper plan without checking its new vertical interval.

**Evidence:** An 8 × 20 m interior R6 lot, 18 m street and 4 m floor height produces masses spanning 0–12, 12–16 and **16–20 m**. Maximum permitted height is 16.764 m. The envelope check fails. The trace calls the increase from 311 to 351 m² “Trimmed”.

**Suggested fix:** Intersect every proposed top-up with the envelope throughout its height, enforce the maximum elevation, and report additions separately from trimming.

**N6. Medium: Fill returns results after failing to meet its stopping conditions**

**File:** [fill.py:89](/Users/apple/Desktop/DEV/Multitude/backend/multitude/fill.py:89), [fill.py:141](/Users/apple/Desktop/DEV/Multitude/backend/multitude/fill.py:141)

**Problem:** Reaching the minimum wing depth or one remaining storey ends adjustment even when coverage, depth or target requirements remain unmet.

**Evidence:**

- An 8 × 50 m interior R6 lot produces **81.712% coverage**, exceeding 80%.
- A 40 × 50 m interior control with a 100 m² target returns **1,086.464 m²**.
- The same control with a 4 m depth limit returns approximately **4.682 m** depth.

**Suggested fix:** Validate the final stored masses against all requested limits. Trim the remaining plan where necessary, or return an explicit unmet-target result. Calculate trace quantities after filtering and snapping pieces.

**N7. High: Holed `.3dm` geometry is rotated and exported as an open mesh**

**File:** [export.ts:87](/Users/apple/Desktop/DEV/Multitude/web/src/viewport/export.ts:87)

**Problem:** `Mesh.createFromThreejsJSON()` applies a coordinate conversion to geometry already using Z up. The triangle mesh also retains disconnected vertices.

**Evidence:** Exported and read back a 20 × 20 m court with a 10 × 10 m hole, base 3 m and height 6 m. Expected bounds were X/Y = 0–20 and Z = 3–9. Rhino read **X = 0–20, Y = −9 to −3, Z = 0–20**, with `IsClosed=False`. Simple extrusions in the same file retained correct coordinates and elevations.

**Suggested fix:** Compensate for the converter’s coordinate mapping or build the Rhino mesh directly. Join identical vertices and verify closure, bounds and hole geometry after read-back.

**N8. Medium: The undo signature equates different shapes**

**File:** [engine.ts:92](/Users/apple/Desktop/DEV/Multitude/web/src/viewport/engine.ts:92)

**Problem:** Area and centroid do not identify geometry. The signature also omits physical height and hole coordinates.

**Evidence:** Executed actual Engine methods. A centred 20 × 10 rectangle changed to 10 × 20, a resized hole, and a height-only change each created zero history entries. Undo did not restore the preceding state. The storey-change control worked.

**Suggested fix:** Compare canonical full rings, holes, base, physical height, storeys and relevant editing state.

**N9. Medium: Canonical ring starts break locks across older saved options**

**File:** [geometry.py:40](/Users/apple/Desktop/DEV/Multitude/backend/multitude/geometry.py:40)

**Problem:** Serialization changes without changing grammar option identity. Regeneration can overwrite an older parent with different coordinate ordering.

**Evidence:** Created a baseline-format bars parent and locked child. Regenerating the parent under current serialization retained its option ID and identical physical shapes, but changed its geometry hash. Refreshing the child changed its lock check from pass to fail.

**Suggested fix:** Migrate stored rings and dependent hashes consistently, or compare locked geometry independently of ring start. Preserve immutable parent identity when method output changes.

**N10. Medium: The depth-method change leaves old results marked current**

**File:** [geometry.py:154](/Users/apple/Desktop/DEV/Multitude/backend/multitude/geometry.py:154)

**Problem:** Metrics and structure versions were not advanced when their shared depth calculation changed.

**Evidence:** A 40 m square ring with 10 m wings measures 40 m under the preceding method and 11.711 m now. Refresh reused every old study and labelled it current. Direct recomputation changed structural depth from 0.2857 to 0.2381 m.

**Suggested fix:** Advance both consuming adapter versions, or include the geometry-method version in their calculation keys.

**N11. Medium: Panel unlock leaves stored masses locked**

**File:** [DesignPage.tsx:25](/Users/apple/Desktop/DEV/Multitude/web/src/pages/DesignPage.tsx:25), [service.py:244](/Users/apple/Desktop/DEV/Multitude/backend/multitude/service.py:244)

**Problem:** Both paths add locks but retain stored `locked=true` when an ID is removed from the panel list.

**Evidence:** Saved a locked mass, then applied Rotate with `locks=[]`, matching panel unlock. The server still raised `VerbError: locked masses cannot change`. The viewport mapping likewise preserves the stored flag.

**Suggested fix:** Make the explicit current lock list authoritative in both paths, while distinguishing an omitted list from an intentionally empty list.

**N12. Medium: An incomplete conservative envelope cannot establish every failure**

**File:** [metrics.py:330](/Users/apple/Desktop/DEV/Multitude/backend/multitude/metrics.py:330)

**Problem:** Every failed conservative check remains a definitive failure, although some limits depend on uncertain frontage or width assumptions.

**Evidence:** A measured 23 m street is marked uncertain and treated as narrow. An 18 m building fails that envelope, although it lies below the wide-street maximum base height of 19.812 m. Such an envelope is not an outer bound on all supported interpretations.

**Suggested fix:** Distinguish confirmed violations from failures caused only by uncertain assumptions. Return unassessed for the latter.

**N13. Medium: `.glb` omits the site despite the success message**

**File:** [export.ts:44](/Users/apple/Desktop/DEV/Multitude/web/src/viewport/export.ts:44), [DecidePage.tsx:24](/Users/apple/Desktop/DEV/Multitude/web/src/pages/DecidePage.tsx:24)

**Problem:** GLB includes masses and context but no site boundary or layer-equivalent groups.

**Evidence:** Parsed the generated GLB. Its nodes contained the root, masses and context only. The success message nevertheless promises context and site on their own layers. Metre scale and the Z-up to Y-up transform were correct.

**Suggested fix:** Include the site and named groups, and describe each format’s actual contents accurately.

**N14. Low: The review records overstate completion**

**File:** [response table:89](/Users/apple/Desktop/DEV/Multitude/docs/reviews/2026-10-28-response.md:89), [NOTEBOOK.md:435](/Users/apple/Desktop/DEV/Multitude/NOTEBOOK.md:435)

**Problem:** Completion and verification claims exceed the recorded evidence.

**Evidence:** Six fixes remain partial. Entry 38 says 11 findings were high; the report contains **10 high, 11 medium and one low**. “Every finding was reproduced” is stronger than rows explicitly recorded as checked by reading. Entry 39’s target, depth and envelope guarantees fail the controls above. Entry 40 accurately describes metadata and header checks, but those checks do not establish correct geometry.

**Suggested fix:** Record partial outcomes and exact checks. Add geometry assertions before claiming export correctness.

## Checks run

- Reviewed the requested committed diff at `6b62b18`, with surrounding code read only for context.
- **66 pytest tests passed**, with bytecode, capture and cache writes disabled. Six persistence-dependent tests were deselected.
- **16 additional existing service tests passed in memory**, with `service.save()` disabled. Disk persistence was not tested.
- **E1–E9 passed in memory**, without report or history writes.
- TypeScript checking with `--noEmit --incremental false`, schema drift check and `git diff --check` passed.
- Ran the Python, hook, Engine, saved-project and export counterexamples above. Solar matched **27,000 independent ray comparisons**.
- Exercised 1,280 synthetic fill combinations. No zoning floor-area maximum exceedance was reproduced; height, coverage, depth and brief-target failures were reproduced.
- Read `.3dm` bytes back with rhino3dm and parsed GLB contents in memory. No live browser or mouse testing.
- No files modified. Pre-existing changes to `evals/history.jsonl`, `evals/report.md` and `research/` remained untouched.