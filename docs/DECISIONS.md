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

## D11. Proposed, not agreed: pages, zoning envelope, spatial verbs, browser viewport (28 Oct 2026)
After the user's review: the app becomes a sequence of pages (Site, Rules, Brief, Massing, Studies,
Compare, Object), drawn in `/workflow.html`. The site page uses a dark city map after Senseable City
Lab. Zoning limits come from the Zoning Resolution text, each tagged with its section. Massing moves
from two fixed families to named spatial verbs from Operative Design (Di Mari and Yoo, 2012).
A real Rhino viewport cannot run in a browser (Rhino Compute is headless, Windows only and needs a
licence), so the browser gets a three.js viewport and the Rhino panel stays for work inside Rhino.
Waiting for the user to confirm the order before building.
