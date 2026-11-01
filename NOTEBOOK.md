# Multitude build notebook

A running log of what the AI (Claude Code, with Codex as reviewer) did on this project and why.
Written for learning AI engineering while the project gets built. Newest entries at the bottom.

## Key ideas used in this project (short glossary)

- **Harness.** Everything around the model that makes its work reliable: instruction files
  (CLAUDE.md, AGENTS.md), one command that checks everything (`scripts/check.sh`), hooks that run
  automatically, saved data and memory. A good harness means the model does not have to "remember"
  to be careful. The project makes it check.
- **Agent loop.** The model works in cycles: gather context, act, verify, repeat. The verify step is
  what turns guessing into engineering. Here verifying means running tests and evals and reading the
  real output.
- **Workflow vs agent.** A workflow is a fixed sequence of steps written in code (fetch data, then
  process it, then compute metrics). An agent decides its own next step. Anthropic's advice is to use
  the simplest thing that works: fixed workflows where the steps are known, agents only where the
  path is genuinely open. Multitude's engine is a workflow. An agent may drive it later through the
  same API.
- **Graph engineering.** Model the work as a graph of steps with explicit inputs and outputs. In
  Multitude, studies depend on a design option, which depends on the site and brief. When an input
  changes, the graph tells you exactly which results are now stale.
- **Evals.** Tests answer "is this correct, yes or no". Evals measure "how good is this" with numbers
  you track over time (for example: does the solar code agree with an independent library to within
  0.1 degree; do locked buildings survive regeneration in 100% of cases). Evals are how you know a
  change made things better, not just different.
- **Review by a second model.** A different model (Codex) reviews the work. It catches mistakes the
  first model is blind to, the same way a colleague reviews a drawing.

---

## Log

### 1. Read before acting (28 Oct, 01:25)
**Action:** Read every file in the folder: the handoff, AGENTS.md, CLAUDE.md, STATUS, TASKS.
Checked the clock, git state and which tools are installed (Python 3.13, uv, Node 22, pnpm, Codex CLI,
gh). Checked that NYC Open Data answers.
**Why:** The handoff says "inspect before scaffolding". Many agent failures come from acting on
assumptions. Five minutes of reading saves hours of rework.
**Lesson:** *Context gathering is the first step of the agent loop.* Also check the environment,
not only the documents: tools, versions, network.

### 2. Found that git was pointing at the home folder
**Action:** Noticed the only git repo was `/Users/apple` (the whole home folder, no commits).
Created a new repo just for Multitude (you asked for this too).
**Why:** Commits in the home-folder repo could sweep up private files (.ssh, shell history).
A dedicated repo keeps the project history clean and safe to share.
**Lesson:** Look at *where* you are before acting. A harmless command in the wrong place is not harmless.

### 3. Renamed SE to Multitude
**Action:** Moved the handoff files into a standard layout (AGENTS.md, CLAUDE.md at root, docs/ for
the rest), removed a duplicate copy (checked identical with `diff` first), kept the original zip
untouched in `archive/`. Replaced "SE" with "Multitude" and task IDs SE-01 with MT-01 using a
word-boundary regex, then grepped to confirm nothing was missed. Recorded the name as your decision
in the handoff's decision table.
**Why:** A blind find-and-replace of "SE" would also hit words like "SEE" or "SELECT". The regex
`\bSE\b` only matches the whole word. Checking afterwards with grep is the verify step.
**Lesson:** Make bulk edits mechanical and verifiable. Keep the original so it can be restored.

### 4. Saved long-term memory
**Action:** Wrote memory files: the deadline (31 Oct), your rules (free, legal, open data only, no
spending), plain writing style, the Rhino requirement.
**Why:** The model starts each session fresh. Memory files are part of the harness: they carry
decisions between sessions so you do not have to repeat yourself.

### 5. Timer for the Codex review
**Action:** Started a background timer that fires at 04:07 and wakes Claude to run a Codex review.
**Why:** You asked for the review after 04:07 without supervision. A background process that wakes
the agent is more reliable than the agent trying to remember the time.
**Lesson:** Let the harness handle timing and triggers. The model is bad at clocks.

### 6. Data proof: NYC parcels and buildings (MT-02)
**Action:** Searched PLUTO 26v2 for vacant lots in R6/R7 zones. Found a cluster of city-owned (HPD)
vacant lots in East New York, Brooklyn. Picked three close together with different shapes (deep
rectangle, wide rectangle, L-shape). Wrote `backend/multitude/data/nyc.py` with two separate steps:
`fetch` (download raw files once, record URL, time and checksum) and `process` (convert to metres in
EPSG:32118). Checked polygon areas against PLUTO's own lot areas (within 0 to 5.6%) and wrote down
every limit in `docs/DATA_REGISTER.md`.
**Why:** Separating fetch from process means the raw data is frozen and the processing can be re-run
and checked at any time (reproducibility). Missing heights become `null`, never 0, so a gap in the
data cannot quietly become "a building with no height that casts no shadow".
**Lesson:** In AI-built software the most dangerous bugs are silent ones. Design the data path so
unknowns stay visibly unknown.

### 7. Rhino requirement noted
**Action:** You said the project must plug into Rhino. Decision: the Python backend owns all geometry
behind one HTTP API. The React app and a small Rhino 8 Python client both call it.
**Why:** One source of truth. If Rhino and the web app each computed geometry, they would drift apart.
**Lesson:** Agree the *contract* (the shape of the data passed between parts) before building the parts.

