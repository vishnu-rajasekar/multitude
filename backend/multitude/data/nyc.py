"""NYC data adapter: fetch a bounded study area and convert it into the shared model.

Two steps, kept separate on purpose:
  fetch   -> downloads raw files once into data/sample/raw/ and writes a source record
             (URL, retrieval time, sha256). Raw files are never edited afterwards.
  process -> reads the raw files and writes data/sample/processed/study_area.json in
             metres (EPSG:32118, NAD83 / New York Long Island), with a local origin.

Run:  uv run python -m multitude.data.nyc fetch
      uv run python -m multitude.data.nyc process
"""

from __future__ import annotations

import hashlib
import json
import sys
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

import shapely
from pyproj import Transformer
from shapely.geometry import mapping, shape

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / "data" / "sample" / "raw"
PROCESSED = ROOT / "data" / "sample" / "processed"

ADAPTER_VERSION = "nyc-adapter/0.1.0"
METRIC_CRS = "EPSG:32118"  # NAD83 / New York Long Island, metres
FT = 0.3048  # international foot; NYC state plane uses US survey foot for coordinates,
# but attribute heights/areas are reported in feet and the difference (2 ppm) is negligible
# at this scale. Coordinates are transformed by pyproj, not by this factor.

# East New York, Brooklyn (Community District 305). Bounding box in WGS84.
STUDY_AREA = {
    "name": "East New York (Brooklyn CD 305), around Ashford / Elton / Egan Streets",
    "bbox_wgs84": {"west": -73.8800, "south": 40.6535, "east": -73.8650, "north": 40.6600},
}

# Three candidate lots chosen from PLUTO 26v2: vacant (LandUse 11), R6, city-owned (HPD),
# similar size but different shapes. See docs/DATA_REGISTER.md for the reasoning.
CANDIDATE_BBLS = ["3044460100", "3044480001", "3044520130"]

MAPPLUTO_URL = (
    "https://services5.arcgis.com/GfwWNkhOj9bNBqoJ/arcgis/rest/services/MAPPLUTO/FeatureServer/0/query"
)
FOOTPRINTS_URL = "https://data.cityofnewyork.us/resource/5zhs-2jue.geojson"
PLUTO_FIELDS = [
    "BBL", "Address", "LandUse", "BldgClass", "ZoneDist1", "ZoneDist2", "Overlay1", "SPDist1",
    "LotArea", "LotFront", "LotDepth", "ResidFAR", "CommFAR", "FacilFAR", "NumFloors",
    "OwnerName", "OwnerType", "YearBuilt", "BldgArea", "Version",
]


def _get(url: str, params: dict) -> bytes:
    full = url + "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(full, timeout=60) as r:
        return r.read()


def fetch() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    b = STUDY_AREA["bbox_wgs84"]
    requests = {
        "mappluto_lots.geojson": (MAPPLUTO_URL, {
            "where": "1=1",
            "geometry": f"{b['west']},{b['south']},{b['east']},{b['north']}",
            "geometryType": "esriGeometryEnvelope",
            "inSR": 4326, "outSR": 4326,
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": ",".join(PLUTO_FIELDS),
            "f": "geojson", "resultRecordCount": 4000,
        }),
        "building_footprints.geojson": (FOOTPRINTS_URL, {
            "$where": f"within_box(the_geom, {b['north']}, {b['west']}, {b['south']}, {b['east']})",
            "$limit": 20000,
        }),
    }
    sources = []
    for name, (url, params) in requests.items():
        body = _get(url, params)
        (RAW / name).write_bytes(body)
        n = len(json.loads(body).get("features", []))
        sources.append({
            "file": f"data/sample/raw/{name}",
            "url": url,
            "params": params,
            "retrieved_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            "sha256": hashlib.sha256(body).hexdigest(),
            "feature_count": n,
        })
        print(f"{name}: {n} features, {len(body)} bytes")
    (RAW / "sources.json").write_text(json.dumps(sources, indent=2))


