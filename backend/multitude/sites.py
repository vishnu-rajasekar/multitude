"""Load the processed study area and expose candidate sites and context."""

from __future__ import annotations

import json
from functools import lru_cache

import shapely
from pyproj import Transformer
from shapely.geometry import Polygon, mapping

from .contracts import SiteSummary
from .data.nyc import METRIC_CRS, PROCESSED
from .geometry import from_geojson, to_rings

SHAPE_NOTES = {
    "3044480001": "Deep rectangle, about 37 x 60 m",
    "3044520130": "Wide, shallow rectangle, about 69 x 28 m",
    "3044460100": "L-shape, fills 80% of its bounding rectangle",
}


@lru_cache(maxsize=1)
def study_area() -> dict:
    return json.loads((PROCESSED / "study_area.json").read_text())


def _source(bbl: str) -> dict:
    """The dataset a lot lives in: the original study area, or a fetched site pack."""
    if any(lot["bbl"] == bbl for lot in study_area()["lots"]):
        return study_area()
    from .data.city import load_pack

    pack = load_pack(bbl)
    if pack is None:
        raise KeyError(bbl)
    return pack


def lot_record(bbl: str) -> dict:
    for lot in _source(bbl)["lots"]:
        if lot["bbl"] == bbl:
            return lot
    raise KeyError(bbl)


class MultipartLot(ValueError):
    pass


def is_multipart(geom: dict) -> bool:
    """True when a lot is several separate pieces. Pieces under 0.1% of the lot are ignored as
    slivers; the test is relative so it works in degrees (city list) and metres (site packs)."""
    if geom.get("type") != "MultiPolygon":
        return False
    areas = [Polygon(p[0], p[1:]).area for p in geom["coordinates"]]
    return sum(1 for a in areas if a >= 0.001 * sum(areas)) > 1


def site_polygon(bbl: str) -> Polygon:
    g = lot_record(bbl)["geometry"]
    if is_multipart(g):
        # Refuse rather than silently study the largest piece and lose land (review round 4).
        raise MultipartLot(f"lot {bbl} is in several separate pieces; the pilot studies "
                           "single-piece lots only")
    return from_geojson(g)


def neighbour_lots(bbl: str) -> list[Polygon]:
    """Every other lot polygon around the site, used to find street frontages."""
    return [from_geojson(lot["geometry"]) for lot in _source(bbl)["lots"]
            if lot["bbl"] != bbl and lot["geometry"]]


def site_sources(bbl: str) -> list[dict]:
    return _source(bbl)["sources"]


def summary(bbl: str) -> SiteSummary:
    lot = lot_record(bbl)
    poly = from_geojson(lot["geometry"])
    return SiteSummary(
        bbl=lot["bbl"], address=lot["address"], zone_dist1=lot["zone_dist1"],
        owner_name=lot["owner_name"], land_use=lot["land_use"], site_area_m2=poly.area,
        pluto_lot_area_m2=lot["pluto_lot_area_m2"], pluto_resid_far=lot["pluto_resid_far"],
        pluto_version=lot["pluto_version"], footprint=to_rings(poly),
        shape_note=SHAPE_NOTES.get(lot["bbl"], ""),
    )


def candidates() -> list[SiteSummary]:
    """The three lots of the original study area."""
    out = [summary(lot["bbl"]) for lot in study_area()["lots"] if lot["is_candidate"]]
    order = {b: i for i, b in enumerate(study_area()["candidate_bbls"])}
    return sorted(out, key=lambda s: order[s.bbl])


def context_buildings(exclude_site: str | None = None) -> list[tuple[Polygon, float | None]]:
    """Existing buildings around a site as (footprint, height_m). Height None means unknown."""
    src = _source(exclude_site) if exclude_site else study_area()
    site = site_polygon(exclude_site) if exclude_site else None
    out = []
    for b in src["buildings"]:
        poly = from_geojson(b["geometry"])
        if site is not None and poly.representative_point().within(site):
            continue  # would be demolished / replaced; none expected on vacant lots
        out.append((poly, b["height_m"]))
    return out


@lru_cache(maxsize=1)
def _to_wgs84():
    return Transformer.from_crs(METRIC_CRS, "EPSG:4326", always_xy=True).transform


def local_to_wgs84(geom) -> dict:
    """Local metres -> GeoJSON geometry in WGS84, for display only."""
    o = study_area()["local_origin"]
    f = _to_wgs84()
    g = shapely.transform(geom, lambda xy: xy + (o["x"], o["y"]))
    g = shapely.transform(g, lambda x, y: f(x, y), interleaved=False)
    return mapping(g)
