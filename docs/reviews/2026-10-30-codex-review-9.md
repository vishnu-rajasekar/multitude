Serious issues found. Files were unchanged. I ran backend counterexamples in memory with disk saves disabled, and executed the TypeScript source with controlled hook/API and engine harnesses. Frontend findings below were **not tested in a live browser**.

Verdicts:

1. **Replay and locks: fail.** Nine ordinary rebuild controls preserved geometry, and a descendant’s late-lock check passed. However, enabling a difference can remove a locked cutter.
2. **Option identity: fail.** Different physical designs can share an ID and overwrite each other. Manual replay also reads a lock flag omitted from its key.
3. **Deferred studies: fail.** An older study request can overwrite newer results. Existing stale studies can escape scheduling, and strategies can appear current while their metric inputs are stale.
4. **Edit maths: fail.** Difference mishandles vertical boundaries; copy/mirror assign IDs differently locally and remotely. Tested hole walls worked in both ring directions, and a self-crossing non-convex wall edit was rejected.
5. **Study state: fail.** Confirmed lost edits, requests mixing project and option identities, old previews appearing after project changes, and an initial drawing that cannot be undone.
6. **Viewport state: fail.** Clearing a wall selection with Enter leaves a live handle that can throw. Tested copy/mirror commands saved real IDs without ghost IDs. Construction-plane transforms round-tripped at 30° within floating-point error.
7. **Underlying calculations: pass within scope.** Grammar, metrics, zoning, geometry, fill, solar and structure implementations are unchanged in this diff. Plain court and bars recipes retained their previous IDs and geometry. The new edit maths can nevertheless change the quantities fed into those calculations.

Findings ranked by severity:

1. **P1: Option keys omit edit IDs that determine geometry.**  
   [edits.py:309](/Users/apple/Desktop/DEV/Multitude/backend/multitude/edits.py:309)

   `_edits_payload` omits `e.id`, although `add` and copy/mirror fallback names use it. Later edits can target those names.

   **Ran:** build a manual option with an add named `A`, followed by moving target `A` by 20 m. Repeat with only the add’s ID changed to `B`. Both received `opt-3a184912a9`; their footprints were respectively `(20,0)–(30,10)` and `(0,0)–(10,10)`. The second replaced the first in `p.options`.

2. **P1: An old `/studies` computation overwrites results for a newer brief.**  
   [service.py:314](/Users/apple/Desktop/DEV/Multitude/backend/multitude/service.py:314)

   `ensure_studies` captures its inputs, computes outside the lock, then assigns its entire result without checking whether the brief or stored results changed.

   **Ran:** paused an `ensure_studies` call using a 3 m floor height, updated the brief to 4 m, allowed that update to refresh studies, then released the old call. Previously current metrics and structure became stale because their newer results were overwritten. The resulting API view had `pending: []`.

3. **P1: History changes can discard an edit already ahead of them in the queue.**  
   [study.ts:284](/Users/apple/Desktop/DEV/Multitude/web/src/study.ts:284)

   `setEdits` queues a complete edit list captured from the displayed option. At execution time it takes the newest parent, but still replaces its edits with that older list.

   **Ran:** held an add-edit response, queued a history-list change, then returned an option containing both edits. The following generate request used the new option as parent but supplied only the earlier edit. The newly saved edit disappeared.

4. **P1: Leaving a project does not invalidate queued operations or previews.**  
   [study.ts:274](/Users/apple/Desktop/DEV/Multitude/web/src/study.ts:274), [study.ts:257](/Users/apple/Desktop/DEV/Multitude/web/src/study.ts:257)

   Queued edits retain the old `pid` but read `viewRef.current` when they execute. Preview responses check a preview ticket that project reset never invalidates.

   **Ran:** queued two edits in A, held the first, opened B, then released it. The second request used **project A with option B-base**. Separately, an A preview arriving after B opened installed A’s masses as B’s draft. A refused A edit arriving after the switch also installed its error and incremented B’s resync state.

5. **P2: Enabling a difference can make a locked recipe mass vanish.**  
   [edits.py:367](/Users/apple/Desktop/DEV/Multitude/backend/multitude/edits.py:367)

   Early-lock classification counts surviving changed masses and `e.targets`, but misses deleted difference cutters in `params.cutters`. Replay removes the early-locked cutter, and late-lock restoration excludes it.

   **Ran:** saved a disabled difference, locked its cutter `court.wing.N1`, then enabled the difference. The cutter vanished despite remaining in the lock list. Metrics correctly reported the lock check as failed.