### 8. Contract first (MT-03)
**Action:** Wrote `backend/multitude/contracts.py`: the exact shape of every object passed between
backend, web app and Rhino (site, brief, design option, mass, study run, check, finding). Key rules
are built into the types: a check is `pass | fail | unassessed | not_applicable`, never a number;
whether code *ran* (`exec_state`) is kept separate from whether the design *passed*; every number
carries a `kind` (geometric, declared, rule of thumb, calculated, source).
**Why:** If the contract is vague, each part guesses, and the guesses drift apart.
**Lesson:** For AI-written code, types are guard rails. The model cannot quietly turn "unknown" into
0 if the type says `float | None` and the UI prints "unknown" for None.

### 9. The design grammar (MT-05)
**Action:** Wrote `grammar.py`: named architectural operations (offset_site, perimeter_court,
open_passage, step_roof, parallel_bars, connect_bars, clip_to_lot, apply_locks). Each checks whether
it applies, explains itself in a trace, and gives each mass a stable ID like `court.wing.N1`.
**Why:** Stable IDs are what make "lock this wing, regenerate the rest" possible.
**Found by running it:** On the L-shaped lot, wings overlapped at the inside corner (28 m²), and
outline simplification pushed a bar 2 m² outside the lot. Both fixed, with a hard "clip to lot" step.
**Lesson:** Run the code on real data early. Both bugs were invisible in the code and obvious in
the numbers.

### 10. Tests as control cases
**Action:** Wrote tests where the answer is known by hand: a 10x10 m box on a 20x10 m site
must give GFA 300 m², FAR 1.5; two overlapping boxes must give 500 m², not 600; a missing value must
stay `None`; a court on the 28 m deep lot must fail *and say why*.
**Found:** The lock test failed. A locked wing came back with the same shape but its coordinate list
started at a different corner. Under a strict "identical" rule, that is a change. Fix: locked masses
copy their stored coordinates verbatim.
**Lesson:** A test is a precise statement of what you mean. "The lock survives" was vague; the test
forced a decision about what "survives" means.

### 11. Solar study with an independent reference
**Action:** Wrote the NOAA sun-position equations and a shadow caster. Checked them three ways: a 10 m
column's shadow length equals 10/tan(altitude); the equinox noon altitude is about 90 minus latitude;
and over a year our angles match pvlib (a separate open-source library) within 0.05 degrees.
**Then:** It took 13 s per option. Made it about 15 times faster (skip buildings whose shadow cannot
reach the site, use a convex hull for convex footprints, use a spatial index). The results did not
change, which is the check that the speed-up was safe.
**Correction (after the Codex review):** "did not change" was true for the options I compared,
but a fixed 150 m context cutoff that came before the speed-up could miss shade from tall distant
buildings at low sun. See entry 22.
**Lesson:** Validate with something that does not share your code. If both your test and your code
come from the same misunderstanding, they agree and are both wrong.

### 12. The study graph (graph engineering)
**Action:** `graph.py` declares what each study reads: metrics read geometry, site and brief;
solar reads geometry, site, context and dates; strategies read geometry, climate and *only the few
metric and solar values they use*. Each study's identity is a hash of exactly those inputs.
**Result (tested):** Change the average home size and only metrics reruns. Solar and strategies are
reused, and the app says so: "metrics rerun (brief); reused solar, strategies".
**Lesson:** This is the same idea as a build system or a data pipeline (Make, Bazel, dbt). Declare
dependencies explicitly and the system can tell you exactly what is stale, instead of recomputing
everything or, worse, showing old results as current.

### 13. One set of commands, many front ends
**Action:** `service.py` holds the commands (create project, generate option, update brief, explore,
appraise sites). The HTTP API is a thin wrapper. The web app, the Rhino panel and a future agent all
call the same commands.
**Lesson:** When an agent is added later, give it the same tools a person uses, with the same checks.
Never a back door.

### 14. The web app (React + TypeScript + MapLibre)
**Action:** Built the UI: sites, brief, design controls, 3D map, option metrics, checks, sun study,
strategies, operation trace and a compare tray. TypeScript types are *generated* from the Python
contract (Python → JSON Schema → TypeScript), never written by hand.
**Found by the type checker:** fields with defaults came out optional in TypeScript. Fixed at the
source (the schema export), not by sprinkling `!` in the UI.
**Lesson:** Fix problems where they start. Patching symptoms downstream is how AI-built code rots.

### 15. Looking at the app for real
**Action:** Drove the app in headless Chrome with a script (`scripts/screenshot.py`): start, generate
a court, lock a wing, switch to bars, regenerate, compare. Saved screenshots to `docs/screens/`.
Checked that the browser console had no errors.
**Lesson:** "It builds" is not "it works". The verify step for UI is looking at it.

### 16. A mistake, and a harness fix
**Action:** I committed while the lint check was failing (I printed the check output but did not
stop on it). Fixed the lint error, then added a git pre-commit hook that runs `scripts/check.sh
--fast` and blocks the commit if anything fails.
**Lesson:** This is the heart of harness engineering. Do not rely on the model remembering to be
careful. Make the careless path impossible.

