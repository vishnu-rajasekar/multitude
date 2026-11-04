# Eval report

Commit `904dcc7` · 2026-11-03T20:27:44+00:00 · 51 s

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
| E10 | Edits survive a change of recipe or floor height | edits still applying after a rebuild | 100% | >= 90%, all listed, same every time | pass |
| E11 | A small edit does not wait for the slow studies | median wait for an edit | 73 ms | < 250 ms (slider preview < 150 ms) | pass |
| E12 | Fast daylight vs strict Radiance | worst lot, mean error per room (points of daylit floor) | 4.9 | < 7, on the current method | pass |
| E13 | Fast energy vs EnergyPlus | total error / total output on 8 rooms (heating / cooling / overheating) | 2% / 5% / 9% | < 10% / < 10% / < 20%, on the current method | pass |

## Details

- **E1** 4 cases
- **E2** 1451 daylight samples; mean alt err 0.0033, max az err 0.0231 deg
- **E3** 17 sun altitudes, 20 m column
- **E4** 240 samples, 167 generated (70%), depth screen pass 86%, passages that open the court 35/35, median 1.3 ms per generation
- **E5** 66 parent/child pairs, random parameters, 1 to 2 locks, random floor height
- **E6** 3044460100 court: 4/4 depths; 3044460100 bars: 4/4 depths; 3044480001 court: 3/4 depths; 3044480001 bars: 4/4 depths; 3044520130 court: 0/4 depths; 3044520130 bars: 4/4 depths. Rules were authored with all three lots in view, so this is not a transfer test.
- **E7** 3044460100: acceptable [2, 7, 6], distinct shortlist [2, 4, 6]; 3044480001: acceptable [3, 10, 7], distinct shortlist [3, 5, 6]; 3044520130: acceptable [2, 6, 5], distinct shortlist [2, 5, 5]
- **E8** avg home size: reran ['metrics'], geometry current (expected ['metrics'], geometry current); FAR cap: reran ['metrics'], geometry current (expected ['metrics'], geometry current); max depth 9 m: reran ['metrics', 'strategies'], geometry current (expected ['metrics', 'strategies'], geometry current); no change: reran nothing, geometry current (expected nothing, geometry current); structural system CLT: reran ['structure'], geometry current (expected ['structure'], geometry current); floor to floor 3.2 m: reran ['metrics', 'structure'], geometry stale (expected ['metrics', 'structure'], geometry stale)
- **E9** x0.8: 49%, x1.0: 45%, x1.2: 43%
- **E10** 12 rebuilds on 3 lots (storeys, depth, floor height); 48 of 48 edits applied; the edit list kept in 12 of 12; same geometry on repeat in 12 of 12. Any edit not applied says why in the trace.
- **E11** 15 moves on a court option: edit 73 ms, slider preview 16 ms; the studies that follow take 1759 ms more, in the background. Before this split the designer waited for all of it.
- **E12** 3044460100 court: 4.1 pts, no mask 17.2, same verdict 90%; 3044460100 bars: 4.9 pts, no mask 15.5, same verdict 92%; 3044480001 court: 3.2 pts, no mask 16.9, same verdict 100%; 3044480001 bars: 2.8 pts, no mask 11.8, same verdict 100%; 3044520130 bars: 2.3 pts, no mask 7.3, same verdict 81%
- **E13** EnergyPlus 2.3 s a room; fast 0.52 s for all 8. Worst room: heating 9%, cooling 13%, overheating 31%. Open sky, no ground contact. One factor (glass at low sun angles, 0.85) was set on these same rooms.
