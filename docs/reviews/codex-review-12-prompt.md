Review the last commit of this repository (`git show HEAD`), read-only. Report only real defects, each with a counterexample you ran where you can. Rank by severity, and say what you did and did not execute. Write in plain language. Never use the word "provenance". No em dashes.

The change, from a designer's report:
1. `web/src/viewport/engine.ts`: the wheel only zooms; rotation (`orbit`) has no stop at the top and turns the camera's up direction with it; a plain drag on an object moves it (`startObjectDrag`, `objectDrag`); view keys and a view history (`navKey`, `saveView`, `stepView`).
2. `web/src/study.ts`: recipe settings preview until Regenerate (`unsaved`, `previewParams`, `keepShown`, `revertParams`). An edit, a history change, a lock, or leaving the page keeps the preview first. Undo or Revert drops it. `adopt` keeps a newer preview on show.
3. `backend/multitude/service.py` `_start_of`: Draw sets the recipe aside and must never change the geometry, with or without locks and edits. Generating again keeps what was drawn.
4. `backend/multitude/contracts.py`, `grammar.py`: several passages and lowered sides. Old saved projects must load. `repair` and `explore` were updated.

Try hard to break:
- Order of events: preview then edit, preview then lock, preview then undo, preview then switching project, a slow preview reply after Regenerate or Revert, Regenerate twice quickly, Draw while a preview is waiting, floor height slider during a preview.
- Draw then undo and redo; Draw then reload (is `geometry_current` right for the kept base, including after a floor height change?); Draw from fill; Draw with locks; option id collisions among hand-drawn options with different settings.
- Object drag: refused move, locked masses, multiple selection, Alt copy, a drag during a command, snapping, Front and Right views, whether the local result agrees with the server, whether a click still selects.
- Camera: rotating past the top then Zoom Extents, a saved view after maximising, Home and End with parallel views, arrow keys while typing in the command line or in another field.
- Several sides: passages on adjacent sides at a shared corner, lowering a side whose wing was split by a passage, the court width and "passages open" checks in `metrics.py` and evals when there are two passages, and repair's search and its descriptions of changes.

Do not change any file.