### 17. Rhino: first live bake
**Action:** Wrote `rhino/multitude_rhino.py`, a Rhino 8 Python client. It asks the API for an option
and creates closed extrusions on named layers (`Multitude::Option <id>`, `::Locked`, `Context`,
`Site`), each tagged with its Multitude mass ID as Rhino user text. Ran it in a live Rhino 8 through
the Rhino connection in this Claude session and checked the result two ways: a viewport image
(`docs/screens/05-rhino-bake.jpg`) and a script that confirmed every mass is a closed solid in metres.
**Gotcha:** Rhino's script runner did not return `print` output, so "no output" did not mean
"nothing happened". I checked the document state instead of trusting silence.
**Lesson:** When a tool gives you no feedback, go and measure the world it changed.

### 18. Evals, and an eval that caught *me*
**Action:** Wrote `evals/run_evals.py`: nine evals with thresholds, a report (`evals/report.md`) and
a history file that records the git commit each time. Examples: sun position vs pvlib (max error
0.013 degrees over a year), locks preserved in 58 of 58 random parent/child pairs, hard geometry
rules held in all 171 generated random options, the study graph reruns exactly the right studies in
5 of 5 cases, and whether the sun verdict flips if context heights are 20% off.
**What happened:** E8 failed at first. I had said changing floor height should rerun only metrics.
The graph also reran strategies, and it was right: facade areas are length times floor height, and
the strategy rules read facade areas. My expectation was wrong, not the code.
**Lesson:** When an eval fails, decide which side is wrong before "fixing" anything. Changing code
to match a wrong expectation is how bugs get written on purpose.
**Also found:** some brief fields feed the grammar itself. Changing them now marks the option's
*geometry* stale, with a warning in the UI to regenerate.

### 19. The Rhino dockable panel (C#)
**Action:** Built a Rhino 8 plugin (`rhino/MultitudePanel`): a dockable panel hosting the same React
app, plus a C# baker. The app asks Rhino to act by navigating to `multitude://bake?...`; the panel
cancels that navigation and bakes. Checked the Rhino version first (8.15 on .NET 7) and built against
its own DLLs, not a newer package that happened to be cached.
**Verified live:** loaded the plugin into a running Rhino, opened the panel, confirmed through code
that it connected and the app loaded, then clicked Generate and Bake *inside the panel* by running
JavaScript in its web view. Result: 6 closed extrusions plus 31 context buildings on new layers.
Rhino's window was hidden, so a screenshot showed only the desktop; I deleted it and checked state
through code instead.
**Lesson:** One UI written once (React) and one geometry source (the API) means the Rhino version
is about 250 lines of C#, not a second application.

### 20. Design repair (search with an honest negative)
**Action:** Added `repair`: when an option fails a check, search a *declared, finite* neighbourhood
of its parameters (fewer storeys, depth within 2 m, roof step and passage choices), keeping the
family and every locked mass. Rank passing variants by disruption. Because the neighbourhood is
small (450 points on the L-shaped lot, about 3 s), it is searched completely, so "no passing
variant exists in this neighbourhood" is a true statement. If the budget runs out first, the app
says "this does not mean none exists" instead. Both cases are tested.
**Found by looking at results:** my first disruption measure compared only footprints, so dropping
two storeys counted as "0% change". Switched to comparing built volume level by level. The ranking
then made sense: the best fix for FAR 3.51 was FAR 2.42 with a stepped south wing, 31% change, and
it also raised sun on the open ground from 58% to 78%.
**Lesson:** Search is only as good as the thing it optimises. Look at the top results and ask
"would a designer agree this is the smallest change?" before trusting the metric.

### 21. Codex review: a second model reads everything (28 Oct, 08:50)
**Action:** At the agreed time, ran Codex CLI in read-only mode (`codex exec -s read-only`) with a
written brief (`docs/reviews/codex-review-prompt.md`): what to read, where to look hardest, and an
output format with severity, file, evidence and fix. The output landed in
`docs/reviews/2026-10-28-codex-review.md`.
**Result:** 15 findings: 3 high, 11 medium, 1 low. The three high ones were real and serious:
- "Open a passage" cut a slot *along* the wing instead of *through* it. The court stayed closed.
  My own screenshots showed a "passage" and I never checked it opened anything.
- Locked buildings changed height when the floor-to-floor height changed. The lock check only
  compared footprints and storeys, so it said "pass".
- The study graph's geometry fingerprint left out building heights, so after a height change it
  could reuse an old sun study and call it current. Codex showed a case where this flipped the verdict.
**Lesson:** All my tests and evals passed while these bugs existed. Tests check what you thought
of. A reviewer with different blind spots finds what you didn't. The brief matters: asking "where
could a lock silently change?" is what led Codex to the height bug.

### 22. Reproduce before fixing, then lock the fix in
**Action:** For each finding I first reproduced it myself (for example, a 60 m square: every passage
left two enclosed holes). Then I fixed it, then wrote a regression test that fails on the old code
(`backend/tests/test_review_regressions.py`, 11 tests). I also strengthened the two evals that
should have caught the bugs: E4 now checks that every applied passage really opens the court
(37/37), and E5 now changes the floor height between parent and child.
**A fix that caused a new problem:** removing the 150 m context cutoff (finding 7) made the sun
study 3.7 s per option. I guessed at the cause, vectorised the wrong part, and saw no gain. Then I
profiled: 90% of the time was merging shadow shapes that never needed merging. Result: 0.46 s,
identical numbers.
**Lesson:** Measure, don't guess. One profile run beat a whole guessed optimisation.
Every finding is listed with its evidence in `docs/reviews/2026-10-28-response.md`, including the
two Rhino fixes I could not verify live.