6. **P2: Difference changes solids beyond their actual vertical intersection.**  
   [edits.py:101](/Users/apple/Desktop/DEV/Multitude/backend/multitude/edits.py:101)

   Cutter boundaries are rounded to storeys. Output heights are reconstructed as `floors × ftf`, irrespective of the target’s physical height.

   **Ran:** a 100 m² target spanning z=0–6, minus a 50 m² cutter spanning z=4–7, should leave **500 m³**. It left **450 m³**, cutting from z=3 instead of z=4. Separately, a completely distant cutter shortened a two-storey target from 7 m to 6 m.

7. **P2: Copy and mirror attach new IDs to different source masses in browser and backend.**  
   [edit-local.ts:85](/Users/apple/Desktop/DEV/Multitude/web/src/viewport/edit-local.ts:85), [edits.py:156](/Users/apple/Desktop/DEV/Multitude/backend/multitude/edits.py:156)

   The browser iterates mass-list order; the backend iterates target-list order. Reverse-order selection therefore swaps the correspondence between sources and `new_ids`.

   **Ran:** masses `[a,b]` at x=0 and x=20, targets `[b,a]`, copy displacement 50, IDs `[h1,h2]`. Locally `h1` started at x=50; remotely it started at x=70. Mirror showed the same swap. An edit targeting a visible copy before confirmation can consequently change the other copy.

8. **P2: Existing stale studies are omitted from pending work.**  
   [api.py:70](/Users/apple/Desktop/DEV/Multitude/backend/multitude/api.py:70), [study.ts:136](/Users/apple/Desktop/DEV/Multitude/web/src/study.ts:136)

   `pending` includes only absent studies, and `runStudies` returns when that list is empty. Reopening uses the lazy route.

   **Ran:** generated two options, changed the maximum depth from 14 m to 8 m while the second was selected, then lazily reopened the first. It returned stale metrics, strategies labelled current, and `pending: []`. Regenerating that existing ID with deferred studies refreshed the depth check to fail but retained stale strategies, still with `pending: []`.

9. **P2: A historical manual lock flag continues controlling geometry after unlocking.**  
   [edits.py:277](/Users/apple/Desktop/DEV/Multitude/backend/multitude/edits.py:277), [edits.py:329](/Users/apple/Desktop/DEV/Multitude/backend/multitude/edits.py:329)

   Manual base masses are rescaled before replay clears their lock flags. `rescale` honours the stored base flag rather than the current lock list. That flag is also absent from `geometry_hash(base_masses)`.

   **Ran:** unlocked a five-storey manual base saved locked at 15 m under a current 4 m floor height, then moved it. It remained 15 m tall and geometry freshness said current. Two otherwise identical bases differing only in this flag also produced the same edited option ID but heights of 6 m and 8 m.

10. **P2: Enter leaves an invalid wall gumball active.**  
    [engine.ts:1520](/Users/apple/Desktop/DEV/Multitude/web/src/viewport/engine.ts:1520), [engine.ts:949](/Users/apple/Desktop/DEV/Multitude/web/src/viewport/engine.ts:949)

    Enter clears `sub` without rebuilding the gumball. Its wall handle remains visible and selectable.

    **Ran:** created a wall selection and pressed Enter through the engine. State became `sub: null`, with a visible `move-wall` handle. Executing its drag path threw `Cannot read properties of null (reading 'normal')`.

11. **P2: The first drawing on an empty project cannot be undone.**  
    [study.ts:157](/Users/apple/Desktop/DEV/Multitude/web/src/study.ts:157)

    History records a previous option only when one exists. There is no empty-state entry.

    **Ran:** opened an empty project and saved its first add edit. Undo counts remained `{past: 0, future: 0}`. Calling undo returned “Nothing to undo” and retained the drawing.

12. **P3: Omitted rotation origins have different local and backend meanings.**  
    [edit-local.ts:93](/Users/apple/Desktop/DEV/Multitude/web/src/viewport/edit-local.ts:93), [edits.py:178](/Users/apple/Desktop/DEV/Multitude/backend/multitude/edits.py:178)

    The backend defaults to each mass’s centroid; the browser defaults to `(0,0)`.

    **Ran:** rotated a square spanning `(0,0)–(10,10)` by 90° without `ox/oy`. Backend bounds remained unchanged; local bounds became `(-10,0)–(0,10)`. Normal viewport commands supply an origin, so this affects the accepted edit input rather than that normal command path.

All findings above have executed counterexamples. The 15 existing pure edit tests passed; I did not run the file-writing suite or claim live browser verification.