## Summary

The pilot has useful foundations, but several defects can produce incorrect geometry or results labelled current. The most serious are incorrectly cut passages, reuse of solar results after building heights change, and locks that silently change physical height. Existing tests and evals pass, but do not cover these cases. I changed no files; unrelated working-tree changes appeared during the review, so this was not an immutable snapshot.

## Findings

### [severity: high] Height changes can reuse incorrect studies

File: `backend/multitude/grammar.py:340`

Problem: The geometry hash excludes `height_m`, although solar and metrics read it. After changing floor-to-floor height and regenerating, the graph can reuse results from shorter buildings and label everything current.

Evidence: On Elton, regenerating four-storey court masses after increasing floor-to-floor height reused all three studies. With a 6 m floor height, the reused March sun result was 70.2%; forced recalculation gave 25.6%, reversing the screening verdict.

Suggested fix: Include physical heights in the geometry hash. Add a regression test that changes floor height, regenerates, and compares reused results against fresh calculations.

### [severity: high] Passages cut along the wing instead of through it

File: `backend/multitude/grammar.py:173`

Problem: The cutter’s narrow axis is perpendicular to the wing’s long axis. It cuts a slot along the wing, rather than opening a passage from outside to the court. The trace nevertheless claims that connection exists.

Evidence: On a 60 × 60 m square with 10 m wings, testing every passage side changed the footprint union from one enclosed hole to two enclosed holes. The court remained enclosed in all four cases.

Suggested fix: Rotate the cutter by `ang`, then verify that the resulting opening connects the court to the exterior and has the requested width.

### [severity: high] Locked masses silently change height

File: `backend/multitude/grammar.py:358`

Problem: Locks copy footprints and storeys, but every mass’s height is rebuilt using the current brief. A locked volume therefore changes when floor-to-floor height changes. The lock check compares only footprints and storeys, so it misses this.

Evidence: A locked Elton mass changed from 12 m to 16 m after changing floor height from 3 m to 4 m.

Suggested fix: Preserve the complete physical geometry of locked masses, including height and base. If changing floor height conflicts with a lock, report the conflict explicitly.

### [severity: medium] Metrics reuse omits lock and parent dependencies

File: `backend/multitude/graph.py:32`

Problem: Metrics depend on the lock list and parent geometry, but their cache key includes neither. Identical geometry can inherit checks from an option with different lock requirements.

Evidence: Generating from a parent with `locks=["missing.mass"]` reused its metrics and returned no lock check. Directly recalculating the same child produced `locks: fail`. Locking every existing mass also reused parent metrics without adding a lock check.

Suggested fix: Hash the lock requirements and relevant parent geometry, or calculate lock validation separately from reusable geometric metrics.

### [severity: medium] Court-width limits are not checked after applying locks

File: `backend/multitude/grammar.py:355`

Problem: Court width is checked before locks replace generated masses. Metrics subsequently report court width but never check it against the brief. Locked geometry can therefore violate the current minimum without any failed check, including during repair.

Evidence: On a 60 × 60 m control site, preserving four old wings produced a 20 m court under a new 30 m minimum. Generation succeeded, and every assessed metrics check passed.

Suggested fix: Validate the final court after clipping and applying locks. Report conflicts between locked geometry and the brief.

### [severity: medium] Clearing maximum depth crashes the metrics study

File: `backend/multitude/metrics.py:147`

Problem: `Declared.value` permits `None`, and the UI explicitly submits it for an empty field. The depth check nevertheless adds a tolerance to that value. Other brief values also lack necessary bounds, including average home area and floor height.

Evidence: Setting maximum floorplate depth to `None` raised `TypeError: unsupported operand type(s) for +: 'NoneType' and 'float'`. Clearing “Max depth” in the UI reaches this path.

Suggested fix: Return an unassessed depth check when no threshold is declared. Validate positive denominators and physical dimensions at the API boundary.

### [severity: medium] The fixed context radius drops shadows that reach the site

File: `backend/multitude/solar.py:163`

Problem: Buildings beyond 150 m are removed before the height-and-altitude reach filter runs. That later filter cannot recover buildings whose shadows reach farther than 150 m.

Evidence: Using the shipped context, the cutoff omitted 0.25 h of December shade at one of Ashford’s 690 empty-site grid points. A synthetic distant-wall control produced substantially overstated sun hours.

Suggested fix: Apply the conservative reach filter to all available context. If context availability remains spatially bounded, disclose the resulting uncertainty. The notebook’s claim that the optimisation did not change results is too broad.

### [severity: medium] Empty-site caching ignores changed context

File: `backend/multitude/solar.py:177`

Problem: The baseline cache key contains only day name and site BBL. A solar rerun after changing context can recompute the option while retaining an obsolete empty-site reference.

Evidence: With a shared cache, adding a shading wall left the empty-site 2 h sun fraction at 100%. Running the same inputs without that cache gave 0%.

Suggested fix: Include context, site geometry, location, sampling settings and method version in the baseline key, or invalidate the cache whenever those inputs change.

