**All three counterexamples are fixed. One new P2 regression remains.** Reviewed `fd81b88..f74e2a1`; no files modified.

| Item | Verdict and confirmation |
|---|---|
| Delayed studies answer | **Fixed.** Replayed backend snapshots through the hook with React/ReactDOM. Releasing the old passing result at 14 m preserved the newer failing result at 8 m. The baseline incorrectly restored 14 m. |
| A→B→A | **Fixed.** Held A’s first edit, queued another, opened B, reopened A, then released the reply. Neither abandoned edit replaced the reopened selection. New edits and studies worked afterward. |
| Refused wall push | **Fixed.** Backend refused the L-shaped plan’s −12 m push. The engine retained the picked wall at x=10, restored its arrow, and the next accepted +1 m push moved that wall to x=11. |
| `briefRev` retries | **No endless retry found under finite changes.** Four invalidations caused five requests, then settled with no pending work or timers. A refused brief update also settled. |
| Stale `openSession` callbacks | **New defect confirmed below.** Ordinary first edits and studies after opening or starting passed. An older study callback can strand the new project’s studies. |
| `subWaiting` | **No live missing-arrow defect found in current navigation.** Acceptance, refusal and repicking released waiting. A skipped queued edit leaves its abandoned engine waiting, but Site navigation unmounts that viewport; the routing lifecycle control confirmed a fresh engine with a visible arrow. |

1. **P2: An abandoned study callback can strand the first studies after opening another project.**  
   [study.ts:170](/Users/apple/Desktop/DEV/Multitude/web/src/study.ts:170), [study.ts:149](/Users/apple/Desktop/DEV/Multitude/web/src/study.ts:149), [study.ts:89](/Users/apple/Desktop/DEV/Multitude/web/src/study.ts:89)

   **Executed counterexample:** hold A’s studies reply; open B; accept B’s first edit, scheduling its studies; release A’s reply before B’s timer fires.

   A’s completion calls its old `studySoon`, replacing B’s timer. That callback reads B’s current project and option refs and requests B’s studies, but retains A’s `openSession`. It therefore discards B’s successful response. Because the shown option ID has not changed during that request, no further refresh is scheduled.

   **Observed:** B’s edit remained visible, `pending` remained `["solar"]`, and the timer queue was empty. The identical sequence cleared pending work at the round-9 baseline.

Checks ran against the TypeScript source with installed React/ReactDOM, controlled responses and timers, a minimal DOM, and an engine harness with rendering stubbed. Backend controls ran in memory with saving disabled. **No live-browser test was run.** The production navigation assessment for `subWaiting` combines source reasoning with the routing lifecycle harness.