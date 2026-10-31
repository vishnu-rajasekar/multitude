# Codex review, round 19: daylight, energy, comfort and climate charts

Read-only review of commit HEAD against its parent. New code: `backend/multitude/daylight.py`,
`energy.py`, `performance.py`, the charts part of `climate.py`, `scripts/daylight_bench.py`,
`scripts/energy_bench.py`, `web/src/pages/ClimateCharts.tsx`, `RoomsView.tsx`, `EvaluatePage.tsx`,
and claims in `docs/SIMULATION_RESEARCH.md` and `docs/CASE_STUDY.md`.

Try to break the physics and the claims, not the style. Reproduce before reporting where you can
(you can run Python with `uv run python`, but do not write to the repo). Questions:

1. Sky mask: are patches, sample directions and ordering consistent with Radiance's Tregenza/Reinhart
   (`h=r1`, `u=+Y`) and with `gendaymtx`? Any orientation, sign or off-by-one error? Can a real
   massing make a wrong mask (holes in plans, lifted masses, solids below, rays starting inside)?
2. `annual_lux`: is the treatment of blocked patches sound? Hours and time zone: is row 0 of the
   sky matrix what `_occupied` assumes? Is EPW time handled correctly in the charts?
3. Benchmark honesty: does `daylight_bench.py` really measure what the docs claim? Any way the fast
   and reference runs share an error or the sample flatters the method (rooms, grid, `pick_rooms`)?
4. Energy: compare `simulate` line by line with ISO 13790 annex C. Are the precomputed coefficients
   (a, p, x, y, dp, k) algebraically right? Is the setpoint solution right? Is the warm-up right? Is
   `adaptive_limit` right for ASHRAE 55? Does `window_sun` count anything twice or leave anything out?
5. `place_rooms`: wall areas, weights, top and bottom flags, spacing. Could an option mislead (e.g.
   levels with different floor heights, stacked or lifted masses)?
6. Study graph: is `performance` keyed on everything it reads, and stale when it should be? Do
   deferred runs, reused runs from a parent, saved project size, and old projects all behave?
7. Claims: does any sentence in the two docs or the UI overstate what was measured or checked?

Report findings ranked P1, P2, P3, each with file:line, a concrete failure and, if you ran it, the
result. Say which areas you checked and found sound. Write plainly; no em dashes.
