Reviewed HEAD `05f231d`. No files changed.

| Counterexample rerun | Verdict | Result |
|---|---|---|
| An outdated opening timeout resets D’s queue and loses an edit | **Fixed** | Repeated the B/C/D timing sequence with controlled timers. D retained both edits. The parent lost the first. |
| Scaling the court by 1.1 falsely fails its check | **Fixed** | HEAD returned **1,089 m²**, **33 m** clear width and a passing check, matching the independent calculation. The parent failed. |

**One new serious defect: older saved options can show a false passing court.**  
[metrics.py:335](/Users/apple/Desktop/DEV/Multitude/backend/multitude/metrics.py:335)

**Counterexample run:** using the parent’s code, generate the three-storey court on a 60 × 60 m site, with 10 m wings, 5 m offset and a 6 m north passage. Move `court.wing.N1.a` 10 m east and 12 m south. Serialize and reload that option in memory, then read it through HEAD’s HTTP handler.

The parent reports **no court** and fails the court check. HEAD reports **629.11 m²**, **18.04 m** clear width and a **pass**, with metrics marked current. Independent checks found no enclosure, including after filling the recorded passage.

Older options lack the new `pieces_m2` field. HEAD treats its absence as permission to insert **184 m²** of filler, despite the recorded passage being only **60 m²**.

No other new serious defects reproduced.

**Executed:** actual TypeScript hook with mocked React, API responses and timers; real backend geometry, service commands and an in-process HTTP read; parent comparisons; six existing regression functions, all passing; transformation and cache checks. Disk saving was disabled.

**Did not execute:** a real browser, live network failures, actual disk save/reload, Rhino, the full test suite, build or eval runner.