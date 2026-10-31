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
        o = generate(
            "t", SQUARE, Brief(), DesignParams(family="court", depth_m=10, passage_side=side)
        )
        u = unary_union([to_polygon(m.footprint) for m in o.masses])
        assert sum(len(p.interiors) for p in polygons(u)) == 0, side  # court no longer enclosed
        cut = [m for m in o.masses if m.id.startswith(f"court.wing.{side}1.")]
        assert len(cut) == 2 and all(to_polygon(m.footprint).area > 150 for m in cut)
        # The court is still measured, with the passage closed for measurement.
        assert metrics(run_metrics(o, SQUARE, Brief(), "h"))["court_width"] == pytest.approx(
            40, abs=0.2
        )


def test_locked_mass_keeps_its_height_when_floor_height_changes():
    parent = generate("t", SQUARE, Brief(), DesignParams(family="court", floors=4))
    child = generate(
        "t",
        SQUARE,
        Brief(floor_to_floor_m=4.0),
        DesignParams(family="court", floors=4),
        ["court.wing.N1"],
        parent,
    )
    m = next(x for x in child.masses if x.id == "court.wing.N1")
    assert m.height_m == 12.0
    assert any("Conflict" in t.reason for t in child.trace)
    assert (
        checks(run_metrics(child, SQUARE, Brief(floor_to_floor_m=4.0), "h", parent))[
            "locks"
        ].assessment
        == "pass"
    )


def test_floor_height_change_reruns_studies_instead_of_reusing(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "PROJECTS_DIR", tmp_path)
    p = service.create_project("t", ELTON)
    a, _ = service.generate_option(p.id, DesignParams(family="court", floors=4, depth_m=10))
    service.update_brief(p.id, Brief(floor_to_floor_m=6.0))
    b, info = service.generate_option(
        p.id, DesignParams(family="court", floors=4, depth_m=10), None, a.id
    )
    assert a.geometry_hash != b.geometry_hash
    assert "geometry" in info.rerun["solar"] and "geometry" in info.rerun["metrics"]


def test_metrics_not_reused_across_different_lock_requirements(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "PROJECTS_DIR", tmp_path)
    p = service.create_project("t", ELTON)
    a, _ = service.generate_option(p.id, DesignParams(family="court", floors=4, depth_m=10))
    b, info = service.generate_option(
        p.id, DesignParams(family="court", floors=4, depth_m=10), ["missing.mass"], a.id
    )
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
    mass = Mass(
        id="m",
        role="bar",
        footprint=to_rings(box(0, 10, 40, 20)),
        floors=1,
        height_m=3.0,
        created_by="t",
    )
    opt = DesignOption(
        id="t",
        site_bbl="t",
        family="bars",
        params=DesignParams(family="bars"),
        method_version="t",
        masses=[mass],
        trace=[],
        geometry_hash="t",
        generated=True,
    )
    # On the boundary: 20 m of the south wall (x 20..40), the 10 m west wall, the 10 m east wall.
    # The 5 cm boundary tolerance can add a few centimetres where a wall leaves the lot line.
    # The old midpoint rule gave 150 (the whole 40 m south wall).
    assert metrics(run_metrics(opt, site, Brief(), "h"))["facade_lot_line"] == pytest.approx(
        120, abs=0.5
    )


def _empty_option():
    return DesignOption(
        id="t",
        site_bbl="t",
        family="bars",
        params=DesignParams(family="bars"),
        method_version="t",
        masses=[],
        trace=[],
        geometry_hash="t",
        generated=True,
    )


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


# ---------------------------------------------------------------- round 2 (codex-review-2.md)


def test_narrow_court_is_measured_not_erased():
    small = box(0, 0, 32, 32)  # 10 m wings leave a 12 x 12 m court, exactly the default minimum
    for prm in (
        DesignParams(family="court", depth_m=10),
        DesignParams(family="court", depth_m=10, passage_side="S", passage_width_m=4),
    ):
        o = generate("t", small, Brief(), prm)
        assert o.generated
        m = metrics(run_metrics(o, small, Brief(), "h"))
        assert m["court_width"] == pytest.approx(12, abs=0.2), prm.passage_sides
        assert checks(run_metrics(o, small, Brief(), "h"))["court_width"].assessment == "pass"
    wider = box(0, 0, 34, 34)
    o = generate("t", wider, Brief(), DesignParams(family="court", depth_m=10))
    assert metrics(run_metrics(o, wider, Brief(), "h"))["court_width"] == pytest.approx(14, abs=0.2)


