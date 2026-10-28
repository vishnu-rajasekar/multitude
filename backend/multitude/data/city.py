"""Citywide site search and per-site data packs.

Two kinds of download, both from free NYC open data, both recorded with URL, time and sha256:

  candidates  Vacant lots (PLUTO land use 11) in the R6 and R7 districts the zoning module covers,
              at least 5,000 sq ft, across the five boroughs. One file, for the site map.
  site pack   For one picked lot: every lot within about 150 m (to find street frontages and
              street widths) and every building footprint within about 250 m (shade and context).
              Fetched on demand the first time a lot is picked, then read from disk.

Everything is converted into the same local metre frame as the original study area
(EPSG:32118 minus its origin), so all sites share one coordinate system.

Run:  uv run python -m multitude.data.city candidates
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import UTC, datetime
from functools import lru_cache

import shapely
from pyproj import Transformer
from shapely.geometry import mapping, shape

from ..zoning import FIXED, SPLIT_BY_STREET
from .nyc import FOOTPRINTS_URL, FT, MAPPLUTO_URL, METRIC_CRS, PLUTO_FIELDS, ROOT, _get, _num

CITY = ROOT / "data" / "city"
CANDIDATES = CITY / "candidates.geojson"
PACKS = CITY / "sites"
ADAPTER_VERSION = "city-adapter/0.1.0"
MIN_LOT_SQFT = 5000
LOTS_RADIUS_M = 150.0
BUILDINGS_RADIUS_M = 250.0
DISTRICTS = sorted(set(SPLIT_BY_STREET) | set(FIXED))
CANDIDATE_FIELDS = ["BBL", "Address", "Borough", "ZoneDist1", "Overlay1", "SPDist1", "LotArea",
                    "LotFront", "LotDepth", "LotType", "ResidFAR", "OwnerType", "OwnerName",
                    "Version"]


def _record(name: str, url: str, params: dict, body: bytes, n: int) -> dict:
    return {"file": name, "url": url, "params": params,
            "retrieved_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            "sha256": hashlib.sha256(body).hexdigest(), "feature_count": n}


def fetch_candidates() -> dict:
    """Download every candidate lot citywide (paged), simplified for display."""
    CITY.mkdir(parents=True, exist_ok=True)
    zones = ",".join(f"'{d}'" for d in DISTRICTS)
    where = f"LandUse='11' AND ZoneDist1 IN ({zones}) AND LotArea>={MIN_LOT_SQFT}"
    feats, offset, bodies = [], 0, []
    while True:
        params = {"where": where, "outFields": ",".join(CANDIDATE_FIELDS), "outSR": 4326,
                  "f": "geojson", "resultOffset": offset, "resultRecordCount": 1000,
                  "orderByFields": "BBL", "geometryPrecision": 6}
        body = _get(MAPPLUTO_URL, params)
        bodies.append(body)
        page = json.loads(body).get("features", [])
        feats += page
        if len(page) < 1000:
            break
        offset += 1000
    fc = {"type": "FeatureCollection", "features": feats}
    raw = json.dumps(fc, separators=(",", ":")).encode()
    CANDIDATES.write_bytes(raw)
    src = _record("data/city/candidates.geojson", MAPPLUTO_URL, {"where": where}, raw, len(feats))
    (CITY / "candidates.sources.json").write_text(json.dumps(src, indent=2))
    print(f"candidates: {len(feats)} lots, {len(raw)} bytes")
    return src


@lru_cache(maxsize=1)
def candidates() -> dict:
    if not CANDIDATES.exists():
        return {"type": "FeatureCollection", "features": []}
    return json.loads(CANDIDATES.read_text())


def candidate(bbl: str) -> dict | None:
    for f in candidates()["features"]:
        if str(f["properties"]["BBL"]) == bbl:
            return f
    return None


def _to_local():
    from ..sites import study_area  # the shared origin

    o = study_area()["local_origin"]
    to_m = Transformer.from_crs("EPSG:4326", METRIC_CRS, always_xy=True).transform

    def local(geom_wgs84):
        g = shapely.transform(shape(geom_wgs84), lambda x, y: to_m(x, y), interleaved=False)
        return shapely.transform(g, lambda xy: xy - (o["x"], o["y"]))

    return local


def fetch_pack(bbl: str) -> dict:
    """Download lots and buildings around one candidate lot and store them in local metres."""
    f = candidate(bbl)
    if f is None:
        raise KeyError(bbl)
    c = shape(f["geometry"]).centroid
    lon, lat = c.x, c.y
    out_dir = PACKS / bbl
    out_dir.mkdir(parents=True, exist_ok=True)
    lots_params = {"where": "1=1", "geometry": f"{lon},{lat}",
                   "geometryType": "esriGeometryPoint", "inSR": 4326, "outSR": 4326,
                   "distance": LOTS_RADIUS_M, "units": "esriSRUnit_Meter",
                   "spatialRel": "esriSpatialRelIntersects", "outFields": ",".join(PLUTO_FIELDS),
                   "f": "geojson", "resultRecordCount": 2000}
    lots_body = _get(MAPPLUTO_URL, lots_params)
    b_params = {"$where": f"within_circle(the_geom, {lat}, {lon}, {BUILDINGS_RADIUS_M})",
                "$limit": 20000}
    b_body = _get(FOOTPRINTS_URL, b_params)
    (out_dir / "lots.geojson").write_bytes(lots_body)
    (out_dir / "buildings.geojson").write_bytes(b_body)
    lots_raw, b_raw = json.loads(lots_body), json.loads(b_body)
    sources = [
        _record(f"data/city/sites/{bbl}/lots.geojson", MAPPLUTO_URL, lots_params, lots_body,
                len(lots_raw.get("features", []))),
        _record(f"data/city/sites/{bbl}/buildings.geojson", FOOTPRINTS_URL, b_params, b_body,
                len(b_raw.get("features", []))),
    ]
    local = _to_local()
    lots = []
    for lf in lots_raw.get("features", []):
        p = lf["properties"]
        if lf.get("geometry") is None:
            continue
        g = local(lf["geometry"])
        area = _num(p.get("LotArea"))
        lots.append({
            "bbl": str(p["BBL"]), "address": p.get("Address"), "land_use": p.get("LandUse"),
            "zone_dist1": p.get("ZoneDist1"), "overlay1": p.get("Overlay1"),
            "special_district": p.get("SPDist1"), "owner_name": p.get("OwnerName"),
            "owner_type": p.get("OwnerType"),
            "pluto_lot_area_m2": None if area is None else area * FT * FT,
            "pluto_resid_far": _num(p.get("ResidFAR")), "pluto_version": p.get("Version"),
            "geometry_area_m2": g.area, "geometry_valid": g.is_valid,
            "is_candidate": str(p["BBL"]) == bbl, "geometry": mapping(g),
        })
    if not any(lot["bbl"] == bbl for lot in lots):
        raise KeyError(f"{bbl} not returned by the lot query")
    buildings = []
    for bf in b_raw.get("features", []):
        if bf.get("geometry") is None:
            continue
        p = bf["properties"]
        h_ft = _num(p.get("height_roof"))
        buildings.append({
            "bin": p.get("bin"), "height_m": None if (h_ft is None or h_ft <= 0) else h_ft * FT,
            "geometry": mapping(local(bf["geometry"])),
        })
    pack = {"schema": "multitude.site_pack/0.1", "adapter_version": ADAPTER_VERSION, "bbl": bbl,
            "crs": METRIC_CRS, "sources": sources, "lots": lots, "buildings": buildings,
            "notes": [f"Lots within {LOTS_RADIUS_M:.0f} m and buildings within "
                      f"{BUILDINGS_RADIUS_M:.0f} m of the lot centre. Shade from anything further "
                      "away is not included."]}
    (out_dir / "pack.json").write_text(json.dumps(pack, separators=(",", ":")))
    load_pack.cache_clear()
    return pack


@lru_cache(maxsize=16)
def load_pack(bbl: str) -> dict | None:
    p = PACKS / bbl / "pack.json"
    return json.loads(p.read_text()) if p.exists() else None


if __name__ == "__main__":
    {"candidates": fetch_candidates}[sys.argv[1]]()
