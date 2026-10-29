## Verdicts

Reviewed only `6b62b18..HEAD` (`aa27b64`), read-only. **14 fixed, 6 partial. No item was shown to be wrong. Three substantive defects remain.**

| Item | Verdict | Evidence |
|---|---|---|
| Round-4 #2: brief response ordering | Partial | Original ordering now works when the edit commits first. React batching still permits replacement. F1. |
| Round-4 #4: setbacks | Partial | Both round-5 regressions pass. Walls between stations escape the check. F2. |
| Round-4 #7: corner coverage | Fixed | The unused-corner counterexample now fails the separate remainder check. |
| Round-4 #10: panel unlock | Fixed | Explicit empty lock lists clear stored flags. Unlock-and-rotate regression passed in memory; viewport mapping also clears flags. |
| Round-4 #12: older parent locks | Fixed | Shape comparison ignores ring starts and direction. Ring-start and unchanged locked-save regressions passed. |
| Round-4 #13: undo | Fixed | Actual Engine methods recorded and restored rotation, changed holes and physical height. |
| N1: brief race | Partial | F1. |
| N2: unrelated walls and zoning portions | Partial | Original controls pass; station sampling introduces a false pass. F2. |
| N3: coverage subsidy | Fixed | Coverage is intersected with each portion before assessment. Original counterexample rejected. |
| N4: older saved zoning | Fixed | Missing completeness defaults false. Serialized-project migration reruns older zoning; migration regression passed in memory. |
| N5: fill exceeds maximum height | Fixed | The 8 × 20 m, 4 m storey control no longer adds the forbidden top-up. |
| N6: fill reports unmet limits | Fixed | Small-lot coverage and tiny-target controls meet their limits. The 4 m depth control explicitly reports its approximately 4.7 m depth as unmet. `_result` measures stored masses. |
| N7: rotated, open `.3dm` court | Fixed | Exported court read-back is closed, with X/Y bounds 0–20 m and Z bounds 3–9 m. A collinear-vertex variant also passed. |
| N8: undo signature | Fixed | Full-ring signature distinguishes all three original shape changes; undo restored each preceding state. |
| N9: canonical rings break locks | Fixed | Geometric comparison replaces coordinate-list equality. Ring-start control passes and changed geometry remains distinguishable. |
| N10: stale depth-method results | Fixed | Metrics and structure versions advanced to 0.8 and 0.3. Their versions participate in calculation keys; E8 passed 6/6. |
| N11: stored locks survive unlock | Fixed | Explicit panel lists are authoritative in service and viewport. Regression passed. |
| N12: uncertain failures called definite | Partial | Original 23 m street control now returns unassessed; the 30 m height control fails. The permissive coverage interpretation is not an upper bound on all plausible readings. F3. |
| N13: GLB omits site | Fixed | Parsed generated GLB contains site geometry and named Masses, Context and Site groups. Success messages describe each format separately. |
| N14: completion overclaims | Partial | Historical severity counts and verification descriptions are corrected. The response table’s “completed” claim and NOTEBOOK 41’s “most permissive reading” claim remain too strong given F1–F3. |

## New findings

**F1. High: Batched responses still let a brief refresh discard an edit**

**File:** [study.ts:84](/Users/apple/Desktop/DEV/Multitude/web/src/study.ts:84), guard at line 176.

**Problem:** The revision advances in an effect, after React commits. Pending requests can reach zero before that effect runs.

**Evidence:** Executed the actual hook with the installed React and ReactDOM, deferred API responses and a minimal DOM harness. Started the brief update and manual edit, let the brief capture A while the edit was pending, then resolved edit B and brief fetch A before React committed. Final option: **A**, expected B. Allowing B to commit before resolving A preserves B.

**Suggested fix:** Advance the revision synchronously when accepting an option response, before calling `setView`. Keep the displayed-option reference consistent through the same installation helper.

**F2. High: Setback sampling misses walls between stations**

**File:** [zoning.py:575](/Users/apple/Desktop/DEV/Multitude/backend/multitude/zoning.py:575).

**Problem:** Fixed station spacing can entirely miss a wall. The resulting verdict is still a definitive pass.

**Evidence:** On the existing 30 × 30 m R6 wide-street control, placed a 21 m tall mass at X = 0.6–1.4 m, Y = 3.048–23 m, without an upper step. HEAD returns `envelope=pass`. Moving it 20 cm sideways to X = 0.4–1.2 m returns fail, requiring approximately 5.2 m clearance. The baseline checker rejects the first placement too.

**Suggested fix:** Check continuous wall intervals, or derive stations from projected geometry boundaries and establish bounds between samples. Reducing uniform spacing alone cannot guarantee detection.

**F3. High: The permissive interpretation can falsely establish a coverage failure**

**File:** [zoning.py:253](/Users/apple/Desktop/DEV/Multitude/backend/multitude/zoning.py:253), [metrics.py:196](/Users/apple/Desktop/DEV/Multitude/backend/multitude/metrics.py:196).

**Problem:** Assuming every uncertain edge is a street can change which two frontages define the corner portion. That single interpretation does not cover every plausible interpretation.

**Evidence:** Used a 50 × 80 m R6A lot with confirmed southern frontage, an attached eastern neighbour, and uncertain northern and western edges. A footprint covering X = 0–50 m, Y = 0–67.7 m receives a **definite coverage fail**. Resolving only the west edge as a street and the north edge as an attached neighbour makes the same footprint **pass** coverage. The all-streets interpretation assigns the corner allowance to the opposite end.

**Suggested fix:** Evaluate relevant frontage combinations, or construct a demonstrated permissive bound. Return unassessed when a plausible interpretation passes.

## Checks run

- **75 pytest tests passed** without temporary-file fixtures.
- The other **21 passed with persistence replaced by serialized snapshots in memory**. Actual disk persistence was not tested. The initial ordinary run encountered sandbox errors creating temporary directories.
- **E1–E9 passed**, with persistence and report writes disabled.
- TypeScript checking without output, backend schema drift check and committed-diff whitespace check passed.
- Ran targeted setback, uncertain-coverage, fill, saved-zoning, React race, Engine undo and export controls.
- Checked the setback early exit; found no separate defect in its height condition.
- No live browser interaction or Rhino application testing. No files modified; pre-existing workspace changes remained untouched.