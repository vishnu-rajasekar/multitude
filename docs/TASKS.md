# Multitude task ledger

Status as of 28 Oct 2026, 09:20 GMT. Owner "Claude" means Claude Code in this repo. Codex is the
reviewer for now (no live channel; reviews are run with the Codex CLI and recorded in
`docs/reviews/`).

| ID | Task | Owner | Status | Evidence / notes |
|---|---|---|---|---|
| MT-01 | Workspace and foundation | Claude | done | Own git repo, layout, uv + pnpm, check script, pre-commit hook |
| MT-02 | NYC parcel/context sample | Claude | done | `docs/DATA_REGISTER.md`; 3 candidates; raw files with checksums |
| MT-03 | Shared contracts and experiment spec | Claude | done, needs review | `contracts.py`; Codex review pending |
| MT-04 | Authoritative geometric metrics | Claude | done, needs review | control-case tests, eval E1 |
| MT-05 | Reference options and smallest grammar | Claude | done, needs review | court + bars families, 8 operations, locks; evals E4, E5 |
| MT-06 | Static UI composition | Claude | done | superseded by the working app |
| MT-07 | Close M0 and re-estimate | Claude | done | see `docs/STATUS.md` |
| MT-08 | Browser-to-backend slice | Claude | done | load site, change parameter, generate, metrics, compare, autosave/reload |
| MT-09 | Solar and passive/EWS study | Claude | in progress | solar done, checked and reviewed; facade sun pending |
| MT-10 | Portfolio demo and decision sheet | Claude | sheet done; demo write-up next | `/sheet.html`; `test_sheet.py` |
| MT-11 | Rhino Python client | Claude | done | verified in live Rhino 8 |
| MT-12 | Rhino dockable panel (C#, hosts the web app) | Claude | done (macOS), fixes pending live test | first build verified live; review fixes built, need Rhino restart to test |
| MT-13 | Codex review of the repo | Codex (run by Claude) | 3 rounds done, all findings fixed | `docs/reviews/` |
| MT-14 | Design repair (minimal change keeping locks) | Claude | done | `service.repair`, `test_repair.py` |
| MT-15 | Facade sun per elevation | Claude | done | `facade_sun.py`, `test_facade_sun.py`; used by strategies R1, R2, R6 |
| MT-16 | Macro workflow chart (7 pages: Site, Rules, Brief, Massing, Studies, Compare, Object) | Claude | done, awaiting user review | `/workflow.html`; data in `web/src/workflow/data.ts` |
| MT-17 | Site page: dark city map, filters, pick a lot | Claude | proposed | after user agrees the workflow |
| MT-18 | Rules page: zoning envelope and maximum floor area from the Zoning Resolution (City of Yes) | Claude | proposed | every limit with its section; declared until checked against the text |
| MT-19 | Brief page: target floor area up to the maximum | Claude | proposed | |
| MT-20 | Massing with spatial verbs (Operative Design) | Claude | proposed | start with verbs that keep prisms; true 3D verbs need a solid kernel |
| MT-21 | Browser 3D viewport (three.js) for hand-placed masses | Claude | proposed | replaces the wish for a Rhino viewport in the browser; see D11 |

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
