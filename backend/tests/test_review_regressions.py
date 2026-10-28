"""Regression tests for the Codex review of 28 Oct 2026 (docs/reviews/2026-10-28-codex-review.md).

Each test reproduces a confirmed finding and fails on the old code.
"""

import pytest
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from multitude import service
from multitude.contracts import Brief, Declared, DesignOption, DesignParams, Mass
from multitude.geometry import polygons, to_polygon, to_rings
from multitude.grammar import generate
from multitude.metrics import run_metrics
from multitude.solar import run_solar

SQUARE = box(0, 0, 60, 60)
ELTON = "3044480001"


def checks(run):
    return {c.key: c for c in run.checks}


def metrics(run):
    return {m.key: m.value for m in run.metrics}


def test_passage_opens_the_court_to_the_outside():
    for side in "NESW":
        o = generate("t", SQUARE, Brief(), DesignParams(family="court", depth_m=10,
                                                         passage_side=side))
        u = unary_union([to_polygon(m.footprint) for m in o.masses])
        assert sum(len(p.interiors) for p in polygons(u)) == 0, side  # court no longer enclosed
        cut = [m for m in o.masses if m.id.startswith(f"court.wing.{side}1.")]
        assert len(cut) == 2 and all(to_polygon(m.footprint).area > 150 for m in cut)
        # The court is still measured, with the passage closed for measurement.
        assert metrics(run_metrics(o, SQUARE, Brief(), "h"))["court_width"] == pytest.approx(
            40, abs=0.2)


def test_locked_mass_keeps_its_height_when_floor_height_changes():
    parent = generate("t", SQUARE, Brief(), DesignParams(family="court", floors=4))
    child = generate("t", SQUARE, Brief(floor_to_floor_m=4.0),
                     DesignParams(family="court", floors=4), ["court.wing.N1"], parent)
    m = next(x for x in child.masses if x.id == "court.wing.N1")
    assert m.height_m == 12.0
    assert any("Conflict" in t.reason for t in child.trace)
    assert checks(run_metrics(child, SQUARE, Brief(floor_to_floor_m=4.0), "h",
                              parent))["locks"].assessment == "pass"


def test_floor_height_change_reruns_studies_instead_of_reusing(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "PROJECTS_DIR", tmp_path)
    p = service.create_project("t", ELTON)
    a, _ = service.generate_option(p.id, DesignParams(family="court", floors=4, depth_m=10))
    service.update_brief(p.id, Brief(floor_to_floor_m=6.0))
    b, info = service.generate_option(p.id, DesignParams(family="court", floors=4, depth_m=10),
                                      None, a.id)
    assert a.geometry_hash != b.geometry_hash
    assert "geometry" in info.rerun["solar"] and "geometry" in info.rerun["metrics"]


def test_metrics_not_reused_across_different_lock_requirements(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "PROJECTS_DIR", tmp_path)
    p = service.create_project("t", ELTON)
    a, _ = service.generate_option(p.id, DesignParams(family="court", floors=4, depth_m=10))
    b, info = service.generate_option(p.id, DesignParams(family="court", floors=4, depth_m=10),
                                      ["missing.mass"], a.id)
    assert "metrics" in info.rerun
    run = service.get(p.id).runs[b.id]["metrics"]
    assert checks(run)["locks"].assessment == "fail"


def test_court_width_checked_on_final_geometry():
    o = generate("t", SQUARE, Brief(), DesignParams(family="court", depth_m=10))
    wide = Brief(min_court_width_m=Declared(value=45.0, unit="m", source="test"))
    assert checks(run_metrics(o, SQUARE, wide, "h"))["court_width"].assessment == "fail"
    assert checks(run_metrics(o, SQUARE, Brief(), "h"))["court_width"].assessment == "pass"


def test_missing_depth_limit_is_unassessed_not_a_crash():
    o = generate("t", SQUARE, Brief(), DesignParams(family="court"))
    b = Brief(max_floorplate_depth_m=Declared(value=None, unit="m", source="cleared"))
    assert checks(run_metrics(o, SQUARE, b, "h"))["depth"].assessment == "unassessed"


def test_brief_rejects_impossible_values():
    with pytest.raises(ValueError):
        Brief(floor_to_floor_m=0)
    with pytest.raises(ValueError):
        Brief(avg_unit_gia_m2=Declared(value=0, unit="m2", source="x"))


def test_lot_line_wall_counts_only_the_length_on_the_boundary():
    site = Polygon([(0, 0), (20, 0), (20, 10), (40, 10), (40, 40), (0, 40)])
    mass = Mass(id="m", role="bar", footprint=to_rings(box(0, 10, 40, 20)), floors=1,
                height_m=3.0, created_by="t")
    opt = DesignOption(id="t", site_bbl="t", family="bars", params=DesignParams(family="bars"),
                       method_version="t", masses=[mass], trace=[], geometry_hash="t",
                       generated=True)
    # On the boundary: 20 m of the south wall (x 20..40), the 10 m west wall, the 10 m east wall.
    # The 5 cm boundary tolerance can add a few centimetres where a wall leaves the lot line.
    # The old midpoint rule gave 150 (the whole 40 m south wall).
    assert metrics(run_metrics(opt, site, Brief(), "h"))["facade_lot_line"] == pytest.approx(
        120, abs=0.5)


def _empty_option():
    return DesignOption(id="t", site_bbl="t", family="bars", params=DesignParams(family="bars"),
                        method_version="t", masses=[], trace=[], geometry_hash="t",
                        generated=True)


def test_distant_tall_building_still_shades_the_site():
    site = box(0, 0, 20, 20)
    wall = box(-300, -260, 300, -250)  # 250 m south, beyond the old 150 m cutoff
    open_ = run_solar(_empty_option(), site, [], 40.66, -73.88, "a", ("dec21",))
    shaded = run_solar(_empty_option(), site, [(wall, 200.0)], 40.66, -73.88, "b", ("dec21",))
    assert metrics(shaded)["sun_mean_dec21"] < metrics(open_)["sun_mean_dec21"] - 1


def test_empty_site_reference_not_reused_when_context_changes():
    site = box(0, 0, 20, 20)
    cache: dict = {}
    wall = box(-50, -12, 70, -2)
    a = run_solar(_empty_option(), site, [], 40.66, -73.88, "a", ("dec21",), cache)
    b = run_solar(_empty_option(), site, [(wall, 60.0)], 40.66, -73.88, "b", ("dec21",), cache)
    assert metrics(a)["sun2h_empty_dec21"] == 1.0
    assert metrics(b)["sun2h_empty_dec21"] < 0.5
