Reviewed `ef993ef`. **The original counterexamples are fixed. Two new serious defects reproduced.** No files changed.

| Review 15 counterexample | Verdict | Current result |
|---|---|---|
| Second opening bypasses the save and later clears the project | **Fixed** | B and C both waited. A’s eight-storey settings saved, then C remained active. |
| Unanswered save blocks subsequent work, previously partial | **Fixed** | B opened after 60 simulated seconds with a warning, and its regeneration completed. |
| Timeout recovery leaves B’s edits queued indefinitely | **Fixed** | B’s generate request ran immediately. Advancing another simulated day left it completed. |
| Displaced passage piece invents a passing court | **Fixed** | The specified 10 m east, 12 m south move returned no court and a failed court check. The parent reported 629.11 m² and passed. |

Two new findings:

1. **[P1] An outdated timeout resets the active project’s queue and drops an edit.**  
   [study.ts:228](/Users/apple/Desktop/DEV/Multitude/web/src/study.ts:228)

   **Ran:** hold A’s save; request B at 0 seconds and C at 10 seconds. After B times out at 60 seconds, open D at 61 seconds and hold its first edit. At 70 seconds, C’s outdated timeout resets D’s queue before the ticket check runs.

   D’s second edit then starts from the same original option. After both complete, the displayed option contains only the second edit. I confirmed that outcome using real backend service calls. With only one timeout, the control retained both edits.

2. **[P2] Enlarging a valid court falsely fails the court check.**  
   [metrics.py:333](/Users/apple/Desktop/DEV/Multitude/backend/multitude/metrics.py:333)

   **Ran:** generate the three-storey court on a 60 × 60 m site, with 10 m wings, 5 m offset and a 6 m north passage. Scale every mass by 1.1 around `(30, 30)`.

   The passage becomes 72.6 m², exceeding the new 63 m² cutoff. HEAD reports `court_area=None` and “no court”, despite passing the lot and overlap checks. Filling the correctly scaled passage independently gives **1,089 m²**, with **33 m** clear width. The parent returns those correct measures. This also reproduced through the real service commands.

No other new serious defects reproduced in the specified areas.

**Executed:** actual TypeScript hook with mocked React hooks, API responses and controlled timers; parent comparisons; opening-order and late-response controls; real backend geometry and service calls with disk saving disabled; five relevant existing regression functions, all passing.

**Not executed:** a real browser, live network failures, disk save/reload, Rhino, the full test suite, build or eval runner.