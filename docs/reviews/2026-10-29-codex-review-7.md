## Verdicts

Reviewed only `aa27b64..HEAD` (`7caf7b0`), read-only. **One serious integration issue remains.** No other serious defects found in the scoped changes.

| Item | Verdict | Evidence |
|---|---|---|
| F1: batched brief/edit responses | **Fixed** | Reran the actual hook with installed React/ReactDOM and deferred responses in a minimal DOM harness. The same batched sequence finishes on A at the baseline and correctly preserves edit B at HEAD. |
| F2: walls between setback stations | **Partial** | Both original placements, X = 0.6–1.4 m and 0.4–1.2 m, now fail, requiring approximately 5.2 m clearance. Saved results can retain the old pass as current. See N1. |
| F3: permissive coverage interpretation | **Partial** | Fresh analysis changes the original 50 × 80 m counterexample from definite failure to unassessed. Resolving the frontage still gives a coverage pass. Saved zoning retains the old bound. See N1. |
| Fill coverage fix | **Fixed** | Reran the 20 × 50 m corner-lot control. Each portion meets its coverage limit; the worst coverage-to-limit ratio is approximately 0.9984. The final trace correctly reports success. This fix predates `aa27b64`, so it is verification of the requested baseline behavior. |

## New findings

**N1. High: saved projects bypass the new zoning checks**

**File:** [zoning.py:470](/Users/apple/Desktop/DEV/Multitude/backend/multitude/zoning.py:470), [zoning.py:585](/Users/apple/Desktop/DEV/Multitude/backend/multitude/zoning.py:585). The unchanged version declaration is at [zoning.py:37](/Users/apple/Desktop/DEV/Multitude/backend/multitude/zoning.py:37).

**Problem:** The permissive coverage bound and setback algorithm changed, but `ADAPTER_VERSION` remains `zoning/0.2.0`. Project loading therefore skips zoning migration. The metrics version also remains unchanged, so cached results can remain current and be reused.

**Evidence:** Loaded the baseline implementation in memory, calculated the original F2 result, serialized and restored its project, then ran HEAD’s migration, freshness and refresh functions. Migration did nothing, freshness reported metrics as current, and refresh reused the old envelope **pass**. A fresh HEAD calculation returns **fail**.

For F3, serialized baseline zoning likewise survives migration. Even recalculating coverage against that saved zoning returns **fail**, while freshly analysed HEAD zoning returns **unassessed**.

**Suggested fix:** Advance the zoning adapter version so saved analyses migrate and their changed zoning hashes invalidate dependent metrics. Verify both counterexamples through serialization, migration and refresh, ensuring old verdicts become stale or are recomputed.

## Checks run

- **77 pytest tests passed**, including the setback and fill regressions. **21 tests requiring temporary files were deselected** because the sandbox blocks writes.
- Reran F1 against baseline and HEAD, both original F2 placements, F3’s ambiguous and resolved frontages, and the fill corner-coverage control.
- Reproduced N1 using serialized snapshots in memory. Actual disk persistence was not tested.
- TypeScript checking without output, backend schema drift, changed Python lint and committed-diff whitespace checks passed.
- No files modified. Pre-existing workspace changes remained untouched.