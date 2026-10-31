# Data register

Every dataset Multitude uses, where it came from, its terms, what we checked and what we do not know.
Raw files live unchanged in `data/sample/raw/`. `data/sample/raw/sources.json` holds the exact request,
retrieval time and sha256 of each file. `data/sample/processed/study_area.json` is rebuilt from the raw
files by `uv run python -m multitude.data.nyc process`.

## Study area

East New York, Brooklyn (Community District 305), bounding box
west -73.8800, south 40.6535, east -73.8650, north 40.6600 (WGS84). About 1.27 km x 0.72 km.

## Sources

| ID | Dataset | Provider | Access | Version / date | Terms |
|---|---|---|---|---|---|
| S1 | MapPLUTO (tax lot polygons + PLUTO attributes) | NYC Department of City Planning | ArcGIS FeatureServer `services5.arcgis.com/GfwWNkhOj9bNBqoJ/.../MAPPLUTO/FeatureServer/0` | PLUTO 26v2 (field `Version`) | Free public NYC data, NYC Open Data / DCP terms of use. No cost. |
| S2 | Building footprints | NYC Office of Technology and Innovation | NYC Open Data Socrata `5zhs-2jue` | Retrieved 28 Oct 2026 (see sources.json) | NYC Open Data terms of use. Free. |
| S3 | PLUTO attribute table (used only to search for candidates) | NYC DCP | NYC Open Data `64uk-42ks` | 26v2 | NYC Open Data terms of use. Free. |

## Conversions

- Source geometry is requested in WGS84 (EPSG:4326) and transformed with pyproj into
  EPSG:32118 (NAD83 / New York Long Island, metres). All areas and distances are computed there.
- A local origin (310516, 54318) in EPSG:32118 is subtracted so coordinates are small numbers.
  It is the rounded mean centroid of the three candidate lots.
- PLUTO `LotArea` (square feet) and footprint `height_roof` / `ground_elevation` (feet) are
  multiplied by 0.3048.
- `height_roof` is roof height above ground, not above sea level (footprint metadata).
  A missing or zero value becomes `null` (unknown), never 0. In this sample all 741 footprints
  have a positive height.

## Candidate lots (PLUTO 26v2)

Chosen by query: LandUse 11 (vacant land), zoning starts R6/R7, no special district,
8,000 to 30,000 sq ft. Within that list these three are close together, city-owned (NYC HPD),
all R6, and similar in size but different in shape. That lets us test whether the same
design rules transfer between shapes.

| BBL | Address | Shape | Geometric area (m2) | PLUTO LotArea (m2) | Difference |
|---|---|---|---|---|---|
| 3044480001 | 1070 Elton Street | Deep rectangle, about 37 x 60 m | 2188.9 | 2212.8 | -1.1% |
| 3044520130 | 450 Egan Street | Wide, shallow rectangle, about 69 x 28 m | 1831.5 | 1939.8 | -5.6% |
| 3044460100 | 1090 Ashford Street | L-shape (fills 80% of its bounding rectangle) | 2757.0 | 2757.0 | 0.0% |

Egan and Ashford are about 20 m apart; Elton is about 99 m from both.

## Checks run

- Geometric area vs PLUTO LotArea for the three candidates (table above). PLUTO LotArea comes
  from Department of Finance records, not from the polygon, so a few percent difference is
  expected. **We use the polygon area** as the declared site area and show the PLUTO figure
  beside it.
- All candidate polygons are valid (shapely `is_valid`).
- Context heights: min 2.3 m, median 8.8 m, max 48.8 m. Low-rise housing with a few taller blocks.

## Known limits (do not hide these in the UI)

- "Vacant" in PLUTO is a land-use code. It does not mean the lot is available, unplanned or free
  of an existing HPD project. We have not checked HPD pipelines.
- `ResidFAR` 2.43 is the PLUTO field for R6. Since 28 Oct the app takes FAR from the Zoning
  Resolution text instead (2.20 for R6 on a narrow street, standard residences; 3.90 with
  qualifying affordable housing). PLUTO's 2.43 matches the old pre-2024 height factor maximum. Zoning rules changed with City of Yes for Housing
  Opportunity (adopted December 2024). We have **not** checked whether PLUTO 26v2 reflects all
  current R6 rules (for example bonuses, height limits, qualifying affordable housing). Multitude
  treats this number as a declared planning input, not a statutory calculation.
- Heights, setbacks, rear yards and lot coverage for R6 and R7 are now encoded from the Zoning
  Resolution (`backend/multitude/zoning.py`, sections listed there). Parking, street wall
  location, towers, overlays and special districts are not.
- Footprints may lag recent construction or demolition.
- No terrain, trees or utilities are included yet.


## Added 28 Oct 2026 (evening)

| Data | Source | Licence / status | Where | Record |
|---|---|---|---|---|
| Candidate lots citywide: vacant (LandUse 11), R6/R7 districts, 5,000 sq ft or more (585 lots) | NYC DCP MapPLUTO 26v2 feature service | NYC Open Data, free | `data/city/candidates.geojson` | `data/city/candidates.sources.json` (URL, query, time, sha256) |
| Site packs: lots within 150 m and buildings within 250 m of a picked lot | MapPLUTO; NYC building footprints (5zhs-2jue) | NYC Open Data, free | `data/city/sites/<bbl>/` (not committed; refetched on demand) | `pack.json` sources |
| Typical weather year for New York JFK | NREL TMY3 (1991-2005), U.S. DOE EnergyPlus weather library | U.S. government data | `data/climate/` | `data/climate/sources.json` |
| The year's sky, visible and solar | Made from that weather file with Radiance 6.0.2 `gendaymtx` (BSD-style licence) | Derived from U.S. government data | `data/climate/sky_*.npz` | `scripts/daylight_bench.py --tables` |
| Assumed room table, per facing | Made with Radiance 6.0.2 `rfluxmtx`, room as in `daylight.py` | Our own output | `data/climate/room_table_v1.npz` | `scripts/daylight_bench.py --tables` |
| Outdoor comfort by hour, indoor comfort zones | Made from that weather file with pythermalcomfort (MIT) | Derived from U.S. government data | `data/climate/comfort_jfk.json` | `scripts/build_comfort_data.py` |
| OpenFreeMap vector tiles (site map basemap) | openfreemap.org, OpenStreetMap data | free, no key; OSM data ODbL, attribution shown | loaded live in the browser | attribution on the map |
| Zoning Resolution text, sections 23-22, 23-322, 23-335, 23-342, 23-362, 23-432, 23-433 | zr.planning.nyc.gov (last amended 5 Dec 2024) | public law | encoded in `zoning.py` | section numbers on every limit |

Rejected: Climate.OneBuilding TMYx files. Newer data, but the site states "All Rights Reserved"
without a licence, so they do not meet the project's rule of legal, free and open data only.

Street widths are not in either dataset. They are measured as the distance from a street-facing
lot edge to the next lot across the street. Check them against the official City Map before
relying on wide-street limits.
