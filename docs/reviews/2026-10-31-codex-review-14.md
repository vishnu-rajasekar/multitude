Reviewed `53f374d`. No files changed.

| Review 13 defect | Verdict | Rerun |
|---|---|---|
| Regenerate removes a pending lock | **Fixed** | Requests retained `[]`, `[wing]`, `[wing]`. |
| Draw deletes edits on an out-of-date option | **Fixed** | After JSON reload and a floor-height change, Draw kept `['drawn']`; Court regeneration retained the box. |
| Eight-second timeout drops a promised save | **Fixed** | Opening B waited beyond eight seconds; A saved eight storeys before B opened. |
| Replacing a passage piece loses the court measure | **Partial** | Newly generated options measured 1,600 m² correctly. The saved equivalent without `gap` still returned `None` and failed the court check. |

New defects, ranked by severity:

1. **[P1] An old lock reply corrupts the next project’s lock counter.**  
   [study.ts:461](/Users/apple/Desktop/DEV/Multitude/web/src/study.ts:461)

   **Ran:** hold A’s lock save → open B → release A’s reply. B’s reset counter became **−1**. Opening a locked option in B then displayed `[]` while the saved option contained `[wingB]`. Regenerate sent `[]`, removing that lock without an unlock action.

   In another run, a refused lock remained displayed because the negative counter also prevented rollback. Completed-request controls returned to zero normally; I did not reproduce a counter stuck above zero.

2. **[P2] A save that never settles blocks every later project opening indefinitely.**  
   [study.ts:208](/Users/apple/Desktop/DEV/Multitude/web/src/study.ts:208)

   **Ran:** leave Design with a preview save held unresolved → request B → request C → advance controlled time by one day. Both openings remained pending, A stayed active, and neither project request was sent.

   Removing the timeout preserves slow saves, but provides no recovery from an unresolved request. The parent commit opened B after eight seconds in the same controlled case.

3. **[P2] The recorded gap stays behind when the designer moves the court.**  
   [metrics.py:324](/Users/apple/Desktop/DEV/Multitude/backend/multitude/metrics.py:324)

   **Ran:** on a 60 × 60 m site, generate a three-storey court with 10 m wings, a 5 m edge offset and a north passage → move every mass 2 m east.

   Court area changed from **900 m² to `None`**. The lot, overlap, depth and FAR checks passed. Using the older measurement path on the identical edited geometry returned **900 m²**. Rotating the whole court also reproduced the failure.

4. **[P2] Regeneration can reuse the wrong court result after adding the recorded gap.**  
   [metrics.py:324](/Users/apple/Desktop/DEV/Multitude/backend/multitude/metrics.py:324), [graph.py:35](/Users/apple/Desktop/DEV/Multitude/backend/multitude/graph.py:35)

   **Ran through service commands:** JSON-reload an older option without `gap`, with a renamed and locked passage piece → calculate its studies → regenerate.

   Regeneration recorded the gap but reused the earlier **`None`** court area. A direct calculation returned **665.37 m²**. Geometry was identical, so the cache treated the result as reusable. Its inputs omit the gap that metrics now reads.

5. **[P2] Reading a larger project holds up edits while checking every saved option.**  
   [api.py:174](/Users/apple/Desktop/DEV/Multitude/backend/multitude/api.py:174)

   **Ran:** generate 1,000 distinct recipe options and their actual deferred studies in memory, then read the project while submitting an edit. The approximately 2.5 MB project read held the lock for **1.55 seconds**. The concurrent edit took **1.62 seconds**, versus **0.048 seconds** alone.

   No deadlock reproduced. The new lock covers all option serialization and freshness calculations, so the delay grows with saved options.

**Executed:** all four counterexamples; additional stale-option lock, passage-building, trace-size and opening-order controls; **60 existing test functions passed** with disk saving disabled. Frontend checks used the actual hook with mocked React hooks, transport and timers. Backend checks used real geometry, service, study-graph and API functions, including concurrent HTTP reads.

**Not executed:** three disk-dependent tests, the full suite, build, eval runner, real browser interactions, live server/network failure, disk save/reload or Rhino. An opening race also reproduced on HEAD’s parent, so I excluded it from the new findings.