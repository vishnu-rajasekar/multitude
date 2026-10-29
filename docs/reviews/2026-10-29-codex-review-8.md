## Verdicts

Reviewed only `7caf7b0..489fff8`, read-only.

- **N1 / F2: fixed.** Serialized old results migrate to zoning 0.3.0, become stale, and refresh under metrics 0.9.0. Both original wall placements now fail. The previously incorrect pass is replaced.
- **N1 / F3: fixed.** The serialized old coverage failure becomes stale and refreshes to **unassessed**. Resolving the western frontage as a street and the northern edge as an attached neighbour still produces a coverage pass.
- **Version guard: partial.** It catches direct changes in listed modules, but does not fully cover dependencies.

**No new serious runtime defect was found in the scoped changes. This can be the stopping round.** The guard limitations below remain follow-up work.

## New findings

**Medium: the guard can accept method changes without invalidating every affected study.**

In [check_versions.py:23](/Users/apple/Desktop/DEV/Multitude/scripts/check_versions.py:23):

- **Unlisted code escapes checking.** An in-memory change to `graph.py`’s structure calculation dispatch passed with every version unchanged.
- **Shared geometry has incomplete ownership.** `geometry.py` is assigned only to metrics, although structure, solar and zoning also use it. I changed `mass_depth` in memory and bumped only metrics. The guard passed; structure remained “current” and reused its cached result. Forced recalculation changed internal column lines from **1 to 2**. Track the affected consumers or include dependency fingerprints in their calculation keys.
- **Strategies tracks the wrong version combination.** Runtime keys include both `ADAPTER_VERSION` and `RULES_VERSION`, but the guard checks only `RULES_VERSION`. A valid adapter-only bump is incorrectly rejected. Check the combined runtime version.

The `facade_sun.py` assignment to solar is appropriate.

## Checks run

- Reran both F2 placements and F3 through old calculation, JSON serialization, loading/migration, freshness, refresh and reload.
- Ran the added saved-version regression with persistence replaced by serialized snapshots in memory.
- **77 pytest tests passed; 22 requiring temporary files were deselected.**
- Guard mutation checks confirmed direct-change rejection, comment-only acceptance and the limitations above.
- Changed-file lint, the current version check and committed-diff whitespace checks passed.
- No files modified. Actual disk persistence was not tested; pre-existing workspace changes remained untouched.