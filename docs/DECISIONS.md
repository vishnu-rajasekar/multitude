# Decision record

Each entry: decision, why, consequence, status. Reversible defaults are marked as such.

## D1. Project name is Multitude (28 Oct 2026, user)
Previously "SE". Task IDs use MT-. Original pack kept in `archive/`.

## D2. Dedicated git repository (28 Oct 2026, user)
The folder previously sat inside a home-folder repo with no commits. Multitude now has its own repo.
Commits are local only. Nothing is pushed without the user asking.

## D3. Pilot deadline 31 Oct 2026 (user)
The demo supports a job application. Scope is the smallest convincing Release 1 to 3 slice,
not the full roadmap.

## D4. Study area: East New York, Brooklyn CD 305 (Claude, reversible)
Three vacant, city-owned R6 lots with different shapes close together. Low-rise context with a few
taller blocks, which gives a meaningful shadow study. See `docs/DATA_REGISTER.md`.

## D5. Metric CRS EPSG:32118 with a local origin (Claude)
NAD83 / New York Long Island in metres. All areas, distances and solar geometry computed there.
WGS84 only for map display and data exchange.

## D6. Stack (Claude, following the handoff proposal)
- Backend: Python 3.13, FastAPI, Shapely 2.2, pyproj 3.8, pydantic 2. Managed with uv.
- Frontend: React + TypeScript + Vite + MapLibre GL (BSD-3), no paid basemap. A blank white style
  with the project's own GeoJSON layers.
- All open source, no paid services.

## D7. Rhino is a client of the same API (28 Oct 2026, user requirement; Claude design)
The backend owns geometry. The web app and a Rhino 8 Python script both call the HTTP API. The Rhino
client creates real Rhino geometry (extrusions on named layers) and can send parameters and locks
back. No geometry logic is duplicated in Rhino.

## D8. Saved studies as versioned JSON files, not SQLite, for the pilot (Claude, reversible)
Easier to inspect, diff and reload. Each saved run stores its inputs, input hashes, method versions
and results. SQLite can replace it later without changing the API.

## D9. One canonical schema (Claude)
Pydantic models in `backend/multitude/contracts.py` are the single source. JSON Schema is exported
from them and TypeScript types are generated from that schema. A check fails if the generated
types are out of date.

## D10. Rhino dockable panel via C# plugin hosting the React app (28 Oct 2026, user requirement; Claude design)
The user wants Multitude as a dockable Rhino panel. Plan: a small C# Rhino 8 plugin (RhinoCommon + Eto)
with a dockable panel that holds a web view showing the same React app, and a message bridge so the
panel can ask Rhino to bake geometry or read a selection. React/TypeScript stays the one UI;
C# only does Rhino-specific work. Environment checked: .NET SDK 8.0.419, Rhino 8, RhinoCommon package
in the local NuGet cache. Scheduled after the browser slice works (task MT-12).

## D11. Agreed: pages, zoning envelope, spatial verbs, browser viewport (28 Oct 2026)
After the user's review: the app becomes a sequence of pages (Site, Rules, Brief, Massing, Studies,
Compare, Object), drawn in `/workflow.html`. The site page uses a dark city map after Senseable City
Lab. Zoning limits come from the Zoning Resolution text, each tagged with its section. Massing moves
from two fixed families to named spatial verbs from Operative Design (Di Mari and Yoo, 2012).
A real Rhino viewport cannot run in a browser (Rhino Compute is headless, Windows only and needs a
licence), so the browser gets a three.js viewport and the Rhino panel stays for work inside Rhino.
The user agreed ("agreed") and asked for a cleaner UI organised by use case, and for manual
editing that behaves like Rhino rather than a generic three.js scene. Built the same evening.

## D12. Viewport on plain three.js, not react-three-fiber or COMPAS (28 Oct 2026)
The user asked for Rhino-like manual editing in the browser and mentioned their COMPAS viewer
work in the Bonobo project. COMPAS viewer is a desktop (Qt/OpenGL) app and cannot run in a
browser, so it was not reused. The viewport is written directly on three.js so Rhino's
interaction model (four views, right-drag navigation, window/crossing selection, gumball,
command line) can be copied exactly instead of fighting a component library's defaults.