### [severity: medium] Site changes can install responses from another project

File: `web/src/App.tsx:46`

Problem: Site changes launch project creation without cancelling or identifying earlier requests. Responses update shared state regardless of which site is currently selected. Other pending operations can likewise restore an old option after switching sites.

Evidence: The effect has no cleanup or response guard, leaves the previous project active while awaiting creation, and accepts whichever response completes last. Site selection remains enabled during requests.

Suggested fix: Associate requests with a site/project generation token, discard obsolete responses, and clear dependent state immediately when switching sites.

### [severity: medium] Picking an exploration result can retain development locks

File: `web/src/App.tsx:123`

Problem: The handler calls `setMode('explore')` and immediately calls `generate(p)`. That function still sees the previous render’s mode. If the user was developing an option, the exploration pick is generated with its locks and parent.

Evidence: `generate` reads the captured `mode` at line 57. React’s state update does not change that captured value within the handler.

Suggested fix: Pass generation intent explicitly, including the intended parent and locks. An exploration pick should generate exactly the sampled candidate.

### [severity: medium] Browser reload does not restore the saved study

File: `web/src/App.tsx:49`

Problem: Every application load creates a new project. The UI never uses the available saved-project loading methods, so refreshing loses access to the displayed option, brief and comparison tray.

Evidence: Startup always calls `createProject`; there is no project restoration flow. This falls short of the autosave/reload capability claimed for MT-08.

Suggested fix: Retain and restore the active project ID, or provide a saved-study picker that restores its brief, selected option and comparisons.

### [severity: medium] Rhino clears geometry before starting its undo record

File: `rhino/MultitudePanel/Baker.cs:36`

Problem: Existing site, context and option objects are deleted before `BeginUndoRecord`. A panel bake’s undo record therefore does not enclose those deletions.

Evidence: `Clear` runs at line 36; the explicit undo record begins at line 38.

Suggested fix: Start the undo record before creating layers or clearing objects, and include the entire document mutation in it. Prefer preparing replacement geometry before deleting existing objects.

### [severity: medium] An asynchronous bake can target a different Rhino document

File: `rhino/MultitudePanel/MultitudePanel.cs:79`

Problem: The destination is resolved through `RhinoDoc.ActiveDoc` after the background HTTP request completes. Switching documents while fetching changes where geometry is baked and layers are cleared.

Evidence: The constructor receives a document serial number but does not retain it. The bake callback resolves the active document only after fetching.

Suggested fix: Capture the intended document when the request starts, resolve that same document on the UI thread, and cancel if it has closed.

### [severity: medium] Both Rhino clients discard footprint holes

File: `rhino/MultitudePanel/Baker.cs:107`; `rhino/multitude_rhino.py:63`

Problem: Both extrusion helpers use only the exterior ring. Interior courtyards or voids become solid geometry, so Rhino can disagree with the backend.

Evidence: Neither helper processes rings after index zero. The shipped building dataset contains two footprints with interior rings. This finding is based on code inspection, not a live Rhino run.

Suggested fix: Add interior profiles to the extrusion, with correct orientation, and verify resulting solids and volumes against polygons containing holes.

### [severity: low] Lot-line wall area classifies entire edges by their midpoint

File: `backend/multitude/metrics.py:64`

Problem: An edge that only partly follows the lot boundary is counted wholly or omitted wholly according to its midpoint.

Evidence: An L-shaped control site with 20 m of actual boundary contact should report 60 m² for a 3 m storey. The function reported 90 m².

Suggested fix: Measure the length of each facade segment that coincides with the lot boundary within the declared tolerance.

## What looks solid

- GFA uses storey-by-storey unions and correctly avoids double-counting overlapping footprints in the existing controls.
- Facade orientation correctly handles clockwise court-hole rings and counter-clockwise exterior rings.
- Sun-position checks agree closely with the independent pvlib reference. Shadow direction and analytical length controls pass.
- Generated options stayed inside their lots and avoided overlaps in the existing random eval.
- Repair distinguishes an exhausted search from an incomplete budget. Its level-area disruption measure accounts for removed storeys when floor height is unchanged.
- The documentation clearly limits zoning, weather, daylight and engineering claims. However, claims of exact dependency tracking and unchanged locked masses exceed the demonstrated behaviour.

## Checks you ran and their results

- Read the required records, handoff, named backend and client code, tests and eval harness.
- Standard `uv` test invocation was blocked by cache permissions. Direct pytest initially encountered unavailable temporary storage.
- Ran geometry, metrics and solar tests with file capture, bytecode writing and pytest caching disabled: **17 passed**.
- Ran the four existing API and repair test functions using in-memory file storage: **4 passed**. Actual disk persistence was not verified.
- Ran all nine eval functions with project saving disabled in memory: **9 passed**. Report and history files were not written.
- Ran targeted controls for passages, height-dependent reuse, locks, court limits, nullable depth, solar context filtering, baseline caching and partial lot-line walls. Results are reported above.
- Did not run a browser interaction test, web build or live Rhino session.