"""Control cases with answers worked out by hand."""

import json

import pytest
import shapely
from pyproj import Transformer
from shapely.geometry import box, shape

from multitude.contracts import Brief, Declared, DesignOption, DesignParams, Mass
from multitude.data.nyc import RAW
from multitude.geometry import to_rings
from multitude.metrics import run_metrics
from multitude.sites import site_polygon


def option(masses, family="court", generated=True):
    return DesignOption(id="t", site_bbl="t", family=family, params=DesignParams(family=family),
                        method_version="test", masses=masses, trace=[], geometry_hash="x",
                        generated=generated)


def mass(mid, poly, floors):
    return Mass(id=mid, role="wing", footprint=to_rings(poly), floors=floors,
                height_m=floors * 3.0, created_by="test")


def by_key(run):
    return {m.key: m.value for m in run.metrics}, {c.key: c for c in run.checks}


SITE = box(0, 0, 20, 10)  # 200 m2


def test_single_box_known_values():
    run = run_metrics(option([mass("a", box(0, 0, 10, 10), 3)]), SITE, Brief(), "h")
    m, c = by_key(run)
    assert m["site_area"] == pytest.approx(200)
    assert m["gfa"] == pytest.approx(300)
    assert m["far"] == pytest.approx(1.5)
    assert m["coverage"] == pytest.approx(0.5)
    assert m["open_ground"] == pytest.approx(100)
    for f in "NESW":  # each side 10 m long, 3 storeys of 3 m
        assert m[f"facade_{f}"] == pytest.approx(90)
    # W, N and S walls lie on the lot line (x=0, y=0, y=10); E wall (x=10) does not.
    assert m["facade_lot_line"] == pytest.approx(270)
    assert c["far_cap"].assessment == "pass"


def test_overlapping_masses_are_not_double_counted():
    a = mass("a", box(0, 0, 10, 10), 2)
    b = mass("b", box(5, 0, 15, 10), 4)
    m, c = by_key(run_metrics(option([a, b]), SITE, Brief(), "h"))
    # Levels 0-1: union 15x10 = 150; levels 2-3: only b = 100. Naive sum would be 600.
    assert m["gfa"] == pytest.approx(500)
    assert m["coverage"] == pytest.approx(0.75)
    assert c["no_overlap"].assessment == "fail"


def test_far_cap_fail_and_unknowns_stay_unknown():
    brief = Brief(
        planning_far_cap=Declared(value=1.0, unit="ratio", source="test"),
        avg_unit_gia_m2=Declared(value=None, unit="m2", source="not given"),
    )
    m, c = by_key(run_metrics(option([mass("a", box(0, 0, 10, 10), 3)]), SITE, brief, "h"))
    assert c["far_cap"].assessment == "fail"
    assert m["units_est"] is None  # unknown, not zero
    assert c["height_cap"].assessment == "unassessed"  # no limit declared, not a pass

    no_cap = Brief(planning_far_cap=Declared(value=None, unit="ratio", source="none"))
    _, c2 = by_key(run_metrics(option([mass("a", box(0, 0, 10, 10), 3)]), SITE, no_cap, "h"))
    assert c2["far_cap"].assessment == "unassessed"


def test_failed_generation_reports_failure_not_zero():
    run = run_metrics(option([], generated=False), SITE, Brief(), "h")
    m, c = by_key(run)
    assert c["generated"].assessment == "fail"
    assert "far" not in m and "gfa" not in m  # no fake 0 FAR


def test_geometry_outside_lot_fails():
    _, c = by_key(run_metrics(option([mass("a", box(15, 0, 25, 10), 2)]), SITE, Brief(), "h"))
    assert c["inside_lot"].assessment == "fail"


def test_crs_area_matches_state_plane_feet():
    """Independent route: compute the lot area in EPSG:2263 (US survey feet) and convert."""
    raw = json.loads((RAW / "mappluto_lots.geojson").read_text())
    f = next(f for f in raw["features"] if str(f["properties"]["BBL"]) == "3044460100")
    to_ft = Transformer.from_crs("EPSG:4326", "EPSG:2263", always_xy=True).transform
    area_ft2 = shapely.transform(shape(f["geometry"]), lambda x, y: to_ft(x, y),
                               interleaved=False).area
    us_ft = 1200 / 3937
    assert site_polygon("3044460100").area == pytest.approx(area_ft2 * us_ft**2, rel=1e-4)