## D13. Spatial verbs limited to straight extrusions for now (28 Oct 2026)
Every metric, check and sun study is exact for plans extruded between two heights. Verbs that
need sloped or twisted solids (skew, twist, bend, inflate, smooth taper) wait for a solid kernel
(manifold3d is the candidate: free, open source, Python and browser). Taper is offered as a
stepped version and says so.

## D14. Structure and climate as studies in the graph (28 Oct 2026)
Structure is a fourth study keyed on geometry and the few brief values it reads (system, floor
height, services zone, clear height, net to gross). Climate rules read a hashed subset of the
weather-file summary. Changing the structural system reruns only structure (eval E8).

## D15. No geometry kernel; nothing borrowed as code from hackathon projects (30 Oct 2026)
The user asked not to write a kernel from scratch and to see whether AECtech hackathon projects
could be borrowed. Checked the AECtech hackathon archive (2015 to 2026) and the licences of the
closest candidates.

| Project | Licence | What it is | Decision |
|---|---|---|---|
| Rhino Anywhere (NYC 2023) | MIT | Streams a running Rhino over WebRTC, sends commands | No. Needs a licensed Rhino for every viewer, and its authors call it a proof of concept. The real answer for Rhino users is our dockable panel. |
| GHModifiers, "grass(grass(grass(hopper)))" (London 2026) | none stated | Blender-style modifier stack for Grasshopper | The idea only, not its code: it has no licence, and it is C# inside Rhino. Our edit list (D16) is the same idea. |
| UpZone (NYC 2024) | none stated | NYC zoning volume via an LLM and Grasshopper | No. No licence, needs paid services, and we already read the text ourselves. |
| CloudHopper (NYC 2025) | not clear | Grasshopper in the cloud | No. Different problem. |
| Monkeys on Keyboards (Boston 2025) | none stated | Collaborative 3D canvas | No. No licence. |
| Hackuble (UK 2021) | not checked | Browser generative modelling running C# | No. Runs user scripts; does not give Rhino-style modelling. |

No licence means no right to reuse, so those were ruled out whatever their quality. For a kernel,
the free candidates are Manifold (Apache-2.0), replicad and OpenCascade.js. None is needed yet:
a mass is a plan pushed up between two heights, Shapely does the plan sums on the server, and
every metric stays exact. A mesh or B-rep kernel would make those metrics approximate and add
megabytes to the page, to gain sloped and twisted solids we cannot yet measure. Chili3D is
AGPL-3.0 and xeokit is AGPL too, so both are out. Add Manifold when a sloped verb is worth its cost.

Fonts: Geist Sans and Geist Mono, OFL-1.1, through Fontsource.

## D16. An option is a recipe plus edits (30 Oct 2026)
The user reported that regenerating to reduce the floor height removed the verbs. The cause was
in the model: a verb saved only its result, as an option with no recipe. Now each change is a
step (`contracts.Edit`) and `edits.compose` builds an option as recipe, then edits in order, then
locks. Consequences:
- Changing storeys, depth, floor height or the fill target plays the edits again.
- Heights in edits are storeys, so they follow the floor height.
- A step that can no longer apply is skipped and says why; a brand-new edit that cannot apply is
  refused, because the designer is looking at it.
- Undo walks whole options, so it is exact and covers sliders, verbs and drags alike.
- Repair keeps the edits: it changes the recipe underneath them.
- Family "fill" joins "court" and "bars", so a fill can be edited and refilled. Hand-saved
  options from before this have only their result, which becomes their starting point.
- Locks apply last. Old edits still play for a locked mass, so what they made elsewhere is rebuilt.
  New edits may not target it.

## D17. Slow studies follow an edit instead of holding it up (30 Oct 2026)
Timing a small edit: 4 ms geometry, 75 ms metrics, about 700 ms sun study. So an edit now answers
after geometry, metrics and structure, and the sun study and the strategies run when the
designer pauses. A slider previews without saving, and saves on release. The viewport shows an
edit at once and redraws only masses that changed. Anything that needs every study (the
comparison, the sheet, opening an option) still gets them, because reading an option runs what
is missing. A brief change reruns only the options in view; others say they are stale until
opened. Stale history no longer keeps its bulky data (one project had reached 18 MB).

