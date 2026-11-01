# Multitude demo script (about 5 minutes)

For a live demo or a screen recording. Start the app first:

```sh
uv run uvicorn multitude.api:app --port 8000   # then open http://127.0.0.1:8000
```

Numbers below were checked on 31 Oct 2026 against the code at that time.
Screenshots of each step are in `docs/screens/` (made by `scripts/check.sh --ui`).

## The point in one sentence

From any vacant R6 or R7 lot in New York to building options you can defend: rules read from the
law, numbers that say what kind of number they are, and nothing silently out of date.

## 0. The map of the work (20 s) — `/workflow.html`

Six pages, left to right. Colour says who acts (you, a script, data and rules, a check); the dots
say what works today. Two loops go back to Design: an edit reruns only the affected studies, and
repair proposes the smallest change.

## 1. Site (40 s) — `01-site.png`, `01b-site-picked.png`

- A dark map of 585 vacant R6 and R7 lots across the five boroughs (MapPLUTO), on OpenFreeMap.
- Filter by borough, district, size, city ownership; search "1090 ASHFORD".
- The lot card already shows the zoning maximum. "Vacant in PLUTO does not mean available."
- Press **Study this lot**. (Any lot works: the first pick downloads its surroundings and records
  where they came from.)

## 2. Rules (60 s) — `02-rules.png`

- 1090 Ashford Street: R6, corner lot, two streets measured at about 15 to 20 m: narrow.
- From the Zoning Resolution as amended in December 2024: FAR **2.20** standard; base height
  45 ft, maximum 55 ft; setback 15 ft on narrow streets. Every value shows its section.
- The point to make: PLUTO said FAR 2.43. That is the old pre-2024 figure. The tool now reads the law.
- Toggle **With affordable housing (UAP)**: FAR 3.90, base 65 ft, maximum 85 ft.
- Open **Not encoded yet**: what the rules engine does not do, listed rather than hidden. This lot
  has land more than 100 ft from one street, whose rear-yard rule (23-344) is not encoded, so
  envelope results here read "unassessed" when an option fits.

## 3. Brief (30 s) — `03-brief.png`

- Drag the target to 5,000 m² (about 57 homes at 70 m², 80% net). Save.
- Press **Fill the envelope to this target**.

## 4. Design (90 s) — `04-fill.png`, `04a-viewport.png`, `04g-verb-prompt.png`

- The fill recipe started from the envelope, thinned the wings to 8 m to open the court, used the
  allowed storeys and stopped at 4,999 m². Open **Operations** to read each step.
- The viewport behaves like Rhino: four views, right-drag to rotate, wheel to zoom at the cursor,
  drag an object to move it, window and crossing selection, a gumball, grid snap on a plane lined
  up with the lot, named object snaps. Start typing anywhere and it lands in the command line, with matching commands
  listed. Enter, Space or a right-click repeats the last command.
- Type `SelAll`, then `Notch`: the verb asks its questions in the command line, with its values
  as buttons. Point at a corner and the ghost follows. Click to apply. The verbs are also in a
  panel that floats over the views: the button under the tools opens it.
- **The point of the page:** pick **Court**, then drag **Storeys** or choose several **Passages**.
  The model previews at once, and **Regenerate** keeps it as one undo step, with the notch still
  there, because an option is a recipe plus its edits. The History tray lists them; switch one
  off, change its depth, reorder, take it out.
- Press **Draw**: the massing stays, ready to model on with any command. Pick a recipe again and
  what you drew is still there.
- Watch the numbers at the top while dragging a gumball arrow: they follow the hand (`~`), the
  server confirms on release, and "sun study…" finishes by itself a moment later. Modelling never
  waits for it. Click an arrow instead of dragging it to type an exact distance.
- Ctrl+Shift+click (Cmd+Shift on a Mac) a wall, then drag its arrow to push it. Or a roof, for storeys.
- The repair story: **Court**, 5 storeys, 10 m deep. FAR 3.51 fails, and it breaks the setback.
  **Find the smallest change that passes**: 450 variants in about 9 s, 81 pass; pick one and any
  edits you made stay on it.

## 5. Evaluate (90 s) — `05-evaluate-climate.png`, `05d-...daylight.png`, `05e-...energy.png`, `05f-...comfort.png`, `05b-...facade.png`, `05c-...structure.png`

- **Climate board:** the sun path, each hour coloured by temperature, shows when sun is wanted and
  when it is not. Wind rose by season, each hour of the year, psychrometric chart.
- Climate from NREL's typical-year file for JFK: 2,627 heating degree days, a 7.8 K summer daily
  range, but only 25% of summer night hours below 20 °C. So exposed thermal mass with night
  flushing **fails** here, and the tool says why. It said "unassessed" before it read the file.
- **Daylight:** every wall coloured in 3D, with the same numbers in a table by storey and facing. The
  point to make: annual daylight on a whole building in seconds on a laptop, with no GPU and no trained
  model, within about 3.5 points of strict Radiance on average. Say plainly that it assumes one room type.
- **Energy and comfort:** the same rooms, shaded by the same neighbours. North rooms need the most
  heating; west rooms overheat most. On eight test rooms in open sky, total error against EnergyPlus
  was 2% for heating and 5% for cooling; one room was off by 13%.
- Facade: wall area and direct sun by facing, with the neighbours; overhang, fin, Trombe wall and
  glazing rules, each with conditions, mechanism, what was calculated and what is missing.
- Structure: switch concrete to **CLT**. Only the structure study reruns. Spans, structural depth,
  clear height, cores; lift a block with the `lift` verb and the cantilever check fails.

## 6. Decide (30 s) — `06-decide.png`, `07-decision-sheet.png`

- Options side by side with the same numbers and their failing checks.
- **Decision sheet**: one printable page per option, with plan, numbers, checks, unknowns, sources
  and the alternatives considered. **Bake into Rhino** inside the Rhino panel.

## If asked "how do you know it is right?"

- 222 tests, many with answers worked out by hand; 13 evals (sun position within 0.013° of pvlib;
  the study graph reruns exactly what changed in 6 of 6 cases; edits survive 12 of 12 rebuilds; daylight
  and energy against Radiance and EnergyPlus); a browser check of all six pages that also drags with
  the mouse.
- Eighteen rounds of review by a second model. Round 4 found 22 defects in the zoning work, most
  of them defaults that quietly allowed a bigger building; round 8 found none serious. The later
  modelling rounds found 12, 3, 1, then 8, 4, 5, 3, 2, 1, and stopped by judgement, without an empty
  round. All were reproduced and fixed bar a few old-data cases; the response is in `docs/reviews/`.
- Limits, said plainly: R6 and R7 only, not checked by a zoning professional; one assumed room type for
  daylight and energy, not a certificate; structure by rules of thumb; no wind model; masses are straight
  extrusions (no kernel, on purpose: see D15); nobody but the author has used it yet.
