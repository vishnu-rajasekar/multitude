# Eval report

Commit `b547a11` · 2026-10-28T22:41:17+00:00 · 7 s

| ID | Eval | Measure | Value | Threshold | Result |
|---|---|---|---|---|---|
| E1 | GFA on hand-computed boxes | max relative error | 0.00e+00 | < 1e-6 | pass |
| E2 | Sun position vs pvlib NREL SPA | max |altitude error| deg | 0.0129 | < 0.05 | pass |
| E3 | Shadow length vs trigonometry | max relative error | 0.00e+00 | < 1e-9 | pass |
| E4 | Hard geometric rules on random parameters | share of generated options inside lot, non-overlapping, passages open | 1.0 | = 1.0 | pass |
| E5 | Locks survive regeneration | share of child options with every lock identical and no overlap | 1.0 | = 1.0 | pass |
| E6 | Same rules on three lot shapes | generation coverage (informational) | see detail | report only | pass |
| E7 | Random-search baseline (budget 40, seeds 1-3) | acceptable options per run | see detail | report only | pass |
| E8 | Study graph reruns exactly what changed | cases with exact rerun set | 6/6 | = 6/6 | pass |
| E9 | Sun verdict under +/-20% context heights | amenity verdict unchanged | True | report (flag if it flips) | pass |

## Details

- **E1** 4 cases
- **E2** 1451 daylight samples; mean alt err 0.0033, max az err 0.0231 deg
- **E3** 17 sun altitudes, 20 m column
- **E4** 240 samples, 171 generated (71%), depth screen pass 81%, passages that open the court 37/37, median 1.4 ms per generation
- **E5** 61 parent/child pairs, random parameters, 1 to 2 locks, random floor height
- **E6** 3044460100 court: 4/4 depths; 3044460100 bars: 4/4 depths; 3044480001 court: 3/4 depths; 3044480001 bars: 4/4 depths; 3044520130 court: 0/4 depths; 3044520130 bars: 4/4 depths. Rules were authored with all three lots in view, so this is not a transfer test.
- **E7** 3044460100: acceptable [3, 10, 6], distinct shortlist [2, 6, 6]; 3044480001: acceptable [4, 13, 8], distinct shortlist [3, 6, 6]; 3044520130: acceptable [3, 8, 6], distinct shortlist [3, 6, 5]
- **E8** avg home size: reran ['metrics'], geometry current (expected ['metrics'], geometry current); FAR cap: reran ['metrics'], geometry current (expected ['metrics'], geometry current); max depth 9 m: reran ['metrics', 'strategies'], geometry current (expected ['metrics', 'strategies'], geometry current); no change: reran nothing, geometry current (expected nothing, geometry current); structural system CLT: reran ['structure'], geometry current (expected ['structure'], geometry current); floor to floor 3.2 m: reran ['metrics', 'structure'], geometry stale (expected ['metrics', 'structure'], geometry stale)
- **E9** x0.8: 49%, x1.0: 45%, x1.2: 43%
