# Multitude demo script (about 4 minutes)

For a live demo or a screen recording. Start the app first:

```sh
uv run uvicorn multitude.api:app --port 8000   # then open http://127.0.0.1:8000
```

## The point in one sentence

Multitude takes a real NYC lot and a residential brief to authored massing options, and every number
says what kind of number it is, what it rests on, and when it stops being true.

## 1. Site (30 s)

- Three vacant, city-owned R6 lots in East New York, from MapPLUTO 26v2 and NYC building footprints.
- Point at the site cards: area from the lot polygon, PLUTO's own figure beside it, and the note
  "Vacant in PLUTO does not mean available".
- 450 Egan Street shows "court ✕ fail": a 10 m perimeter court does not fit a 28 m deep lot. The tool
  says so instead of drawing something wrong.

## 2. Generate and read the evidence (60 s)

- On 1090 Ashford Street (the L-shaped lot), Generate a perimeter court, 5 storeys, 10 m deep.
- Right panel: FAR 3.51 is a **fail** against the declared cap of 2.43 (screenshot `02-court.png`).
  Hover the small tags: `geom` (geometry), `decl` (declared input), `rule` (rule of thumb), `calc`
  (calculation). Height is **unassessed**, not passed: no height limit is declared.
- Sun on open ground: clear-sky direct sun on a 2 m grid with the real neighbours, checked against
  pvlib to 0.013 degrees. 21 March: 58% of open ground gets 2 h or more.
- Strategies: conditions → action → mechanism → next check. Thermal mass and Trombe wall stay
  **unassessed** because there is no weather file yet. Say that this is deliberate.

## 3. Repair (40 s)

- Click "Repair: nearest passing variant, keep locks" (`02b-repair.png`).
- It searched all 450 variants in a declared neighbourhood in about 4 s. Because the search is
  complete, it could truthfully say "none exists" if that were the case.
- Pick the top result: 4 storeys, 9 m deep, south wing stepped down one storey. FAR 2.42 passes,
  and open ground with 2 h+ of direct sun rises from 58% to 78% (`02c-repaired.png`). The repair
  improved direct sun on the court as a side effect (sun, not daylight), and the study shows it.

## 4. Develop with a lock (40 s)

- Lock one wing (□ lock). Switch the family to parallel bars. "Regenerate, keep locks"
  (`03-develop-locked.png`).
- The locked wing stays exactly as it was (footprint, storeys, height); bars are fitted around it.
  "Locked masses unchanged ✓ pass" is a real check, not a colour.
- The note under the studies says why each study reran.

## 5. Change the brief (30 s)

- Change "Avg home" from 70 to 85 m², Apply.
- Only metrics reran. Solar and strategies were reused, and the app says why. That is the study
  graph: each result is keyed on exactly the inputs it reads.

## 6. Compare and record (30 s)

- Add options to the compare tray (`04-compare.png`).
- Decision sheet: a printable record with plan, evidence, unknowns, sources with checksums and the
  alternatives considered (`06-decision-sheet.png`).

## 7. Rhino (30 s)

- In Rhino 8, run `Multitude`: the same React app in a dockable panel. Generate, then "Bake to
  Rhino": closed solids on named layers, each carrying its Multitude ID (`05-rhino-bake.jpg`).
- One geometry source (the Python backend) for browser and Rhino, so they cannot disagree.

## If asked "how do you know it works?"

- 32 tests, including control cases worked out by hand and 11 regression tests from an independent
  Codex review (15 findings, all reproduced and fixed: `docs/reviews/`).
- 9 evals tracked over time (`evals/report.md`): sun position vs pvlib, shadow trigonometry, lock
  survival, hard geometry rules on random parameters, exact staleness of the study graph, and
  whether the sun verdict flips under ±20% neighbour heights.

## Honest limits to state

- Zoning is not encoded: the FAR cap is a declared PLUTO field. No height, setback or yard rules.
- Sun is clear-sky geometry only; no daylight, energy or comfort.
- Rules were written with all three lots in view, so this is not a transfer test.
- No user testing yet.
