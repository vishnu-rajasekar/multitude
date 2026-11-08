# Multitude: from a city lot to a building you can defend

*Portfolio case study, 31 October 2026. Every number below was produced by the code in this
repository on that date and can be rerun.* A captioned recording is in `docs/demo/`.

## The problem

Early housing feasibility is usually a massing model, a spreadsheet and a zoning memo that drift
apart. A designer changes the model; the area schedule, the zoning check and the sun study are now
out of date, and nobody can say which numbers are still true. Daylight and energy are worse: they
take minutes per run, so they wait until the massing is already decided.

Multitude keeps all of it together. It takes a vacant New York lot and a brief, builds the zoning
envelope from the text of the law, lets the designer shape options by hand or by named operations,
and studies each option for zoning, sun, climate, daylight, energy, comfort, facade and structure.
Every number says what kind of number it is, and when an input changes the tool says exactly which
results are no longer current.

## How it works (six pages, one study)

1. **Site.** A dark citywide map of 585 vacant lots in R6 and R7 districts (NYC MapPLUTO). Picking a
   lot downloads its surroundings and records the source, time and checksum of each file.
2. **Rules.** FAR, base and maximum heights, setbacks, rear yards and lot coverage, read from the
   Zoning Resolution as amended by City of Yes (December 2024). Each limit shows its section. Street
   widths, which the city data does not hold, are measured from the lot polygons.
3. **Brief.** A target floor area under the zoning maximum, and the programme values the rules use.
4. **Design.** A Rhino-like 3D viewport (four views, gumball, snaps, command line) and ten spatial
   verbs from *Operative Design* (Di Mari and Yoo): notch, carve, lift, shift, puncture and others.
   An option is a **recipe plus a list of edits**, so changing the recipe keeps the verbs and hand
   edits, which play again on the new massing. Recipe settings preview until you press Regenerate.
   Small edits answer in about 70 ms; the slow studies follow by themselves.
5. **Evaluate.** A climate board (sun path coloured by temperature, wind rose by season, each hour of
   the year, psychrometric chart), direct sun on the ground and walls with the neighbours, **annual
   daylight, heating, cooling and overheating** for rooms placed behind every wall, facade strategies
   and a structure screen.
6. **Decide.** Options side by side, a one-page decision sheet, .3dm and .glb written in the browser,
   and a bake into Rhino through a dockable panel that hosts the same app.

## One worked example: 1090 Ashford Street, East New York

A 2,757 m² city-owned corner lot zoned R6, on two narrow streets (measured 15 to 20 m).

- **What PLUTO said:** FAR 2.43. **What the law says now:** 2.20 for standard housing on a narrow
  street, 3.90 with qualifying affordable housing; base height 45 ft and maximum 55 ft standard, 65 ft
  and 85 ft affordable. PLUTO's figure was the old pre-2024 maximum. An earlier version of this tool
  used it, labelled "declared"; the label was honest, the number was out of date.
- **A 5-storey courtyard block** gives 9,673 m² (FAR 3.51). Under standard rules it fails FAR and the
  envelope (it rises above the 45 ft base without setting back).
- **Repair** searches 450 nearby variants in about 8 s and finds 81 that pass. The least disruptive
  drops one storey, opens a passage to the south and lowers the north wing: FAR 2.19.

| | Court as drawn | After repair |
|---|---|---|
| FAR | 3.51, fails | 2.19, passes |
| Open ground with 2 h of sun, 21 March | 58% | 77% |
| Rooms with enough daylight | 35% | 38% |
| Heating, per m² of room | 34 kWh | 35 kWh |
| Overheating with no cooling | 395 h | 379 h |

- **Reading the rooms:** on the repaired block, north rooms need about 45 kWh/m² of heating against 30
  on the south, and west rooms overheat for about 473 h a year against 182 on the north. So shade goes
  on the west and south first, and north rooms need the better glazing. Those are decisions a designer
  can take at massing stage, which is why the result has to arrive in seconds.
- **Reading its limit:** these are per-room figures, so they compare walls and outlooks, not whole
  buildings. They do not yet reward compactness.
- **Switching to the affordable track** makes the original 5-storey block pass FAR and fit the known
  envelope. (The lot's land beyond 100 ft of one street has a rear yard rule the tool does not yet
  encode, so the envelope result there reads "unassessed", not "pass".) The tool shows the trade-off
  a client actually faces: more floor area in exchange for affordable homes.
- **Climate:** New York's summer nights are warm (25% of night hours below 20 °C), so the tool advises
  against relying on passive night flushing of thermal mass, a rule it could not assess before it read
  the weather file.

## The hard problem: annual daylight in seconds, on a laptop

