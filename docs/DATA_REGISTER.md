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
- `ResidFAR` 2.43 is the PLUTO field for R6. Zoning rules changed with City of Yes for Housing
  Opportunity (adopted December 2024). We have **not** checked whether PLUTO 26v2 reflects all
  current R6 rules (for example bonuses, height limits, qualifying affordable housing). Multitude
  treats this number as a declared planning input, not a statutory calculation.
- Height limits, setbacks, yards and parking rules for R6 are **not** encoded from the Zoning
  Resolution. The pilot uses declared assumptions and labels them as such.
- Footprints may lag recent construction or demolition.
- No weather file, terrain, trees or utilities are included yet.
