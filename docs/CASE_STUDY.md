# Multitude: from a city lot to a building you can defend

*Portfolio case study, draft of 28 October 2026. Every number below was produced by the code in
this repository on that date and can be rerun.*

## The problem

Early housing feasibility is usually a massing model, a spreadsheet and a zoning memo that drift
apart. A designer changes the model; the area schedule, the zoning check and the sun study are
now out of date, and nobody can say which numbers are still true.

Multitude keeps them together. It takes a vacant New York lot and a brief, builds the zoning
envelope from the text of the law, lets the designer shape options by hand or by named
operations, and studies each option for zoning, sun, climate, facade and structure. Every number
says where it came from, and when an input changes it says exactly which results are no longer
current.

## How it works (six pages, one study)

1. **Site.** A dark citywide map of 585 vacant lots in R6 and R7 districts (NYC MapPLUTO). Picking
   a lot downloads its surroundings and records the source, time and checksum of each file.
2. **Rules.** FAR, base and maximum heights, setbacks, rear yards and lot coverage, read from the
   Zoning Resolution as amended by City of Yes (December 2024). Each limit shows its section.
   Street widths, which the city data does not hold, are measured from the lot polygons.
3. **Brief.** A target floor area under the zoning maximum, and the programme values the rules use.
4. **Design.** A Rhino-like 3D viewport (four views, gumball, snaps, command line) and ten spatial
   verbs from *Operative Design* (Di Mari and Yoo): notch, carve, lift, shift, puncture and others.
   Recipes and a repair search sit alongside. Every edit is a new option with every study rerun.
5. **Evaluate.** Climate from a typical-year weather file, sun on ground and walls with the
   neighbours, facade strategies, and a structure screen (spans, depth, clear height, cores).
6. **Decide.** Options side by side, a one-page decision sheet, and a bake into Rhino through a
   dockable panel that hosts the same app.

## One worked example: 1090 Ashford Street, East New York

A 2,757 m² city-owned corner lot zoned R6, on two narrow streets (measured 15 to 20 m).

- **What PLUTO said:** FAR 2.43. **What the law says now:** 2.20 for standard housing on a narrow
  street, 3.90 with qualifying affordable housing; base height 45 ft and maximum 55 ft standard,
  65 ft and 85 ft affordable. PLUTO's figure was the old pre-2024 maximum. The earlier version of
  this tool used it, labelled "declared"; the label was honest, the number was out of date.
- **A 5-storey courtyard block** gives 9,673 m² (FAR 3.51). Under standard rules it fails FAR and
  the envelope (it rises above the 45 ft base without setting back).
- **Repair** searches 450 nearby variants in about 7 s and finds 81 that pass. The least disruptive
  drops one storey, opens a passage to the south and lowers the north wing: FAR 2.19, and the
  share of open ground with two hours of sun on 21 March rises from 58% to 77%.
- **Switching to the affordable track** makes the original 5-storey block pass FAR and fit the
  known envelope. (The lot's land beyond 100 ft of one street has a rear yard rule the tool does
  not yet encode, so the envelope result there reads "unassessed", not "pass".) The tool shows the trade-off a client actually faces: more floor area in exchange for
  affordable homes.
- **Climate:** New York's summer nights are warm (25% of night hours below 20 °C), so the tool
  advises against relying on passive night flushing of thermal mass, a rule it could not assess
  before it read the weather file.

## How I know it works

- **100 tests**, many with answers worked out by hand: zoning on made-up lots (an 18 m street is
  narrow, a 25 m one is wide; a 50 m deep lot splits at 100 ft), verbs on a plain block, structure
  spans and depths, sun position against an independent library.
- **9 evals** that measure quality rather than pass or fail: sun position agrees with pvlib to
  0.013°, every generated option stays inside the lot and keeps its locks, and the study graph
  reruns exactly what changed in 6 of 6 cases (for example, changing the structural system reruns
  only structure).
- **A browser check** walks all six pages, draws a mass by typed commands, runs a verb, reloads
  and confirms the same option comes back, with no console errors.
- **Independent review:** a second model (Codex) reviewed the code in rounds; round 1 alone found
  15 real defects, including a "passage" that never opened the court. Every finding was
  reproduced before it was fixed, and fixed with a test.
- **Bugs found by new work:** the spatial verbs were the first code to stack masses. Their tests
  exposed places that assumed every mass stands on the ground (floor area and overlap first; a
  fourth review round found sun, height, roof area, map display and cores too).
- **Round 4 of review** found 22 defects in the new zoning, verbs, viewport and studies, 11 of
  them high: most were defaults that quietly allowed a bigger building when data was uncertain.
  All were reproduced and fixed; the rule now is to take the stricter reading and say so.

## Limits, stated plainly

- Zoning covers R6 and R7 only and has not been checked by a zoning professional. Street wall
  location, towers, overlays and special districts are not encoded.
- Sun is clear-sky geometry. Climate, facade and structure rules are early-design rules of thumb,
  not energy, daylight or structural analysis.
- Verbs keep straight extrusions; sloped and twisted forms need a solid geometry kernel.
- Nobody but me has used it yet.

## What it shows about how I work

Rules read from their source and cited; numbers that say what kind of number they are; unknowns
left visible instead of filled with zero; a study graph so results are never silently stale; and
a harness of tests, evals, browser checks and outside review, built as I went rather than after.