A full annual daylight run takes minutes, and there may be hundreds of edits. The obvious answers were a
GPU tool or a trained AI model. I did neither first, because at massing stage **the room is an
assumption**. The slow step, tracing light around a room, can be done once for each facing and stored.
Only what each window can see changes between options, and that is plain geometry.

| Per room, on a 2019 Intel laptop | Time | Mean error against strict Radiance |
|---|---|---|
| Stored room table, sky mask, year sky | 0.016 s | 2.5 points of daylit floor |
| Same, ignoring the neighbours | 0.014 s | 14.1 points |
| Radiance, ordinary settings | 0.18 s | 2.3 points |
| Radiance, strict settings | 0.77 s | reference |

On 191 rooms across three lots, it gave the same verdict on the 55% daylit floor test as strict
Radiance for 93% of rooms, though only 77% on the lot with the fewest rooms, where many sit close to the
line. Energy uses the same sky masks in an ISO 13790 hourly room model, about 35 times faster per room
than EnergyPlus. On eight test rooms the total error was 2% for heating, 5% for cooling and 9% for
overheating hours; the worst single room was off by 9%, 13% and 31%. Limits: one assumed room shape, no
blinds, no lifted masses or plans with holes in the daylight test, and the energy rooms had open sky and
no ground contact. Details and the survey of Cyclops, Accelerad, NVIDIA
tools and AI surrogates are in `docs/SIMULATION_RESEARCH.md`.

## How I know it works

- **222 tests**, many with answers worked out by hand: zoning on made-up lots (an 18 m street is
  narrow, a 25 m one is wide; a 50 m deep lot splits at 100 ft), verbs on a plain block, structure
  spans and depths, heat loss against degree hours, sun height at noon.
- **13 evals** that measure quality rather than pass or fail: sun position agrees with pvlib to 0.013°;
  every generated option stays inside the lot and keeps its locks; the study graph reruns exactly what
  changed in 6 of 6 cases; edits survive 12 of 12 rebuilds; a small edit waits about 70 ms; daylight and
  energy stay within stated limits of Radiance and EnergyPlus. Those two evals read stored runs, and fail
  if the method's code or any input has changed since the run was made.
- **A browser check** walks all six pages and drags with the mouse: draws a mass by typed commands,
  runs a verb, regenerates and undoes, exports .3dm and reads it back, opens every climate chart and
  room view, reloads and confirms the same option comes back, with no console errors.
- **Compared with a baseline.** The random search baseline finds 2 to 10 acceptable options in 40 tries,
  depending on lot and seed (`evals/report.md`, E7). On the demo lot it found 2, 7 and 6 across three
  seeds, with no link to any option you had drawn. Repair finds 81 of 450 and ranks them by how little
  of your building changes. These answer different questions, so this shows what each is good for and
  is not a head-to-head score.
- **Independent review:** a second model (Codex) reviewed the code in rounds. Round 1 alone found 15 real
  defects, including a "passage" that never opened the court. Round 4 found 22, 11 of them high: most
  were defaults that quietly allowed a bigger building when data was uncertain. The rule since is to
  take the stricter reading and say so. Round 19 tried to break the new physics and found 12 problems,
  including a lifted mass that the sky mask could not see; it also confirmed the sky ordering and the
  thermal equations independently. Round 20 walked the whole tool and found 10 more, none serious, such
  as rebaking into Rhino deleting a designer's own objects. Findings were reproduced before they were fixed, and fixed with a
  test, bar a few old-data cases listed in `docs/reviews/`.
- **Bugs found by the work itself:** the fin-shaped kinks a designer reported on bent lots turned out to
  be a law error, thin wedges of "buildable" land inside the rear yard. A plain hand test of the sky mask
  found that a long wall with both ends far away was being ignored.

## Limits, stated plainly

- Zoning covers R6 and R7 only and has not been checked by a zoning professional. Street wall location,
  towers, overlays and special districts are not encoded.
- Daylight and energy answer for one assumed room type, behind the walls where it fits. They are early checks, not LEED, LM-83 or energy
  code results. Wind around the building is not modelled. Structure rules are rules of thumb.
- Masses are straight extrusions, on purpose: every area stays exact. Sloped and twisted forms would
  need a solid geometry kernel.
- **I am the only user so far.** I have rehearsed the demo by hand and it holds up, but designers have not
  tried it. That is the next step as this grows from a pilot into a tool. Trackpad gestures have not run
  on a real trackpad in the automated check, and the rebuilt Rhino panel needs a retest in live Rhino.

## What it shows about how I work

Rules read from their source and cited; numbers that say what kind of number they are; unknowns left
visible instead of filled with zero; a study graph so results are never silently stale; a fast method
only after measuring it against the slow, trusted one; and a harness of tests, evals, browser checks and
outside review, built as I went rather than after.
