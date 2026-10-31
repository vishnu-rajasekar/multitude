Reviewed `9c8a6b0`, read-only. Four original defects are fixed; one is partial. I reproduced three new regressions.

| Original counterexample | Verdict | Rerun result |
|---|---|---|
| Late lock reply corrupts B’s counter | **Fixed** | Counter stayed at zero; B retained `[wingB]` through regeneration. Refusal rollback also worked. |
| Unanswered save blocks project opening | **Partial** | B opened after 60 simulated seconds with a warning, but its edits remained blocked behind A’s save. |
| Moving or rotating the court loses its measure | **Fixed** | Translation retained 900 m²; rotation returned approximately 900 m². |
| Adding a gap reuses the wrong cached result | **Fixed** | With identical geometry, adding the gap reran metrics and changed `None` to 665.37 m². |
| Large project read holds up edits | **Fixed** | A 1,000-option HTTP read returned 200 in 2.05 seconds; the concurrent edit completed before it finished. |

The recorded old-data limitation remains: a saved option without a gap, with a renamed passage piece, returns `None` until regeneration.

New defects, ranked by severity:

1. **[P1] A second opening bypasses the save wait, loses promised settings and can clear the active project.**  
   [study.ts:212](/Users/apple/Desktop/DEV/Multitude/web/src/study.ts:212)

   **Ran:** hold A’s four-storey save → preview eight storeys → leave Design → request B → request C → release A’s earlier save.

   C opened immediately because the first opening had cleared `leaving.current`. The queued eight-storey save was discarded without sending a request. When B’s older opening resumed, it reset the project before checking whether it was still wanted. The final project and view were empty.

   **Parent control:** both openings waited, eight storeys were saved, and C remained active.

2. **[P2] Timeout recovery opens another project but leaves its edits blocked indefinitely.**  
   [study.ts:214](/Users/apple/Desktop/DEV/Multitude/web/src/study.ts:214), [study.ts:142](/Users/apple/Desktop/DEV/Multitude/web/src/study.ts:142)

   **Ran:** leave A with its save unresolved → open B after the minute → regenerate B → advance controlled time by one day.

   No generate request for B was sent. `saving` remained true. B’s work still uses the queue chained behind A’s unresolved request.

3. **[P2] The passage fallback can invent an enclosure and pass the court check.**  
   [metrics.py:329](/Users/apple/Desktop/DEV/Multitude/backend/multitude/metrics.py:329)

   **Ran:** on the 60 × 60 m site, generate the three-storey court with 10 m wings, 5 m offset and a 6 m north passage. Move `court.wing.N1.a` 10 m east and 12 m south using a replayed edit.

   The fallback inserted **184 m²** of imaginary solid between the displaced pieces, versus the recorded **60 m²** passage. It reported **629.11 m²** of court and **18.04 m** clear width, passing the court, lot and overlap checks. The actual footprint, including when the recorded passage was filled, had no enclosure. The parent returned `None`. The convex hull closes an opening beyond the passage itself.

No other new serious defects reproduced in the named areas. Identical reruns reused metrics, E8 passed **6/6**, and a captured project snapshot stayed unchanged through subsequent edits, brief changes and study updates.

Executed: the actual TypeScript hook with mocked React hooks, transport and timers; real backend geometry, service and graph functions; concurrent HTTP reads; five relevant existing regression functions; and E8. Persistence was disabled. I did not run a real browser, live network failures, disk save/reload, the full suite, build or full eval runner. No files changed.