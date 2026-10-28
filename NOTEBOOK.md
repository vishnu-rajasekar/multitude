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
