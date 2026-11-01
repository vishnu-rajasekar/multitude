Reviewed HEAD `7caaedd`. No P1 finding established. No files were written. Concurrent working-tree changes appeared during review; findings below refer to HEAD.

1. **P2: Missing performance files prevent the entire API from starting.** [performance.py:58](/Users/apple/Desktop/DEV/Multitude/backend/multitude/performance.py:58)  
   Sky, room-table and weather files are read during import, outside study error handling. Simulating a missing `sky_jfk_mf1.npz` made importing `multitude.api` raise `FileNotFoundError`. The designer loses access to saved projects and modelling too. The daylight benchmark imports this module, so its missing-file rebuild path cannot recover that case.

2. **P2: Weather and stored-file changes can still leave results falsely current.** [performance.py:58](/Users/apple/Desktop/DEV/Multitude/backend/multitude/performance.py:58)  
   Checksums are captured once at import, while energy rereads weather during computation. In memory, raising weather temperatures by 10 °C changed heating from **877.5 to 164.5 kWh**, without changing the fingerprint. Simulating replacement file bytes also left **E12 and E13 passing**. This leaves round 19 findings 8–9 partially open and contradicts [CASE_STUDY.md:106](/Users/apple/Desktop/DEV/Multitude/docs/CASE_STUDY.md:106). Rebuilding tables within the benchmark process has the same stale-checksum problem.

3. **P2: Shared walls remain wrong when adjoining heights cross part of a storey.** [performance.py:107](/Users/apple/Desktop/DEV/Multitude/backend/multitude/performance.py:107)  
   Exposure is decided at the storey midpoint and applied to its whole height. Two adjoining 20 × 12 m masses, one 6 m tall with two storeys and one 4 m tall with one storey, produced **556 m² outside wall instead of 544 m²**. Room placement and weighting inherit the error. Round 19’s separate-storey fix handles detached masses but leaves this adjoining case open.

4. **P2: Room fit checks ignore height.** [performance.py:176](/Users/apple/Desktop/DEV/Multitude/backend/multitude/performance.py:176)  
   Production checks the room’s plan only. A **2 m tall** 20 × 12 m mass received **16 assessed rooms, 100% wall coverage and daylight results**, although the assumed room is 2.7 m high and its window head is 2.4 m. Such floor heights are accepted through Brief. These should be excluded or explicitly unassessed.

5. **P2: Decide hides stale geometry and incomplete assessment.** [DecidePage.tsx:57](/Users/apple/Desktop/DEV/Multitude/web/src/pages/DecidePage.tsx:57)  
   The comparison renders numbers without freshness or execution-state labels. After changing floor height, retained comparison options can have stale geometry while the heading still says “Same lot, same brief.” Its green “Failing checks: none” also excludes structural failures and does not distinguish unassessed checks. This is stronger than the evidence available.

6. **P2: A failed performance study is presented as unsuitable geometry.** [EvaluatePage.tsx:107](/Users/apple/Desktop/DEV/Multitude/web/src/pages/EvaluatePage.tsx:107), [EvaluatePage.tsx:127](/Users/apple/Desktop/DEV/Multitude/web/src/pages/EvaluatePage.tsx:127)  
   Injecting a study exception returned `exec_state="error"`, freshness `current`, no pending work and no rooms. Evaluate consequently displays **“No walls long enough to hold a room”**, with a current badge, rather than the error. Decide likewise supplies no execution-error warning. The decision sheet does report the exception correctly.

7. **P2: The decision sheet drops the limits of its performance numbers.** [sheet.tsx:157](/Users/apple/Desktop/DEV/Multitude/web/src/sheet.tsx:157), [sheet.py:74](/Users/apple/Desktop/DEV/Multitude/backend/multitude/sheet.py:74)  
   The sheet prints daylight, heating, cooling and overheating, but omits assessed-wall share, assumed room dimensions, no-blinds scope and reference-test limits. Although assumptions arrive in the payload, the sheet never renders them. Metric notes are hover titles, which do not survive printing. A recipient cannot tell that these describe assumed perimeter rooms rather than the whole building.

8. **P2: Localhost accepts reads and mutations from arbitrary web origins.** [api.py:21](/Users/apple/Desktop/DEV/Multitude/backend/multitude/api.py:21)  
   Wildcard CORS combines with unauthenticated project endpoints. TestClient requests from `https://untrusted.example` received successful preflight and read responses; project creation also returned **200 with `Access-Control-Allow-Origin: *`**. Any browser permitting that localhost connection can expose or alter saved work. Browser-specific local-network restrictions were not tested.

9. **P2: Rebaking deletes designer-owned objects placed on Multitude layers.** [Baker.cs:93](/Users/apple/Desktop/DEV/Multitude/rhino/MultitudePanel/Baker.cs:93), [multitude_rhino.py:52](/Users/apple/Desktop/DEV/Multitude/rhino/multitude_rhino.py:52)  
   Both clients delete every object on the affected layers without checking ownership tags. Adding a detail to an option layer, then rebaking that option, deletes the detail. Site and context layers are also cleared. The undo-record fix remains present, but it does not prevent this deletion. **Code reading only; Rhino was unavailable.**

10. **P3: Unknown context heights differ between analysis, export and Rhino.** [export.ts:126](/Users/apple/Desktop/DEV/Multitude/web/src/viewport/export.ts:126), [Baker.cs:66](/Users/apple/Desktop/DEV/Multitude/rhino/MultitudePanel/Baker.cs:66)  
    Performance assumes **12 m**, `.3dm` and `.glb` export substitute **3 m**, and Rhino baking omits the building. Lot **1016320015** has an unknown-height building in its export context. Neither export marks the substituted height, so the handed-over surroundings disagree with the study assumptions.

Checked and found sound:

- Round 19’s original underside, no-outlook, operative-temperature, adaptive-range, exposed-floor and roof-shading regression cases pass.
- **101 selected tests passed across two runs**, including three workflow tests with saving replaced by in-memory storage.
- An in-memory deferred-study restart recovered missing studies and finished current.
- All **189 saved projects** parsed as independent in-memory copies. Zoning migration preserved stored mass geometry. Three representative projects completed their studies without changing masses.
- The Ashford starting example reproduces: **9,673 m², FAR 3.51, 35% daylit rooms, 34 kWh/m² heating and 395 overheating hours**.
- Network data acquisition uses fixed HTTPS endpoints and records source checksums. The tested encoded project-path traversal returned 404.

Saved projects had a median size of **0.135 MB**. The largest with rooms was **1.84 MB**, taking about **22 ms** to serialise. Older files reached **18.1 MB**; one took **258 ms** to serialise before disk I/O. That is measurable editing overhead, but I could not establish disk-save latency.

The sandbox blocked temporary-file creation and `uv` cache initialisation. I used the existing Python environment, in-memory project copies and disabled disk saving. I could not verify real filesystem saves, a live browser workflow with isolated storage, browser-generated exports, Rhino behaviour, or fresh Radiance/EnergyPlus runs.