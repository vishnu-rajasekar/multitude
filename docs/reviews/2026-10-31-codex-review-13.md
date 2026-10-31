Reviewed HEAD `175504c`. No files changed.

For the eight recorded counterexamples:

| # | Verdict | Rerun result |
|---|---|---|
| 1. Draw loses drawing edits | **Fixed** | Original locked-wing sequence retained `['drawn']`; Court regeneration kept the box. |
| 2. Locking overwrites the unlocked option | **Fixed** | IDs differed; the unlocked option remained stored. |
| 3. Two passages lose the court measure | **Fixed** | North, north/south and north/east all measured approximately 17.04 m wide. |
| 4. Locking a preview preserves older geometry | **Fixed** | Requests used `[]`, then the chosen lock. The locked wing retained eight storeys. |
| 5. Draw discards a preview | **Fixed** | Immediate and delayed sequences retained eight storeys. |
| 6. Switching projects cancels the save | **Partial** | Passed before the timeout; failed once the eight-second limit expired. |
| 7. View keys corrupt a hidden camera | **Fixed** | Both maximise methods activated Top. Cameras remained finite; Perspective stayed unchanged. |
| 8. Dragged objects disappear from snapping | **Fixed** | Snap points returned from zero during dragging to 18 after release and identical confirmation. |

Four defects remain, ranked by severity. The first is a new regression. The others are remaining failures in the repaired areas.

1. **[P1] Regenerate can silently remove a pending lock.**  
   [study.ts:286](/Users/apple/Desktop/DEV/Multitude/web/src/study.ts:286), [study.ts:189](/Users/apple/Desktop/DEV/Multitude/web/src/study.ts:189)

   **Ran:** preview eight storeys → lock a wing → delay both saves separately → release the preview save while the lock save remains pending. `adopt` cleared the displayed locks. Clicking Regenerate during that gap captured `[]`. After releasing the lock save, the three requests contained `[]`, `[wing]`, `[]`. The final option was unlocked without an unlock action.

   A control that read locks when the queued generation executed retained the lock. Capturing them at call time turns the temporary flicker into a saved change.

2. **[P1] Draw still deletes drawing edits when opening an older saved option after a floor-height change.**  
   [service.py:220](/Users/apple/Desktop/DEV/Multitude/backend/multitude/service.py:220)

   **Ran:** save Court plus a drawn box at 3 m floor height → select another option → change the brief to 4 m → reopen the earlier option through the API after an in-memory JSON reload → Draw → Court.

   The reopened option correctly reported stale geometry. Draw then changed its edit list from `['drawn']` to `[]`. The box disappeared on Court regeneration. Draw also changed the box’s height from 6 m to 8 m. The fallback at line 226 still clears the history.

3. **[P2] The eight-second timeout still drops the promised preview save.**  
   [study.ts:205](/Users/apple/Desktop/DEV/Multitude/web/src/study.ts:205)

   **Ran:** hold a six-storey save → preview eight storeys → leave for Site → open project B → advance the controlled timer by eight seconds → release the first save.

   Project B opened, but A’s eight-storey request was never sent. A retained six storeys.

4. **[P2] A lock replacing a passage piece still makes a valid court report “no court”.**  
   [metrics.py:324](/Users/apple/Desktop/DEV/Multitude/backend/multitude/metrics.py:324)

   **Ran:** a 60 × 60 m square, 10 m wings, north and south passages. Preserve one south passage piece as a locked manual mass named `drawn`, then regenerate around it.

   The resulting footprint was **exactly equal** to the unlocked control, with zero area difference. Overlap and lock checks passed. Nevertheless, court area changed from **1,600 m² to `None`**, and the width check failed. Measurement requires both original piece IDs, although the replacement has the same shape.

I also tested a skipped second passage, edited locks through Draw, and current and legacy manual options through JSON reloads and floor-height rebuilds. Those checks found no additional failure.

**Executed:** Python counterexamples against the real backend functions; 56 existing test functions passed with saving disabled; Node checks using the real hook and engine code with mocked hooks, transport, timers and renderer setup. Three file-backed test functions could not complete with saving disabled.

**Not executed:** the full test suite, full eval runner, build, real browser interactions, disk save/reload or live Rhino. Existing workspace changes were left untouched.