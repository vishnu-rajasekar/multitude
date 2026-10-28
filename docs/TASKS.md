# Initial Multitude task ledger

All tasks below are **unstarted** at handoff. Owner labels are suggestions, not claims that an agent is active. Claim tasks explicitly in the destination repository.

| ID | Task | Suggested owner | Dependencies | Acceptance |
|---|---|---|---|---|
| MT-01 | Inspect workspace and establish minimal project foundation | Codex | None | Existing work/instructions preserved; environment and setup decisions recorded; canonical docs and ownership in place. |
| MT-02 | Verify a bounded NYC parcel/context sample | Codex | MT-01 | Actual source metadata and access tested; three candidate sites identified; one usable sample with units/CRS/identifiers/dates and limitations. |
| MT-03 | Review shared contracts and specify the architectural experiment | Claude | MT-02 findings, with preliminary review possible earlier | Concrete site/programme/design/study contract review; hard/soft/locked/unknown semantics; proposal for two reference massings and acceptance cases. |
| MT-04 | Establish authoritative geometric metrics | One assigned implementer | MT-02, MT-03 | Known area/FAR/coverage examples, overlap handling and meaningful invalid/missing-data cases pass; frontend contract agrees. |
| MT-05 | Author two reference options and the smallest grammar | One assigned implementer, reviewed by the other | MT-03 | Convincing layouts on the prepared site; explicit operations, parameters, preserved decisions and rule applicability. |
| MT-06 | Prepare static UI composition | One assigned implementer | MT-03 | White background, monospaced text, map/model area, brief controls, comparison and short explanations using real sample content. |
| MT-07 | Close M0 and re-estimate | Codex, with Claude review | MT-02–MT-06 | Dataset, contracts, references and next-slice scope agreed; findings and remaining risks recorded; no unsupported completeness claims. |
| MT-08 | Build the first executable browser-to-backend slice | Unassigned | MT-07 | Load site, change parameter, generate/update option, show metrics, compare two options and save/reload reproducibly. |
| MT-09 | Add bounded solar and passive/EWS study | Unassigned | MT-08 | Defined evaluator checked with controls; small source-linked strategy catalogue; actual affected findings update or become stale. |
| MT-10 | Evaluate and prepare the portfolio demonstration | Unassigned | MT-09 | Baseline comparison, failure/sensitivity evidence, user task feedback and an illustrated export/case study. |

## Task record template

```text
ID:
Status: unstarted | claimed | in progress | review | done | blocked
Owner:
Branch/worktree:
Goal:
Inputs and dependencies:
Files owned:
Files explicitly shared, with coordination rule:
Acceptance criteria:
Implementation notes:
Checks actually run and results:
Reviewer and findings:
Open questions / missing evidence:
Next action:
```

## Review handoff template

```text
From / to:
Task and commit/files to review:
Design or contract question:
What changed:
Evidence available:
Known limits:
Requested output:
Files the reviewer may edit:
```

Optional independent work should not create competing definitions of units, metrics or state. Agree on the contract first, then assign implementation boundaries.
