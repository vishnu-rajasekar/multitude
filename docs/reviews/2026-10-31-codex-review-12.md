Reviewed `49e64d8`. Found eight defects, ranked by severity. No files changed.

1. **[P1] Draw can erase hand-drawn work on the next generation.**  
   [_start_of](/Users/apple/Desktop/DEV/Multitude/backend/multitude/service.py:220) clears all edits when its fallback keeps the finished geometry. Subsequent recipe generation discards that base.  
   **Ran:** court depth 10 m → lock a wing → depth 12 m → add a box → Draw → generate Court again. Draw preserved the geometry but changed the edit list from `['drawn']` to `[]`. Generating removed the box.

2. **[P1] Locking after Draw overwrites the unlocked option and breaks undo.**  
   [Manual option IDs](/Users/apple/Desktop/DEV/Multitude/backend/multitude/edits.py:350) use only geometry when there are no edits. Locks and recipe settings can therefore change without changing the ID.  
   **Ran:** generate Court → Draw → lock a wing. Both manual options received `opt-f78ddcfab2`. The stored unlocked option was overwritten, and the locked option became its own parent. The frontend records no undo step when IDs match.

3. **[P2] Two passages make a valid court fail its width check.**  
   [Metrics](/Users/apple/Desktop/DEV/Multitude/backend/multitude/metrics.py:317) closes only the first passage before measuring the court. Another passage leaves the outline open.  
   **Ran:** lot `3044480001`, depth 10 m. One north passage produced a measured width of about 17.04 m and passed. North plus south, and north plus east, both produced `court_area=None` and “no court” failures. Both passages were successfully built.

4. **[P2] Locking a preview preserves the old geometry.**  
   [saveLocks](/Users/apple/Desktop/DEV/Multitude/web/src/study.ts:426) installs the new locks before saving the preview. That save therefore locks geometry copied from the older option.  
   **Ran:** preview eight storeys from a saved five-storey court, then lock a wing. Both queued generation requests included the lock. The final locked wing had five storeys despite showing eight immediately before locking.

5. **[P2] Choosing Draw discards an uncommitted preview.**  
   [pickFamily](/Users/apple/Desktop/DEV/Multitude/web/src/pages/DesignPage.tsx:96) commits the manual family without first keeping the preview. The backend takes its base from the saved parent’s settings.  
   **Ran:** saved five-storey court → preview eight storeys → Draw, including with the preview reply delayed. The generated manual option returned to five storeys.

6. **[P2] Switching projects can cancel the promised save when leaving Design.**  
   [go](/Users/apple/Desktop/DEV/Multitude/web/src/study.ts:197) queues `keepShown`, but opening another project changes the session and cancels queued work.  
   **Ran:** hold a six-storey generation request open → preview eight storeys → leave for Site → open project B → release the first request. The eight-storey save was never sent. Project A retained six storeys.

7. **[P2] View keys can corrupt a hidden camera after maximising another view.**  
   [navKey](/Users/apple/Desktop/DEV/Multitude/web/src/viewport/engine.ts:1697) uses `active`, while maximising through a tab does not update it. Hidden views have zero height, causing division by zero during panning.  
   **Ran:** Perspective active → maximise Top → Shift+Right. Perspective’s position and target became `[NaN, NaN, NaN]`. Page Up also zoomed the hidden Perspective instead of Top.

8. **[P2] Moving an object can leave it unavailable for object snapping.**  
   [snapData](/Users/apple/Desktop/DEV/Multitude/web/src/viewport/engine.ts:1013) excludes moving objects, but [releasing the drag](/Users/apple/Desktop/DEV/Multitude/web/src/viewport/engine.ts:1274) does not invalidate that cached result.  
   **Ran:** move one box with repeated pointer events at the same snapped position, release, then supply an identical server confirmation. Its snap-point count remained zero. Clearing the cache restored 18 points.

**Executed:** 45 existing tests, all passing; E4’s 240 samples, passing; additional Python and Node counterexamples. Node checks used real hook and engine methods with mocked React hooks, transport and renderer setup. Draw reload checks used in-memory JSON round trips. Top, Front and Right drag results, including multiple selection and Alt-copy, agreed with backend replay.

**Not executed:** the full test suite, full eval runner, build, browser interaction tests, disk reloads or live Rhino.