**10 fixed, 2 partial. One new P2 regression.** Files remain unchanged. Frontend checks executed the TypeScript source in controlled hook/engine harnesses, not a live browser.

| Round-9 finding | Verdict | Rerun result |
|---|---|---|
| 1. Option identity | **Fixed** | The A/B add-and-move counterexample now produces distinct IDs. |
| 2. Late studies overwrite newer results | **Partial** | Backend computation race passes. Delayed HTTP responses can still overwrite newer client results, detailed below. |
| 3. Queued history loses edits | **Fixed** | Disabling an earlier edit behind a delayed add preserves both edits. |
| 4. Work survives leaving a project | **Partial** | A→B drops queued work and suppresses late previews/refused-edit errors. A→B→A still accepts abandoned work. |
| 5. Locked difference cutter disappears | **Fixed** | Enabling the difference retains the locked cutter; lock check passes. |
| 6. Difference vertical boundaries | **Fixed** | Off-storey cuts are refused without changing the masses; misses preserve physical heights; aligned cuts use the target’s own storey height. |
| 7. Copy/mirror ID correspondence | **Fixed** | Reversed two-target selections now agree locally and remotely for both operations. |
| 8. Stale studies omitted from pending | **Fixed** | Stale metrics and strategies become pending; refresh clears them. |
| 9. Historical manual lock flag | **Fixed** | Unlocked geometry follows the current floor height; current locks preserve physical height. |
| 10. Enter leaves invalid wall handle | **Fixed** | Enter removes the wall handle. Stale wall/roof drag paths return without throwing. |
| 11. First drawing cannot be undone | **Fixed** | First opening → draw → undo returns to no option and selects `null`; redo restores the drawing. |
| 12. Omitted transform origins | **Fixed** | Rotate and scale agree with backend centroids, including off-centre holes and reversed rings, within coordinate rounding. |

Outstanding findings, ranked:

1. **P1: A delayed studies response can still restore obsolete passing results.**  
   [study.ts:151](/Users/apple/Desktop/DEV/Multitude/web/src/study.ts:151)

   The client accepts the response when project and option IDs match, without checking whether the brief changed after that response was produced. The backend retry protects computation, but cannot invalidate an already-produced response delayed in transit.

   **Confirmed by execution:** used actual backend response snapshots. Held a studies response with a depth limit of **14 m**, applied **8 m**, and installed the newer failing result. Releasing the old response changed the displayed check back to **pass, threshold 14**, while the brief remained **8**. Every freshness label read `current`, `pending` was empty, and no further refresh ran.

2. **P2: Reopening the same project revives abandoned requests and queued edits.**  
   [study.ts:125](/Users/apple/Desktop/DEV/Multitude/web/src/study.ts:125)

   Project-ID equality cannot distinguish separate openings of A. Both the queue guard and response guards accept old work once A is open again.

   **Confirmed by execution:** held A’s first edit, queued a second, opened B, then reopened A with another selected option. Releasing the first response replaced the reopened selection with its abandoned result. The second queued edit then ran against that result. Ordinary first-opening work was not dropped in the controls.

3. **P2, new regression: A refused wall push leaves the picked face displaced, so the next push can move another wall.**  
   [engine.ts:955](/Users/apple/Desktop/DEV/Multitude/web/src/viewport/engine.ts:955)

   `followSub` moves the face before server acceptance. Restoring masses after refusal preserves that displaced face whenever its mass ID still exists.

   **Confirmed by execution:** on an L-shaped plan, pushed the east wall centred at `(10,2)` inward by 12 m. The backend refused the invalid plan. After restoring the original masses through `setMasses`, the face centre remained `(-2,2)`. A subsequent 1 m push moved the other east-facing wall from **x=4 to x=5**, instead of the intended wall from **x=10 to x=11**.

Additional requested controls passed: E8 **6/6**; an aligned difference replayed correctly after changing floor height from 3 m to 4 m, with volume **450→600 m³**. Four consecutive study invalidations produced a bounded error and preserved stored runs; a subsequent stable call cleared pending work. No unbounded retry appeared in these controls.