## Verdicts

Reviewed only `839fb4f..aa0be25`. Two medium issues remain: court measurement with wide passages, and overlapping option selections.

| Round-2 item | Verdict | Evidence |
|---|---|---|
| Finding 5: court check after locks | partial | Final geometry is checked, but passage closing can still erase a valid court. See finding below. |
| Finding 9: project create/load race | fixed | `App.tsx` numbers both requests and checks the ticket before installing project state. |
| Finding 11: restore selected option | partial | Sequential selection now saves and reloads correctly. Overlapping selections can leave saved and displayed options different. |
| New: narrow courts erased | partial | The 12 m court controls pass with 4–10 m passages, but fail with 11.5–14 m passages. |
| New: shadows omit courtyard walls | fixed | Both paths sweep interior rings. The 400 point-step regression comparisons passed. |
| New: locked facade quantities change | fixed | Facades now use physical elevation bands. The locked-height regression passed. Additional raised, overlapping-solid controls gave the expected bands and wall area. |
| New: height changes have zero disruption | fixed | `volume_difference` integrates across physical elevations. A 12→16 m control returned 8,000/24,000 m³, or one-third disruption. |
| New: sheets conceal execution errors | fixed | Payloads expose execution state and error text; the sheet renders both separately from freshness. Alternative summaries include errors, stale and missing studies. Regression passed. |
| Overclaim: “every async result” guarded | fixed | Response wording now names the guarded operations and describes project request tickets separately. |
| Overclaim: selected option restored | partial | Correct for sequential use; overlapping selections still break the guarantee below. |
| Overclaim: every finding has a regression test | fixed | The introduction now distinguishes tests from inspection, browser checks and builds. |

## New findings

### Medium: wide passages still erase valid courts during measurement

**File:** [backend/multitude/metrics.py:215](/Users/apple/Desktop/DEV/Multitude/backend/multitude/metrics.py:215)

**Problem:** Buffering by half the passage width plus 0.25 m can fill the court itself. Shrinking afterward cannot recover it. This is a remaining round-2 defect.

**Evidence:** On a 32 × 32 m site with 10 m wings, generation successfully opens an 11.5 m passage beside the 12 × 12 m court. Metrics then return `court_area=None` and fail `court_width`. Passage widths of 12 and 14 m also fail. Widths of 4, 6 and 10 m preserve the expected 144 m² court.

**Suggested fix:** Close only the actual passage opening using its geometry, rather than buffering the whole footprint. Add controls where passage width approaches or exceeds court width.

### Medium: overlapping selections save a different option from the displayed one

**File:** [web/src/App.tsx:122](/Users/apple/Desktop/DEV/Multitude/web/src/App.tsx:122)

**Problem:** Each click independently fetches an option and saves its selection. The guard checks only project identity. Comparison buttons remain enabled during requests.

**Evidence:** A controlled execution of the actual `openOption` function clicked A then B, saved A then B, and completed B’s fetch before A’s. Final state was `saved="B", shown="A"`. Reload therefore restores B while the screen had shown A. `service.select` correctly saves each individual call, but provides no ordering protection.

**Suggested fix:** Serialize selection operations and ignore superseded view responses, or enforce selection ordering on the server.

No additional confident defects were found in the changed height-band, volume-difference, shadow or sheet error-display code.

## Checks run

- Direct pytest: **28 passed, 10 setup errors** because the sandbox denied temporary storage.
- Reran those 10 functions with in-memory serialization: **10 passed**. Disk persistence was not verified.
- All nine eval functions: **passed**, with persistence and report writes disabled.
- TypeScript check: **passed**, using `--noEmit --incremental false`.
- Additional controls covered wide passages, physical volume changes, raised overlapping solids and overlapping selection responses.
- No browser interaction, production build or live Rhino checks.
- Modified no files. Excluded the untracked `backend/multitude/facade_sun.py` from review.