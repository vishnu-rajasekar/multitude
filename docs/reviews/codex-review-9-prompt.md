Ninth-round review. Read-only: do not modify files. Review only `git diff 2242f3b..HEAD`.

What changed, in plain terms: an option used to save only its result. Now an option is a recipe
plus a list of edits, replayed in order, then locks (backend/multitude/edits.py, service.py). Slow
studies (sun, strategies) run after an edit answers, on request (`/studies`). The browser viewport
was rewritten (web/src/viewport/engine.ts, edit-local.ts, Viewport.tsx), study.ts queues edits and
walks whole options for undo, and the UI was restyled. See docs/DECISIONS.md D15 to D17.

Please try to break these, with concrete counterexamples you actually ran where you can:

1. Replay and locks (edits.compose, _apply_late_locks). Does a rebuild with nothing changed always
   give the same masses? Can a locked mass change, vanish or be duplicated? Is the early/late split
   of locks right when an edit targets a mass the recipe also makes? Does the lock check in metrics
   still mean what it says for late locks, and for an option whose parent is not the option the
   lock was set on?
2. Option identity (edits.option_key, service.geometry_current, freshness_of). Can two different
   designs share an id, so that one overwrites the other's results? Can an unchanged option read
   as stale, or a changed one as current? Check family "fill" (zoning, target), family "manual"
   with and without edits, and options saved before this change (no edits, no base_masses).
3. Deferred studies (service._store, ensure_studies, api routes). Can a stale or missing study be
   shown as current? Can anything read a study that has not run: sheet, compare, strategies,
   rhino payload, freshness, update_brief? Are there races between ensure_studies, add_edit and
   save? Can a result computed for an older brief be stored after the brief changed?
4. Edits maths (edits.apply_edit) against the browser's quick version (viewport/edit-local.ts).
   Find any input where they disagree, or where apply_edit makes wrong geometry: holes, non-convex
   plans, push_wall making a self-crossing plan, mirror flipping ring direction, difference when
   storeys are not aligned, a mass whose height is not storeys x floor height.
5. web/src/study.ts: the edit queue, the undo stack, preview loop, runStudies, applyBrief. Find an
   order of events that loses an edit, installs an old result, or leaves the screen out of step
   with the server. Include a refused edit, and leaving a project while a request is in flight.
6. web/src/viewport/engine.ts: command flows and state. Stuck prompts, a gumball left hidden,
   selection lost or wrong, an edit sent with the wrong targets, ghost ids leaking into a saved edit,
   the construction plane (toCP/fromCP) wrong for rotated lots.
7. Anything that quietly changes a study's numbers: the grammar, metrics or zoning should be
   untouched, and option ids for plain recipes should be what they were.

Report as: verdict on each item, then findings ranked by severity, each with file:line, what goes
wrong, and how you confirmed it. Say plainly if a finding is reasoned but not run. If nothing
serious is found, say so. No style notes.