### 23. Silence is not success (again)
**Action:** A commit failed because of a lint error, but I had filtered the output through
`grep "PASSED|FAIL"`, which matched neither line, so I saw nothing. Now commit commands end with
`|| echo "COMMIT FAILED"`. Also, a Rhino test script failed silently because Rhino does not return
errors from scripts that write to files. I now wrap test scripts in try/except and write the
traceback to the result file.
**Lesson:** Every check needs a visible "this failed" path. A filter or a tool that swallows output
turns failures into silence, and silence looks like success.

### 24. Decision sheet (MT-10)
**Action:** Added a printable decision sheet per option (`/sheet.html?pid=..&oid=..`): plan drawn
as SVG from real metres with north arrow, scale bar and sun hours; metrics, checks, strategies,
declared brief, unknowns, data sources with checksums, the operation trace, and the alternatives
considered. It is what a design team would file at the end of RIBA Stage 1 or 2.
**Lesson:** The output a person keeps (the sheet) must carry the same honesty as the screen:
"unassessed" and "declared" travel with the numbers.

### 25. Review loop, round two
**Action:** Asked Codex to review only the fixes (`git diff ff5ecde..HEAD`), judge each of its
own findings as fixed, partial or wrong, and check my response document for overclaiming.
**Lesson:** Review, fix, re-review is a loop with a stopping rule: stop when a round finds nothing
new and serious, not after a fixed number of rounds.

### 26. Round two: my fixes had bugs too
**Result:** Codex confirmed 12 of 15 fixes, called 3 partial, and found 5 new problems. Two came
straight from my round-one fixes: my new court measurement filled in (erased) any court 12 m wide
or less, which is the default minimum, and my fast shadow code forgot that courtyard walls shade
their own court. It also caught three places where my response document claimed more than I had
shown, for example "every async result is guarded" when two were not.
**What I did:** Same loop. Reproduce, fix, add a regression test from Codex's own control case
(6 more tests, 38 in total), correct the document, rerun everything.
**An eval changed meaning:** facade areas now use the real stored building heights. So changing
the brief's floor height no longer changes facades, and strategies correctly stay current. Eval
E8 had expected them to rerun (entry 18). That expectation was right for the old formula and wrong
for the new one, so I updated it and wrote down why.
**Lessons:**
- Fixes are new code and need the same review as the original.
- Write claims in the response document as narrowly as the evidence. "Option and brief results are
  guarded" was true; "every async result" was not.
- Expectations in evals encode a model of the system. When the model changes on purpose, update
  the expectation *and* record the reason, or the eval history becomes unreadable.

### 27. Round three, and a bug that a "fix" had been hiding
**Result:** Codex confirmed the round-two fixes and found two narrow issues: very wide passages still
broke the court measurement, and clicking two options quickly could save one and show the other.
**The interesting part:** while fixing the first, a repair test suddenly found no passing designs.
The cause was older: when new wings were fitted around a locked wing they were cut back with a 1 cm
safety gap, and storage rounding could leave hairline gaps between touching wings. So the court
was not "enclosed" any more. My round-one measurement (filling every gap up to 12 m) had been
hiding it. When round two made the measurement precise, the hidden bug surfaced.
**Fixes:** wings now meet locked wings exactly, and outlines treat walls closer than the declared
1 cm tolerance as touching. A passage wider than the court wall is now refused with a reason.
**Lessons:**
- A blunt fix can hide a different bug. Making a measurement more exact is also a test of
  everything that feeds it.
- Some problems are better solved by a design rule than by cleverer measurement: "a passage
  leaves at least 1 m of wall each side" is clearer for a designer and simpler for the code.
- The stopping rule worked: three rounds, the last finding only narrow medium issues.