## D18. Recipe settings preview until Regenerate; Draw keeps the massing (31 Oct 2026)
The designer asked for a Regenerate button, and found that Draw wiped the generated massing. So
every recipe setting now previews at once, and nothing is kept until Regenerate. This replaces the
save-on-release part of D17. Several settings become one option and one undo step. A preview is
not lost: an edit in the viewport or leaving the page keeps it first, and Undo or Revert drops it.
Draw sets the recipe aside. What the recipe made becomes the base and the edits stay in the
history. If they would not land on the same result, which locks can cause, the finished massing
becomes the base instead, so this step never changes the geometry. Picking a recipe afterwards
replaces that base and plays the edits again, so what was drawn stays.

## D19. Navigation follows Rhino; OpenGeometry would not help with that (31 Oct 2026)
The designer asked whether the OpenGeometry kernel would make the viewer feel like Rhino. It would
not. It is geometry code (MPL-2.0, Rust compiled for the browser) with no camera or navigation
controls, it runs on three.js, and its README says its APIs are still changing. How a viewer feels
comes from our own input code, because we use no three.js controls library at all. It stays a
candidate for sloped forms, next to Manifold (D15).
Changed to match Rhino: the wheel only zooms; rotation turns about the vertical through the target
then tilts about the view's horizontal, with no stop at the top and no easing; 50 mm lens; dragging
an object moves it; arrow keys, Page Up and Page Down, Home and End move the view; the cursor
is a crosshair while picking a point. Our earlier guess told trackpads from mice by fractional
scroll steps, but a Mac sends those for a mouse too, so scrolling orbited. Now nothing guesses:
Option+scroll rotates and Shift+scroll pans for anyone without a right button to drag.
Not matched: Ctrl+Shift+right-drag does not rotate parallel views, because picking in them assumes
they stay square to the plane. McNeel's help pages refused automated reading, so this follows their
search excerpts and memory of Rhino, not a side-by-side test in Rhino.

## D20. Lot lines are offset as one line; Fill's walls are tidied inward (31 Oct 2026)
The designer saw fins and kinks on Fill. Each lot-line segment had its own rectangle of yard or setback, and on a bent line the rectangles splayed apart, leaving thin wedges of "buildable" land inside the yard. That was wrong in law as well as ugly, so yards and setbacks now join at bends of up to 45 degrees and run on to a side lot line skewed by up to about 30 degrees. This can reach slightly past the true distance from the lot line, so the envelope is a little smaller: the stricter reading, and a choice not checked by a zoning professional. Bands that grant something, like the wide-street portions, stay exact, because a join there added floor area (review round 18). Fill also tidies its plans: slivers under 2 m wide, corners under 1.5 m², and court arms under 8 m wide go. It cuts walls only inward, so the plan stays inside the limits, at the cost of a little floor area, which the recipe makes up elsewhere. Real jogs in a lot line that are too big to count as noise stay, because the law follows the lot line.
Two more faults found on the way: a base storey crossing 75 ft stood on the shallower rear yard's plan, so Fill failed its own envelope check; and a partial top storey was cut along map north. Each storey now fits over its whole height, and the cut is square to the plan's long side. The court and bars recipes are unchanged, and can still make wedge-shaped wings on an irregular lot.

## D21. Fast daylight and energy by stored physics, checked against slow engines; no GPU or AI model yet (31 Oct 2026)
The user asked for daylight, energy and comfort modules like ClimateStudio, and for a quicker method than
annual runs of 8 minutes or more: surrogates, Cyclops, NVIDIA tools or AI simulation firms.
Chosen: for a massing, the room is an assumption, so tracing light around it is done once per facing with
Radiance and stored. Each option only needs a sky mask per window. Energy uses the ISO 13790 hourly room
model, shaded by the same masks. Measured against Radiance and EnergyPlus; see `docs/SIMULATION_RESEARCH.md`.
Rejected for now:
- Cyclops as an engine: needs an NVIDIA card and Grasshopper, and its beta expires every 90 days.
- Accelerad as a dependency: needs NVIDIA. Kept as the fast route to the reference on such a machine.
- A trained surrogate: physics has a shortcut here, and a surrogate needs a validated slow evaluator
  first (handoff). Now that the evaluator exists, wind is the first candidate.