def _num(v):
    """Return a float, or None when the source value is missing. Never invent zero."""
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def process() -> dict:
    to_m = Transformer.from_crs("EPSG:4326", METRIC_CRS, always_xy=True).transform
    lots_raw = json.loads((RAW / "mappluto_lots.geojson").read_text())
    bldg_raw = json.loads((RAW / "building_footprints.geojson").read_text())
    sources = json.loads((RAW / "sources.json").read_text())

    # Local origin: centroid of the three candidate lots, rounded to the metre.
    cand = [f for f in lots_raw["features"] if str(f["properties"]["BBL"]) in CANDIDATE_BBLS]
    if len(cand) != len(CANDIDATE_BBLS):
        raise SystemExit(f"expected {len(CANDIDATE_BBLS)} candidate lots, found {len(cand)}")
    def project(geom_wgs84):
        return shapely.transform(shape(geom_wgs84), lambda x, y: to_m(x, y), interleaved=False)

    cx = sum(project(f["geometry"]).centroid.x for f in cand) / len(cand)
    cy = sum(project(f["geometry"]).centroid.y for f in cand) / len(cand)
    ox, oy = round(cx), round(cy)

    def local(geom_wgs84):
        return shapely.transform(project(geom_wgs84), lambda xy: xy - (ox, oy))

    lots, notes = [], []
    for f in lots_raw["features"]:
        p = f["properties"]
        g = local(f["geometry"])
        if not g.is_valid:
            notes.append(f"lot {p['BBL']} geometry invalid in source; kept as-is, flagged")
        lots.append({
            "bbl": str(p["BBL"]),
            "address": p.get("Address"),
            "land_use": p.get("LandUse"),
            "zone_dist1": p.get("ZoneDist1"),
            "zone_dist2": p.get("ZoneDist2"),
            "overlay1": p.get("Overlay1"),
            "special_district": p.get("SPDist1"),
            "owner_name": p.get("OwnerName"),
            "owner_type": p.get("OwnerType"),
            "num_floors": _num(p.get("NumFloors")),
            "pluto_lot_area_m2": None if _num(p.get("LotArea")) is None
            else _num(p["LotArea"]) * FT * FT,
            "pluto_resid_far": _num(p.get("ResidFAR")),
            "pluto_version": p.get("Version"),
            "geometry_area_m2": g.area,
            "geometry_valid": g.is_valid,
            "is_candidate": str(p["BBL"]) in CANDIDATE_BBLS,
            "geometry": mapping(g),
        })

    buildings = []
    missing_h = 0
    for f in bldg_raw["features"]:
        p = f["properties"]
        if f.get("geometry") is None:
            continue
        g = local(f["geometry"])
        h_ft = _num(p.get("height_roof"))
        if h_ft is None or h_ft <= 0:
            missing_h += 1
        buildings.append({
            "bin": p.get("bin"),
            # height_roof: roof height above ground in feet (NYC footprint metadata).
            # Zero or missing is treated as unknown, not as a zero-height building.
            "height_m": None if (h_ft is None or h_ft <= 0) else h_ft * FT,
            "ground_elevation_m": None if _num(p.get("ground_elevation")) is None
            else _num(p.get("ground_elevation")) * FT,
            "construction_year": _num(p.get("construction_year")),
            "feature_code": p.get("feature_code"),
            "geometry": mapping(g),
        })
    notes.append(f"{missing_h} of {len(buildings)} footprints have no usable roof height (unknown)")

    out = {
        "schema": "multitude.study_area/0.1",
        "adapter_version": ADAPTER_VERSION,
        "study_area": STUDY_AREA,
        "crs": METRIC_CRS,
        "units": "metres",
        "local_origin": {"x": ox, "y": oy, "crs": METRIC_CRS,
                         "note": "local x,y = projected x,y minus origin"},
        "height_convention": "height_m = roof height above local ground; "
                             "ground_elevation_m = ground elevation (NAVD88) where given",
        "sources": sources,
        "notes": notes,
        "candidate_bbls": CANDIDATE_BBLS,
        "lots": lots,
        "buildings": buildings,
    }
    PROCESSED.mkdir(parents=True, exist_ok=True)
    (PROCESSED / "study_area.json").write_text(json.dumps(out, separators=(",", ":")))
    print(f"lots={len(lots)} buildings={len(buildings)} origin=({ox},{oy})")
    for n in notes:
        print("note:", n)
    return out


if __name__ == "__main__":
    {"fetch": fetch, "process": process}[sys.argv[1]]()
