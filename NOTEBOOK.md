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