- Ladybug Tools as a library: AGPL-3.0 would cover the whole app. Our models and charts are our own.
Assumed and shown in the app: one room type, IECC 2021 zone 4A envelope values, no blinds.
The app needs neither Radiance nor EnergyPlus: it reads stored files in `data/climate/`.

## D22. USD BRep (NVIDIA SMLib): not now; a candidate for hand-over, not for the model (31 Oct 2026)
The user asked about SMLib for USD B-reps that AI can use downstream. NVIDIA released USD BRep this month
(first public release 8 Oct 2026, Apache-2.0): SMLib solid modelling with a Python interface, read and
written as `BrepArray` prims in USD.
Not adopted now, for four reasons checked today:
- The PyPI package has builds only for CPython 3.12 on Linux and Windows. There is none for macOS, and we
  run 3.13 on an Intel Mac. Building from source is possible and was not tried.
- The USD schema (`omniSolid`) is a proposal, so another tool may not read these files. Reported limits
  include repairs that can fail without saying so.
- Every mass is a straight extrusion, and metrics stay exact because of it (D15). A kernel adds nothing to
  what we measure until we model sloped forms.
- For AI downstream, the useful thing is already what we store: a recipe, a list of named edits and metrics
  in checked JSON. An agent can read, edit and replay that. A B-rep tells it shape, not intent or rules.
Where it could fit: an export next to .3dm and .glb, for tools that want solids in USD; and a candidate
kernel for sloped forms, next to Manifold and OpenCascade.js. Try it when a user or downstream tool actually
needs USD, on a Linux or Windows worker. Not tested by me; this rests on its docs and package listing.


## D23. Modelling follows Rhino exactly: Undo inside commands, curves as objects (4 Nov 2026, user)
The user set v1.0.1's direction: manual modelling must behave exactly like Rhino, because Rhino's
UX is what designers already know; verbs sit one level above it (D24 onward). First changes:
- **Undo inside a command** removes only the last input (a polyline point, the last copy placed),
  by Ctrl+Z, a typed Undo or the Undo option in the prompt; the model is never stepped back past
  the start of the command. The command keeps its answers; Undo drops the last one, takes back any
  change it made, and plays the rest again quietly. Before this, Ctrl+Z during Polyline undid the
  previous change to the model.