def test_courtyard_walls_shade_their_own_court_in_the_fast_path():
    import numpy as np
    from shapely.geometry import Point

    from multitude.solar import TZ, shadow, sun_hours

    holed = Polygon(box(0, 0, 20, 20).exterior.coords, [box(5, 5, 15, 15).exterior.coords])
    pts = np.array([[x + 0.5, y + 0.5] for x in range(5, 15) for y in range(5, 15)])
    from datetime import datetime

    for az, alt in ((270.0, 45.0), (180.0, 30.0), (135.0, 20.0), (90.0, 60.0)):
        step = [(datetime(2026, 3, 21, 12, tzinfo=TZ), az, alt)]
        fast = sun_hours(pts, [(holed, 3.0)], step)
        exact = shadow(holed, 3.0, az, alt)
        slow = np.array(
            [0.0 if exact.contains(Point(p)) or exact.touches(Point(p)) else 0.25 for p in pts]
        )
        assert np.array_equal(fast, slow), (az, alt)


def test_facade_area_uses_physical_height_of_locked_masses():
    parent = generate("t", SQUARE, Brief(), DesignParams(family="court", floors=4))
    ids = [m.id for m in parent.masses]
    child = generate(
        "t",
        SQUARE,
        Brief(floor_to_floor_m=4.0),
        DesignParams(family="court", floors=4),
        ids,
        parent,
    )

    def total(o, b):
        m = metrics(run_metrics(o, SQUARE, b, "h", parent))
        return sum(m[f"facade_{f}"] for f in "NESW")

    assert total(child, Brief(floor_to_floor_m=4.0)) == pytest.approx(total(parent, Brief()))


def test_repair_counts_height_changes_as_disruption(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "PROJECTS_DIR", tmp_path)
    tight = Brief(planning_far_cap=Declared(value=1.5, unit="ratio", source="test"))
    p = service.create_project("t", ELTON, tight)
    a, _ = service.generate_option(p.id, DesignParams(family="court", floors=4, depth_m=10))
    service.update_brief(p.id, tight.model_copy(update={"floor_to_floor_m": 4.0}))
    r = service.repair(p.id, a.id)
    same_params = [x for x in r["results"] if not x["changes"]]
    assert all(x["disruption"] > 0.2 for x in same_params)  # 12 m -> 16 m is not "no change"


def test_sheet_reports_study_errors_separately(tmp_path, monkeypatch):
    from multitude.sheet import sheet_payload

    monkeypatch.setattr(service, "PROJECTS_DIR", tmp_path)
    p = service.create_project("t", ELTON)
    a, _ = service.generate_option(p.id, DesignParams(family="court", floors=4, depth_m=10))
    run = service.get(p.id).runs[a.id]["metrics"]
    service.get(p.id).runs[a.id]["metrics"] = run.model_copy(
        update={"exec_state": "error", "error": "boom", "checks": [], "metrics": []}
    )
    s = sheet_payload(p.id, a.id)
    assert s["exec_state"]["metrics"] == {"state": "error", "error": "boom"}
    assert "metrics error" in s["alternatives"][-1]["problems"]


def test_selected_option_is_saved(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "PROJECTS_DIR", tmp_path)
    p = service.create_project("t", ELTON)
    a, _ = service.generate_option(p.id, DesignParams(family="court", floors=4, depth_m=10))
    b, _ = service.generate_option(p.id, DesignParams(family="bars", floors=4))
    service.select(p.id, a.id)
    service._PROJECTS.clear()
    assert service.get(p.id).selected == a.id


# ---------------------------------------------------------------- round 3 (codex-review-3.md)


def test_wide_passage_does_not_erase_the_court():
    small = box(0, 0, 32, 32)  # 12 x 12 m court
    refused = []
    for w in (4.0, 10.0, 11.5, 12.0, 14.0):
        o = generate("t", small, Brief(), DesignParams(family="court", depth_m=10,
                                                        passage_side="S", passage_width_m=w))
        if not any(t.op == "open_passage" and t.applied for t in o.trace):
            refused.append(w)  # wider than the court wall allows: refused, with a reason
            continue
        m = metrics(run_metrics(o, small, Brief(), "h"))
        assert m["court_area"] == pytest.approx(144, abs=1), w
    assert refused == [11.5, 12.0, 14.0]  # court side is 12 m, so at most 10 m
