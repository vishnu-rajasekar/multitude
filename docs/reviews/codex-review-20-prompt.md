# Codex review, round 20: the whole tool

Read-only review of Multitude at HEAD. Read AGENTS.md, docs/STATUS.md and docs/DECISIONS.md first. The
earlier reports are in docs/reviews/ with the responses in `2026-10-28-response.md`; do not re-report what
is listed there as fixed or kept on purpose unless you can show it still fails.

This round looks at the tool as a person would use it, end to end, not one module. Run things where you
can (`uv run python`, `uv run pytest`). Do not write to the repo; use a temporary directory for any project
files by pointing `service.PROJECTS_DIR` at it.

Try to break these, in this order:

1. **Round 19's fixes**, which nobody has re-reviewed: `daylight.py` (underside rays, no outlook, roof
   masks), `energy.py` (operative temperature, adaptive limit, exposed floors), `performance.py`
   (`_storey_walls`, `place_rooms`, `analyse`, fingerprints), `scripts/energy_bench.py` and
   `daylight_bench.py`. Did a fix break something, or leave a case open?
2. **A true answer to the designer.** Follow one lot through Site, Rules, Brief, Design, Evaluate, Decide.
   Where does the app show a number that is wrong, stale, or stronger than its evidence? Include the
   decision sheet, the comparison table and the .3dm export. Does the sheet carry the limits of the
   performance results?
3. **Saved work.** Open older saved projects in data/projects read-only (copy them first). Do they load,
   do studies arrive, is anything lost or silently changed? How large do project files get now that rooms
   are stored, and does it hurt saving during edits?
4. **Failure.** What does the designer see if the stored sky files are missing or the weather file is
   changed, if a study throws, or if the server restarts during deferred studies?
5. **Rhino.** Read `rhino/` and `backend/multitude/api.py`'s Rhino payload. Could a bake or the panel
   mislead or lose work? You cannot run Rhino, so say what you could only read.
6. **Security and data.** The API on localhost, file paths from ids, anything fetched from the network and
   stored. Practical issues only.
7. **Claims.** Does any sentence in README.md, docs/CASE_STUDY.md, docs/DEMO.md, docs/SIMULATION_RESEARCH.md
   or the UI claim more than the code and evals show?

Report findings ranked P1, P2, P3, each with file:line, a concrete failure and, if you ran it, the result.
Say which areas you checked and found sound, and what you could not check. Write plainly; no em dashes.