- **Curves are objects** (`contracts.Curve`). Line, Polyline, Rectangle and Circle make curves on
  the active view's construction plane; ExtrudeCrv makes masses from closed flat curves and keeps
  the curves (Rhino's DeleteInput=No). Box still makes a mass directly, as in Rhino. Move, Copy,
  Rotate, Scale, Mirror and Delete act on curves; studies ignore them.
- **Each view has its own construction plane.** Top and Perspective start in plan, Front and Right
  upright, all lined up with the lot (or the world, from the status bar). The grid is drawn on each
  view's own plane. CPlane acts on the active view: a point moves the origin; 3Point, Elevation,
  Object (a face of a mass or a flat closed curve), World (Top, Front, Right), Lot and Previous.
  Typed x,y,z are in the active view's plane; a leading w means world. Drawing commands use the
  active plane; Box stays a plan box in the lot frame until masses can be solids (step 2). World
  planes pass through the lot's centre rather than the data's origin, which is far away and means
  nothing to a designer.
- **Planar starts off, as in Rhino** (the user, 4 Nov, after trying step 2: "match rhino"). A point
  picked without a snap lands on the active CPlane. Planar is a toggle in the status bar; on, later
  points stay on a plane through the last one, which is how Multitude behaved before.
- **Option letters, as in Rhino** (the user, 4 Nov). Each option in a prompt has one underlined
  letter: its first letter if free, else its next capital, else another letter of its name.
  Typing that letter and pressing Enter or Space chooses the option (a number then asks for its
  value; a choice moves to the next value). Letters that are values themselves (N, E, S, W for a
  side) are never used, so typing them still gives the value.
- **Curves draw in front of the grid.** The grid is drawn first and writes no depth, as Rhino
  draws it. Before, a curve on the grid's plane lost about half its pixels to the grid in
  Perspective (369 against 679 bright pixels in the same view). Curves stay 1 pixel wide, Rhino's
  default.
- **Puncture takes an alignment and an angle** (the user, 4 Nov). Align=world (east, as before),
  mass (its longest edge) or cplane (the active view's CPlane, recorded when placed), then Angle
  turns the hole further. A puncture placed earlier has neither, so it rebuilds exactly as before.
- **Option ids do not change.** `edits.py` is now version 0.5, but option ids keep the key
  `edits/0.4.0`: every edit valid before replays to the same masses. `scripts/saved_projects.py`
  rebuilds every saved option and compares id and geometry with a record taken on the previous
  commit (1,889 options, identical); `check.sh` runs it when a record exists.

## D24. Solids with the Manifold kernel; Rhino's deformations; Booleans on any shape (4 Nov 2026)
The user chose smooth slopes and twists now (3 Nov), not storey steps. D15 had said to add a
kernel "when a sloped verb is worth its cost"; it now is. Manifold (`manifold3d`, Apache-2.0)
does the geometry (`solid.py`, `solid_edits.py`).
- **Storage.** A mass that is a plan pushed straight up is stored as before, so saved options and
  every exact calculation on them are unchanged. Any other shape is a closed mesh in `Mass.solid`;
  its footprint is its outline seen from above, its height runs from lowest to highest point,
  storeys are the brief's floor height that fit. After every change, a result that is a straight
  extrusion again is stored as one (judged by volume: outline area times height). A deformation
  that only changes the plan (a bend or shear lying flat) is applied to the outline itself, so it
  stays exact.
- **Measuring.** Floor plates of a sloped mass are slices at mid-storey (declared). Areas, facades,
  depths and overlaps are measured on those storeys; the lot check uses the exact outline from
  above and the envelope check subtracts the envelope solid from each sloped mass. Curved faces
  are flat pieces about a metre across: a 45 degree twist is about 0.3% off in volume, its plates
  within 0.03%.
- **Commands, as in Rhino.** Twist (axis, angle or two reference points), Bend (spine, point to
  bend through; the spine keeps its length), Taper (axis, start and end distance, Flat), Shear
  (origin, reference point, angle; across the line in the active construction plane), Array (counts
  and spacings, one edit), BooleanUnion, BooleanDifference (deletes the cutters) and BooleanSplit
  (keeps both parts), on any shape. ExtrudeCrv takes upright curves along their plane's normal.
  Move, Copy, Rotate, Scale and Mirror move a solid's mesh. Ghosts come from the server.
- **Older commands refuse sloped masses**: Storeys, PushWall, redrawing a plan, and the ten v1
  verbs, with a plain message. Face push and pull on a solid is not done yet.
- **Old edits replay unchanged.** A BooleanDifference made before carries no `exact` flag and keeps
  its storey-line rule; new ones carry it. `scripts/saved_projects.py`: all 1,889 saved options
  rebuild with the same ids and geometry.
- **Studies parked by the user** (sun, climate strategies, structure, daylight and energy) do not
  run on an option with a sloped mass and say so as an unassessed check. The Rhino bake refuses
  such options and points to .3dm export, which writes them as meshes.
- **Speed.** Deformations work on all points at once and their results are kept for replays; the
  envelope solid is kept per envelope. An edit with a twisted 10-storey mass in the model takes
  about 240 ms on this machine (replay about 90 ms, envelope and setback checks about 140 ms),
  against about 75 ms with straight masses only. Close to the 250 ms aim of eval E11.
- **Plates simplified to 1 cm for measuring (8 Nov).** Recording the demo found that with a twisted
  and a bent mass together a move took about 750 ms and a bend about 1 s: a slice of a curved mesh
  has a point every few centimetres, and the setback and facade checks walk every edge. Plates of
  sloped masses are now simplified to within 1 cm before they are measured (metrics 0.17); a plate's
  area changes by under 0.05%. The same move takes about 260 ms, the bend about 265 ms (median of
  five, the app's own call with slow studies deferred). Still just over the 250 ms aim. The lot and
  envelope checks still use the exact solids.
- **Notch cuts the building's corner (8 Nov, user chose this over square Court corners).** Court's
  wings meet on a diagonal, so a notch in one wing left the neighbouring wing's half of the corner
  standing: the "kinked corner" in the demo. Notch has a new option, Cut: `building` (the default
  for new placements) takes the same bite out of every mass at that corner from the same level up,
  leaving locked masses and naming them; `mass` cuts the selected mass only. Placements saved
  before carry no Cut and keep the old behaviour (verbs 0.3).

## D25. Evaluation reopened: heatmaps on the floors, then windows, facades and the envelope (8 Nov 2026, user)
After the demo the user said Evaluate "feels like a gimmick": the numbers are real physics, but
nothing on the page but the massing can change them. The user asked for, and chose (8 Nov):
- **Heatmaps like their reference image**, as the default everywhere: ten bands from navy to cream
  (colours read off the image, `web/src/bands.ts`), banded so a colour can be matched to the legend;
  a stepped legend with the low and high values at its ends. The Evaluate view is the model cut
  open: white slabs, glass walls, no roof, each room's floor coloured; a slider cuts the building at
  a storey. Daylight is drawn point by point: each point's share of daytime hours (8:00 to 18:00)
  with 300 lux or more, on the 0.6 m grid the study already computed. Energy and comfort have one
  number per room, so the room's floor takes one colour. The year map on the Climate tab uses the
  same bands; its grey "comfortable" band is gone (the note gives the range instead).
- **Rooms side by side along every wall** (up to 1,200 rooms; above that they are spaced out and
  stand for their share), so the floors show the whole perimeter, not samples. Each room's grid is
  spread across its share of the wall (3.6 to 7.2 m). In a narrow wing the rooms from opposite
  walls overlap in the middle; the view shows the better-lit of the two there. A 6-storey court on
  Ashford Street: 648 rooms, about 5 s for the deferred study (was 144 rooms, about 1.7 s); the
  daylight sum was regrouped so it does not repeat work per room (performance 0.4, daylight 0.3).
- **Next, in this order:** wall-to-window ratio per facing (one value, or N, E, S, W) and four
  window layouts (punched, ribbon, floor-to-ceiling, paired), each with its own Radiance room
  tables; four facade systems (rainscreen, curtain wall, masonry cavity, precast concrete) with
  generic build-ups and section drawings from `research/Facades`; envelope physics from the user's
  own Polimi course (ABECE: ISO 6946, ISO 10077-1, ISO 12631 / EN 13947, ISO 13788 surface
  condensation, their THERM values), feeding U-values and g-values back into energy, daylight and
  comfort. Physics shortcuts only for now: no trained model, no EnergyPlus or Radiance runs in the
  app. Both US (ASHRAE 55, IECC, LM-83) and European (EN 17037, ISO 17772 / EN 16798) standards;
  the user will pick the region's own later.

**Windows (8 Nov, step 3).** The brief now holds the glazing for the room study: a layout
(punched, ribbon, floor to ceiling, paired; `windows.py` turns a ratio into window rectangles)
and a wall-to-window ratio, one value or one per facing (N, E, S, W). WWR is glass opening over
the room's width times a 3 m storey; each layout holds 15% up to what fits (punched 80%, ribbon
and floor to ceiling 90%, paired 67.5%). Every option is studied with the same windows, like the
structural system. The default is punched at 40% (the old assumed window was punched at 37%).
- **Daylight tables per layout.** Radiance tables for each layout at steps of 15% (and its
  maximum), 24 facings each: 552 runs, about 9 minutes, now at four times the old rays
  (`-ad 16384 -lw 5e-5`), 4.8 MB in `data/climate/room_tables_v2/`. Between steps the tables
  are blended by area. Eval E12b, threshold set first: the blend may cost at most 1 point of
  daylight autonomy over Radiance's own noise. Measured: 1.3 to 1.9 points against noise of 1.7;
  at 40% the blend is unbiased (within 0.3 points either way).
- **Fast vs strict Radiance (E12) moved from 4.9 to 6.8 points on the worst lot** (limit 7, set
  before; 4.9 on average over 191 rooms, same verdict for 90%). The fast method has always read
  high; about 1 point of the change is the more precise tables, the rest the larger default
  window. It passes, with little room: the next thing to look at is how the fast method counts
  light reflected off neighbours. *Done the same day, see "Light off the street" below: 3.6.*
- **Energy** takes each room's glass area from its layout and ratio (energy 0.3).
- **The 3D view** draws each room's wall solid with its windows cut out, so the layout and ratio
  can be seen on the model.

**Envelope (8 Nov, step 4).** The brief also holds the facade system (rainscreen, curtain wall,
masonry cavity, precast concrete), the window frame (aluminium, PVC-U, timber, steel) and the glass
(double solar control, double low-e, triple). `envelope.py` works out, with sources:
- **Wall U** by ISO 6946 from a generic build-up per system (after *Modern Construction
  Envelopes*): a well-ventilated cavity and what is outside it are left out; ties and connectors
  through the insulation add the Annex D correction; rainscreen brackets a declared 0.06.
  Rainscreen 0.26, masonry cavity 0.19, precast 0.25 W/m²K (the old assumed wall was 0.36).
- **Window U** by ISO 10077-1 for each window the layout draws: glass, frame and glass edge.
  Aluminium frame values from the user's ABECE THERM model (Schueco AWS 70.HI); PVC-U, timber and
  steel from the standard's tables (timber's Uf read off its figure, declared).
- **Curtain wall U** by ISO 12631 with the ABECE FW 60+ module; with the module's own glass share
  it gives 1.904 W/m²K against the 1.906 of the ABECE spreadsheet (a test).
- **Cold surfaces** by ISO 13788 for the coldest month of the weather file, at 20 °C and 50%
  inside as in ABECE: walls against mould (80% surface humidity), glass, frames and junctions
  against the dew point. Junction factors exist only where ABECE modelled them in THERM (the
  aluminium window and the curtain wall); other frames are shown "not assessed".
- **Into the study:** per room, wall U, window U, the glass's g-value and the glass share of the
  opening go into energy and sun; daylight scales with the glass's light transmittance times the
  glass share (the tables were traced through unframed glass of 0.6). Default: rainscreen,
  aluminium, double solar control. On the Ashford court, heating fell from 33 to 26 kWh/m² with
  masonry cavity walls.
- **Facade tab:** a section through one storey drawn from the same build-up, with each layer's
  thickness and conductivity, the U-values and the surface checks.

**Both standards (8 Nov, step 5; the user: "both standards, but one specific to the region will be
used later").** The room study reports US and European measures side by side; the Daylight and
Comfort tabs have a Standard switch for which one the tables and floor colours show.
- **Daylight:** IES LM-83 as before (55% of the floor at 300 lux for half of 8:00 to 18:00), and
  EN 17037 for vertical openings: half the floor at the target and 95% at the minimum, each for
  half of the daylight hours (minimum 300/100, medium 500/300, high 750/500 lux). Daylight hours
  are the hours the weather file's sky is not dark. Both come from one light calculation over the
  union of their hours.
- **Comfort:** ASHRAE 55 adaptive (80% acceptable) as before, and EN 16798-1 / ISO 17772-1
  adaptive Category II: 0.33 x running mean + 18.8 + 3 K, the running mean weighted 0.8 a day,
  applying from 10 to 30 °C.
- Not yet: choosing the standard from the region, and EN 17037's other parts (view out, sunlight
  exposure, glare).

**Light off the street and the neighbours (8 Nov, after the user chose daylight accuracy first).**
E12 sat at 6.7 against a limit of 7, and almost all of it was bias: the fast method read high.
Captured strict Radiance runs of the five bench cases, then tried changes against them before
touching the app. Two causes, both physical, no fitted constants:
- **The tables are traced over open, sunlit ground**, so about 7% of their light comes off the
  ground. In a street the ground in front is mostly in shade, and below the horizon a window often
  sees the facade opposite. Each table is now traced a second time over black ground (552 runs,
  6 minutes; the difference is stored at half precision beside each table). That part counts only
  as far as the street sees each sky patch, from nine falling directions per window weighted by
  the light they send through a vertical window; where a direction meets a wall first, the wall's
  brightness stands in; a lower roof counts as ground at its height. Street points' sky is kept per
  8 m cell, at the first real point found in it (4 m cells gave the same answers).
- **Neighbours' walls were one grey for every window** (reflectance x half the mean sky). Now a
  blocking wall is taken to face back at the window and is lit by the sky on that side, as open as
  the window's own view (an even street), plus the street's reflection. A north window looks at
  sunlit walls; a south window at walls in shade.
- **Result (E12, limit unchanged at 7):** worst lot 3.6 (was 6.7), 2.5 on average over 191 rooms
  (was 4.9), same 55% verdict for 93% of rooms (was 90%). Radiance at ordinary settings is 2.0 to
  2.5 from the strict run (2.3 on average), so the fast method is now about as close as
  Radiance's own everyday settings. The wall change alone gave 5.7 on the worst lot. The bench
  rooms are in New York streets; open sites are covered by tests (open ground gives back the table
  exactly), not by a Radiance comparison.
- **Cost:** the 800-room Ashford court takes 12.7 s instead of 11.1 s (daylight 0.7, performance
  0.8). E12b 1.8 against noise 1.7; E13 unchanged.
- **Foton** (GPU daylight, MIT) read the same day at the user's request and added to
  `SIMULATION_RESEARCH.md`: the best candidate for a "check precisely" run on Apple silicon or a
  ray-tracing GPU; on this Intel Mac it would run on the CPU only. Not installed: the install was
  not approved in the session.

**The four daylight gaps (8 Nov, the user: "do all those four, super quickly").**
- **Open sites and other windows (eval E12c, threshold set first: under 7 on every case).** Strict
  Radiance on the worst E12 lot with ribbon 60%, floor to ceiling 60% and paired 45%, and on two
  lots with every neighbour removed: 3.4, 3.3, 4.2, 3.4 and 1.8 points; the method still reads a
  little high (bias up to 4.0). The E12 rerun on the final code: worst 3.8, 2.6 on average
  (Radiance's run-to-run noise; it was 3.6 and 2.5 the run before).
- **Foton**, installed in a scratch environment outside the project (version 0.3.6): on this
  Intel Mac it runs on the CPU only. The worst lot's 2,400 points at `preview` quality: 353 s,
  3.5 points from strict Radiance. Strict Radiance takes 52 s and the quick method 0.6 s for
  about the same error, so it does not help on this machine. Worth trying again on Apple silicon.
- **EN 17037's other parts** (`en17037.py`), per room, shown under the European standard:
  view out (sight angle 14/28/54 degrees, distance 6/20/50 m, layers), from the middle of the room
  at seated eye height (declared position); sunlight on 21 March, 1.5/3/4 h, with the sun counted
  above 19 degrees, Madrid's value in the standard, since New York is not listed (declared); glare
  by the simplified daylight glare probability from the light at the eyes (Wienold 2009), limits
  0.45/0.40/0.35 for no more than 5% of 8:00 to 18:00, from new Radiance tables at the eye point
  (552 one-point runs over grey and black ground, 2.5 minutes, 0.65 MB), bare window, no blinds.
  Levels as reproduced in arXiv 2109.11037 and KIT 1000184216; the standard's own text was not
  read. On the 8-storey Ashford court: north windows 0.1 h of sun, south 5.1 h; glare on south
  and west only, because from the middle of the room the eyes see sky below about 22 degrees,
  and only the west gets low sun inside 8:00 to 18:00. Room study 14.1 s for 800 rooms (12.7).
- `windows.py`, `envelope.py`, `en17037.py` and `solar.py` now count in the room study's code
  key: changing them marks old results out of date, as it always should have.