### 28. Facade sun (MT-15): turning "not calculated" into a number
**Action:** Added `facade_sun.py`: sample points every 3 m along every wall, at the middle of each
height band, 0.1 m outside the wall. A point is lit when the sun is in front of the wall and no
building (neighbours or the option's own blocks) rises above it in the sun's direction. At height
z that is the same ground-shadow test with every building's height reduced by z, so it reuses the
already-tested shadow code. 0.18 s per option.
**Checked with answers from geometry alone:** on a lone box in December the north wall gets 0 h
and the south wall gets the whole day (the winter sun rises south of east). In June the north wall
gets exactly the hours when the sun is north of east-west (about 7 h). A tall building to the south
cuts the south wall's winter sun by more than 75%.
**Mistake:** my first June test guessed "between 2 and 5 h". The code said 7 h, and the code was
right. The fixed test computes the expected value from the sun's position instead of guessing.
**Effect:** strategies R1 (south overhangs), R2 (east/west screens) and R6 (Trombe wall) now
quote measured wall sun with context, instead of listing "facade exposure not calculated" as missing.
The study graph knows strategies read these values, so they rerun when wall sun changes.
**Lesson:** Prefer test expectations derived from an independent calculation over remembered
numbers. A guessed range is a belief, not a check.

### 29. The map vanished and every check still passed
**What happened:** Adding the decision sheet as a second page made the bundler split the shared
stylesheet into its own file, which now loaded *before* MapLibre's stylesheet. MapLibre's rule
`position: relative` then beat mine, and the map collapsed to zero height. Tests, evals, the type
checker, the build and my browser script (which checked text and console errors) all passed. For
several commits the app had no map, and I only noticed by looking at a screenshot.
**Fix:** a more specific CSS selector that does not depend on load order, and a new assertion in
`scripts/screenshot.py` that fails if the map is smaller than 300 x 300 pixels.
**Lesson:** Checks only cover what they measure. "No console errors" said nothing about whether
the most important part of the screen was visible. When a check misses something, turn that
something into a check.

### 30. Draw the whole workflow before building more parts
**Why:** the user saw that the app is one crowded page and that the massing is primitive. Before
writing more features I drew the full path from lot to building as a chart (`/workflow.html`),
in the style of the Senseable City Lab org chart they pointed to.
**What the chart says:** seven columns, one per future page. Each step is coloured by who acts
(you decide, script runs, data and rules, check) and marked working, partly there or planned.
Two loops go back to Massing: editing reruns only the affected studies, and repair proposes the
smallest change. 11 of 31 steps work today.
**Design choice:** the chart reads one typed list (`web/src/workflow/data.ts`). When a step is
built I change its status in that list, so the chart doubles as a progress map.
**Lesson:** a map of the whole job shows where effort went. Most of my work so far is in Studies
and Compare; Site, Rules and Brief, which come first for a designer, are thin. That is the
order to fix next.

### 31. Zoning from the law's own text, not from a summary
**Action:** Read the amended Zoning Resolution sections directly (23-22 FAR, 23-342 rear yards,
23-362 coverage, 23-432 heights, 23-433 setbacks) and encoded R6 and R7 in `zoning.py`. Every
limit carries its section number. Secondary sources disagreed with each other on R6 heights,
so I did not use them.
**Finding:** PLUTO's ResidFAR for these lots is 2.43. The current text gives 2.20 for R6 on a
narrow street (standard) and 3.90 with qualifying affordable housing. 2.43 is the old height
factor maximum. The app had been using a stale number labelled "declared" all along: the label
was honest, the number was not current.
**Street widths** are not in the data. A lot edge with no lot behind it faces a street, and the
distance across to the next lot is the street width. Tests use made-up lots where the answers
can be worked out by hand (an 18 m street is narrow, a 25 m one is wide; a 50 m deep lot splits
at 100 ft from a wide street).
**Lesson:** When a rule has an authoritative text, read the text. Then make the code say which
section each number came from, so a reviewer can check it line by line.

### 32. From one study area to the whole city
**Action:** 585 vacant R6/R7 lots across NYC in one file; when a lot is picked the first time,
its surroundings (lots within 150 m, buildings within 250 m) are downloaded into a "site pack"
with URL, time and checksum. All sites share one coordinate frame, so nothing else changed.
**Why the frame matters:** the original code put the origin near East New York. Keeping that
origin for every site (rather than one origin per site) meant the geometry, solar and zoning
code worked on a Bronx lot with no changes. Metres from a fixed point 30 km away are still
exact enough (floating point keeps micrometres at that range).

### 33. Pages by use case
**Action:** Split the one crowded screen into six pages, one per question: Site (which lot?),
Rules (what may be built?), Brief (what do you want?), Design (what shape?), Evaluate (how does
it perform?), Decide (which option, handed over how?). All study state moved into one hook
(`study.ts`), so the request ordering rules from the review rounds live in one place.
**Harness:** the browser check now walks all six pages, asserts something real on each (a zoning
section on Rules, a weather number on Evaluate, the viewport's four views on Design) and fails
on any console error.

### 34. A Rhino-like viewport, and why not a component library
**Action:** Four views (Top, Front, Right, Perspective), parallel views in wireframe, right-drag
to orbit or pan, wheel zoom at the cursor, window (left to right) and crossing (right to left)
selection, yellow selection, a gumball (arrows move, boxes scale, arc rotates), grid and point
snaps, and a command line with prompts (Box, Mass, Copy, Lock, Undo...).
**Design:** every hand edit is posted as a new option and goes through every study. The option
id is a hash of the masses, so undoing back to an earlier shape finds the earlier option and
reuses its results instead of recomputing them.
**Not reused:** COMPAS viewer (the user's Bonobo project) is a desktop Qt app; it cannot run in a
browser. The user said not to pursue it if not worth it, so I didn't.

### 35. Spatial verbs found two bugs in code that "passed" for weeks
**Action:** Ten verbs from Operative Design (Di Mari and Yoo): extrude, merge, lift, shift,
rotate, notch, carve, puncture, stepped taper, array. Each takes masses and parameters and
returns masses plus a sentence saying what it did.
**Bug 1:** floor area grouped storeys by their count from the ground, ignoring where a mass
starts. A block lifted on a support was counted as if it stood on the ground. The old recipes
never stacked masses, so no test could see it.
**Bug 2:** the overlap check compared plans only. A notch keeps the lower storeys whole and puts
a notched top on them: same plan, different heights, flagged as overlap. Both now work band by
band in height, with regression tests.
**Lesson:** New ways of making geometry are new test inputs for old code. When you add a
generator, run every existing check against its output, not just the new tests.

### 36. Climate from a weather file, and a licence check
**Action:** NREL TMY3 for JFK airport (US government data). The newer Climate.OneBuilding files
say "All Rights Reserved" with no licence, so they were rejected under the project's data rule.
**Finding:** New York has a moderate summer daily range (7.8 K) but warm nights: only 24% of
summer night hours fall below 20 C. So the thermal mass rule now says "do not rely on passive
night flushing here". The rule was "unassessed" before. Now it is calculated and it fails, which
is more useful than a vague pass.
**Graph:** strategies hash exactly the weather values they read, so a different weather file
reruns them and nothing else.

### 37. Structure as a fourth study
**Action:** Spans from plan depth, structural depth from span (concrete, CLT, steel), clear
height under structure and services, cores per plate area, and cantilevers wherever a raised
mass has nothing below it. All rules of thumb, labelled.
**Finding:** at 3.0 m floor to floor, CLT spanning 7 m leaves 2.437 m clear: 3 mm under 8 ft.
Concrete passes. This is the kind of early trade-off the tool is for: pick timber, add 10 cm per
storey, or shorten the span.
**Eval E8 caught the new dependency:** changing floor height now reruns structure too. I updated
the expectation with a comment saying why, and added a case: changing the structural system
reruns structure alone. Metrics no longer hash the structure-only brief fields.

### 38. Review round 4: 22 findings, and what kind they were
**Action:** Codex reviewed everything built on 28 Oct (zoning, city data, viewport, verbs,
climate, structure). 22 findings: 10 high, 11 medium, 1 low. 20 were reproduced by running them
and 2 confirmed by reading the code; all were addressed, most with a test. Round 5 later found 6
of the fixes only partial (see entry 41).
**Three kinds:**
- *Permissive defaults in a rules engine.* A street 0.5 m under 75 ft counted as wide; a missing
  neighbour polygon looked like a street and removed a rear yard; a corner lot got corner
  allowances everywhere. Each one quietly granted more building than the law allows. Fix pattern:
  when the data is uncertain, take the stricter reading and mark the analysis incomplete, so a
  pass becomes "unassessed" while a fail stays a fail.
- *Old code meeting new geometry.* Sun, height, roof area, map display and core counts all
  assumed masses stand on the ground. The verbs and the viewport broke that assumption (as entry
  35 predicted for floor area; there were five more places).
- *State in the browser.* A slow brief response could replace a newer edit; previewing a lot
  mixed two sites; panel locks and viewport locks were two different things; undo skipped
  server-made changes.
**Found while fixing:** the same shape got a new option id after every save, because snapping
moved each ring's start point. Undo and redo now land on the same options every time.
**Lesson:** for a rules engine, ask of every default "does this make the building bigger?". If
yes, it needs evidence, not convenience.

### 39. A recipe that starts from the rules: fill the envelope to the target
**Action:** `fill.py` takes the zoning envelope's ground plan, cuts a court so wings stay within
the brief's depth, stacks storeys up to the base height and set-back storeys above, then trims to
the brief's target floor area (never above the zoning maximum), topping up with part of a storey
so it lands just under the target.
**A design choice made by numbers:** the first version reached the target by cutting storeys
from a deep plan: 3 storeys covering 86% of the lot, 59% of open ground with 2 h of sun. The
second thins the wings first and keeps the allowed height: 4 storeys around a bigger court, 76%
sun, same floor area. Same rules, very different courtyard.
**Bug found on the way:** plan depth was the short side of the smallest rotated rectangle, which
for a ring around a court is the whole building's width. It is now the plan's thickness (twice
the largest inscribed circle): unchanged for rectangles, honest for rings and L-shapes.
**Process note:** Codex round 5 could not run (the Codex account hit its usage limit until about
03:04). No credits were bought; the review waits.

### 40. Export, and checking a file by reading it back
**Action:** The Decide page writes the option as .3dm (rhino3dm.js, McNeel, MIT) and .glb (three.js),
in the browser, so a designer without Rhino can hand over. rhino3dm and its 2.7 MB WebAssembly
load only when you press export.
**Check:** the browser check downloads both files. It reads the .3dm back with the Python version
of rhino3dm and asserts metres, the masses on their layers, storeys and the option id as user text;
it checks the .glb starts with the glTF signature. "The download button works" is not the claim;
"another program can read the right thing out of the file" is.
**Small lesson:** the first build failed because the bundler picked rhino3dm's Node build (it
imports a WebSocket library). Importing the package's browser module build fixed it.

### 41. Review round 5: six partial fixes and fourteen new findings
**Action:** Codex checked the round 4 fixes: 16 fixed, 6 partial; and found 14 new problems, 6
high. All were reproduced or confirmed and addressed (`docs/reviews/2026-10-28-response.md`).
**What "partial" looked like:** each fix handled the case in the report but not its neighbours.
The setback check used one base wall for the whole building, so a flush wing excused a recessed
one. The corner coverage limit was an average, so unused corner coverage could be spent elsewhere.
The brief guard sampled its ticket too late. The undo signature compared area and centroid, which
a rotated rectangle shares with the original.
**Fixes that change the method, not just the case:** setbacks are now checked at stations 1 m
apart along every street line, each against its own base wall and zoning portion; coverage is
checked portion by portion; a zoning failure is "definite" only if it also fails a permissive
reading of the uncertain data, otherwise "unassessed" (round 6 showed that reading was not yet
permissive enough for coverage; entry 42); old saved zoning is re-run; the
fill recipe measures what it actually built and says what it could not meet.
**Overclaims corrected:** entry 38 said 11 high findings (it was 10) and "all reproduced" (two
were confirmed by reading). Entry 39 said the fill always met the target and depth; on tiny
targets, small lots and very thin depth limits it did not. Entry 40 said the export was checked;
it checked labels and headers, not geometry, and the court mesh came out rotated and open. The
browser check now asserts each exported solid's heights and that meshes are closed.
**Lesson:** a fix for a reported case is a hypothesis about a class of cases. Test the class.

### 42. Review round 6: the edges of the edges
**Action:** Round 6 confirmed 14 items, found 6 still partial, and three findings behind them.
A first attempt stopped before writing; its last command had already found the fill using an
averaged coverage limit, which I fixed before the rerun.
**The three:** a React state update can land after a guard has checked (so the guard must move
the revision when the response is accepted, not when React renders); a wall 0.8 m wide fit
between 1 m stations (stations now also go wherever a wall corner falls, so nothing can hide
between them); and "treat every uncertain edge as a street" is not the most permissive reading
for coverage, because it moves the corner portion (the bound is now 100% anywhere).
**Lesson:** sampling and "worst case" both need an argument, not a guess. "Every metre" is a
guess; "between any two corners nothing starts or stops, so one sample per gap is enough" is an
argument. Same for bounds: name the readings, then show the bound covers all of them.

### 43. Turn a repeated mistake into a check
**What happened:** round 7 confirmed the round 6 fixes on fresh analyses, but found that saved
projects never saw them: I changed the setback and coverage logic without raising the zoning
version, so old results stayed "current". Round 5 had found the same mistake for plan depth.
**Action:** a version-discipline check. It fingerprints each study module's syntax tree (so
comments and docstrings do not count) and fails the build when the code changed but the version
string did not. It is in `check.sh` and the pre-commit hook. I tested it both ways: a real code
change fails, a comment edit passes.
**Also:** my first regression test for this passed for the wrong reason. It made the saved
zoning old but left the results computed under new zoning, so nothing looked stale. The fixed
test builds a real old project (results computed under old zoning), reloads it, and asserts the
results turn stale and rerun because of zoning.
**Lesson:** a mistake made twice is a missing check. And a test that passes on the first try
deserves one question: would it have failed before the fix?

### 44. Stopping the review loop, and making cache keys trust code, not memory
**Where it ended:** eight rounds. Findings per round: 15, 5, 2, 22, 14, 3, 1, and in round 8 no
new serious runtime defect, which is the stopping rule agreed for the loop. Each later round
looked at less code (only the latest diff), so the counts are not a quality curve, but the
kinds of finding moved from "the court never opens" to "a 0.8 m wall between two stations".
**Last fix:** round 8 showed my version check still had holes (shared modules, the study graph
itself). Rather than list more files, each study's cached-result key now includes a fingerprint
of the code it actually runs. Change real code, and exactly the studies that run it go stale on
their own. The human-readable versions are still checked, but correctness no longer depends on
remembering to bump them.
**Lesson:** when a rule keeps being broken by hand, move it into the key. Caches should be keyed
on what determines the answer, and the code is part of what determines the answer.

### 45. When a bug report is really about the data model
**What the user saw:** "regenerate to reduce the floor height removes the verbs."
**What was wrong:** nothing in the regenerate button. A verb saved only its result, so there was
nothing to regenerate from. The fix could not be a patch: the option had to become its recipe plus
a list of steps, played in order. This is sometimes called event sourcing: keep the changes, and
work out the state from them. Blender's modifier stack and Rhino's history work the same way.
**Choosing what a step stores:** the step decides what survives. Heights are stored in storeys,
so a new floor height carries through. A wall is found by its direction and nearest middle, not
by its position in a list, so it survives a plan changing slightly. What cannot survive says why,
instead of disappearing.
**Lesson:** when a user reports losing work, ask what the program actually remembers.

### 46. Measure before speeding anything up
**The complaint:** regenerating on the smallest change felt bad. The instinct would have been to
add caching, or debounce everything. **Measured:** geometry 4 ms, metrics 75 ms, sun study 700 ms.
So one study was about 90% of the wait, and no cache helps because the geometry really had changed.
**The fix was about order, not speed:** answer with what is quick, run the slow study when the
designer pauses. The sun study is no faster, but nobody waits for it.
**Three smaller things turned up by looking:** a brief change recomputed every option ever made;
freshness was worked out for all options on every view; and one project file had reached 18 MB
because old results kept their full data. None of these were guessable from the code alone.
**Lesson:** the slow part is rarely where you assume, and "feels slow" can be fixed by not waiting.

### 47. Borrowing code: the licence comes first
The user asked me to look for hackathon projects to borrow. Several looked relevant, but most
had no licence, and no licence means nobody gave you the right to reuse it, however public it is.
Rhino Anywhere has a good licence but solves a different problem. So nothing was taken as code,
one idea was (a stack of modifiers), and the record says why in `docs/DECISIONS.md` D15.
**Lesson:** check the licence before reading the code closely. An honest "nothing was worth
borrowing, here is what I checked" is a real result. So is "we do not need a kernel yet": the
masses are extrusions, so a kernel would add weight and make exact numbers approximate.

### 48. Testing what the hand does
The old browser check typed commands; it never moved a mouse, so gumball dragging had no test
at all (the status page said so). The new one aims the mouse with a small probe the engine exposes,
drags a real handle, and asserts the result landed on the grid. It also compares the sums the
viewport shows before the server answers with what the server then builds, for ten kinds of edit.
That is the kind of bug that shows only as a small jump on release, and nobody files a report for it.
**Lesson:** if two places compute the same thing for speed, make a check that they agree.

### 49. A second reader finds what your own tests cannot
I had just written 38 tests and a browser check that dragged real handles, and everything passed.
Round 9 of the Codex review then found 12 problems, 4 serious, each with a counterexample it ran.
Why my tests missed them: they tested the orders of events I had in mind. Codex held one reply back
and sent another past it: an edit waiting while a history change queued, a study finishing after the
brief had moved on, a project closed with work still on its way. Bugs in concurrent code live in
orderings, and you do not imagine the orderings you did not design for.
**Fix patterns worth keeping:** an answer computed from old inputs is checked before it is stored; a
queued action is a change applied when its turn comes, not a finished result decided earlier; queued
work remembers who it belongs to. A hash used as an identity must cover everything that decides
the result (it left out an id that names a mass).
**Lesson:** after a big change, ask the reviewer to break the order of events, not only the sums.

### 50. Fixes have bugs too, so review the fixes
Round 10 confirmed ten of twelve fixes, called two partial, and found that one of my fixes had made a
new bug: a picked wall moved before the server said yes, so a refused push aimed the next one at a
different wall. Round 11 then found a callback holding on to the project it was born in. The counts
went 12, 3, 1. Each round looked only at the previous fixes, so this is not a measure of the whole
program's quality, but the findings did get smaller and less harmful, which is what the stopping
rule waits for. **Lesson:** "optimistic" code, which acts before it has an answer, needs a plan for
the answer being no. And a callback that outlives its context should read the present from one
place, not trust what it remembers.


### 51. A clever guess about the user's hardware was the bug
The designer reported that scrolling orbited instead of zooming. I had written code that guessed
"this is a trackpad" from fractional scroll steps, then made two fingers orbit. A Mac sends fractions
for a mouse too, so a plain scroll wheel orbited. No test caught it because my browser check sent
whole steps, which the guess read as a mouse. The fix removes the guess, and the check now sends
fractions, whole steps and sideways drift. The same round showed a second kind of gap: every check
passed while Draw was wiping the model, because no check asked what a designer would expect when
switching tools. **Lesson:** don't infer what you can't reliably detect; give a plain rule and a
modifier key. And checks only prove what they ask, so each real report should become a check.

### 52. Six review rounds, and when to stop without a clean one
Round 12 found eight real bugs in work every check had passed. Then 4, 5, 3, 2, 1. Several were caused by the fix from the round before. The clearest case was waiting for a save before opening another project: no time limit could hang forever, a limit could lose the save, and a limit shared by two openings could reset the wrong queue. Each answer moved the bug somewhere narrower. The rule said stop when a round finds nothing serious, and no round came back empty, so I stopped by judgement once the last finding needed data saved in a window of a few hours, and wrote down that the rule was not strictly met. **Lesson:** a stopping rule is worth keeping even when you break it, because then the breach is a visible decision. And a timing fix usually needs asking "who else is waiting on this?" before it is written.

### 53. The ugly thing was also the wrong thing
The designer called some fins "weird kinks", which sounds like polish. They were a law error: each lot-line segment got its own rectangle of rear yard, and on a bent line the rectangles splay apart, so thin wedges inside the yard counted as buildable. Looking into it turned up two more faults: a storey over 75 ft ignored the deeper yard, so the recipe failed its own check, and a partial storey was cut along map north. Writing the test then found a fourth wedge the fix had missed. **Lesson:** when geometry looks wrong, measure it before tidying it. A cosmetic cleanup would have hidden the fins and left the rule wrong.

### 54. Measure the shortcut against the slow thing, and read your own tests
The designer asked which fancy route to fast daylight to take: a GPU tool or an AI model. The useful
question came first: what is slow, and does it need redoing? Tracing light around a room is the slow part,
and at massing stage the room is an assumption, so it can be done once. That is an old idea (daylight
coefficients) used at the right moment, and it needs no GPU and nothing trained. What made it believable
was installing Radiance and EnergyPlus and comparing room by room, including a reference strict enough to
catch shared errors. The comparison caught my mistakes too: a missing unit factor showed every room dark,
and windows between two masses looked bright because they saw straight up through a shell. A plain hand
test then caught a filter that ignored long walls, which the benchmark on real lots had not noticed.
**Lesson:** before choosing a clever tool, find the slow step and ask if it must repeat. A shortcut is only
worth what you can measure against the thing it replaces, and a benchmark on typical cases does not
replace small tests on the awkward ones. Also read licences before writing code: AGPL ruled out one obvious
library, and a missing Mac build ruled out another.

### 55. The reviewer found what my benchmark could not
My daylight numbers looked excellent, and Codex then showed why that proved little. The benchmark only placed rooms that fit, on plain massing, so it could not see that the app also evaluated rooms that stuck out through a thin bar, that a lifted slab overhead was invisible to the sky mask, or that a window against a neighbour's party wall still got light. Even the check meant to catch out-of-date numbers passed when Codex set the window U-value to 200, because it compared a version label instead of the inputs. Codex also independently confirmed the sky order and the heat equations, which is the part I could not check myself. **Lesson:** a benchmark measures the cases you gave it. Ask a reviewer to attack the gap between what was measured and what the product does. And a freshness check must compare what the result depends on, not a name for it.

### 56. Review what the person sees, not only what the code does
Earlier rounds pointed Codex at modules. This one asked it to follow a lot from start to finish as a designer would, and it found a different kind of fault: a study that crashed showing the message "no walls long enough", a comparison saying "same brief" over out-of-date options, a green "none" that skipped structure, a printed sheet that lost the limits only shown on hover. The numbers were right in each case, and the page still misled. It also found a real risk I had stopped seeing: rebaking deleted anything a designer drew on our layers. **Lesson:** a correct number can still tell a false story through what surrounds it, so failure, staleness and limits need the same care as the result. Vary the reviewer's brief between rounds; the same question keeps finding the same kind of answer.

