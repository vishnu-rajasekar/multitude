"""Fill the envelope to a target: legal by construction, at or under the target."""

import math

import pytest
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box

from multitude import service, zoning
from multitude.contracts import Brief, Declared, DesignOption
from multitude.fill import _part, fill
from multitude.geometry import trim_corners
from multitude.metrics import envelope_check, gfa

FT = 0.3048


def opt(masses):
    return DesignOption(id="o", site_bbl="x", family="manual", params={"family": "manual"},
                        masses=masses, trace=[], generated=True, geometry_hash="h",
                        method_version="t")


def interior_lot():
    lot = box(0, 0, 40, 50)
    nbrs = [box(-30, 0, 0, 50), box(40, 0, 70, 50), box(0, 50, 40, 80),
            box(-30, -48, 70, -18)]
    return zoning.analyse("x", "R6", lot, nbrs)


def test_fill_without_target_fits_the_envelope_and_the_depth():
    za = interior_lot()
    masses, trace = fill(za, Brief())
    # No target: filled up to the zoning maximum floor area, never over it.
    assert gfa(opt(masses)) <= za.max_floor_area_m2 + 1e-6
    assert masses and envelope_check(opt(masses), za)[0]
    assert {t.op for t in trace} >= {"fill:plan", "fill:depth", "fill:stack"}


def test_fill_trims_to_the_target():
    za = interior_lot()
    full = gfa(opt(fill(za, Brief())[0]))
    target = full * 0.6  # not a whole number of storeys
    b = Brief(target_floor_area_m2=Declared(value=target, unit="m2", source="test"))
    masses, trace = fill(za, b)
    got = gfa(opt(masses))
    assert target * 0.97 < got <= target + 1e-6
    assert trace[-1].op == "fill:result" and trace[-1].applied


def test_fill_option_runs_every_study(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "PROJECTS_DIR", tmp_path)
    p = service.create_project("f", "3044460100")
    o, _ = service.fill_option(p.id)
    runs = service.get(p.id).runs[o.id]
    checks = {c.key: c.assessment for c in runs["metrics"].checks}
    assert checks["envelope"] != "fail" and checks["far_cap"] == "pass"
    assert checks["lot_coverage"] == "pass"
    assert o.family == "fill" and o.trace[-1].op == "fill:result" and o.trace[-1].applied



# ---- review round 5 counterexamples: the recipe meets its limits or says it did not ----------


def _lot(w, d, street=18.0):
    lot = box(0, 0, w, d)
    nbrs = [box(-30, 0, 0, d), box(w, 0, w + 30, d), box(0, d, w, d + 30),
            box(-30, -street - 30, w + 30, -street)]
    return zoning.analyse("x", "R6", lot, nbrs)


def _honest(za, brief):
    """Either every limit is met (and the result says so), or the result names what is not."""
    masses, trace = fill(za, brief)
    res = trace[-1]
    assert res.op == "fill:result"
    ok = envelope_check(opt(masses), za)[0] if masses else False
    if res.applied:
        assert ok
    else:
        assert "Not met" in res.reason
    return masses, res


def test_no_top_up_above_the_maximum_height():
    za = _lot(8, 20)
    masses, res = _honest(za, Brief(floor_to_floor_m=4.0))
    top = max(m.base_m + m.height_m for m in masses)
    assert top <= max(t.top_m for t in za.envelope) + 1e-6


def test_small_lot_coverage_tiny_target_and_thin_depth_are_met_or_reported():
    _, r1 = _honest(_lot(8, 50), Brief())
    assert r1.params["coverage"] <= 0.8 + 1e-6 or "coverage" in r1.reason
    za = interior_lot()
    _, r2 = _honest(za, Brief(target_floor_area_m2=Declared(value=100.0, unit="m2", source="t")))
    assert r2.params["floor_area_m2"] <= 100.0 or "over the target" in r2.reason
    _, r3 = _honest(za, Brief(max_floorplate_depth_m=Declared(value=4.0, unit="m", source="t")))
    assert r3.applied or "deepest plan" in r3.reason


def test_fill_on_a_corner_lot_respects_coverage_portion_by_portion():
    """Regression (review round 6): the fill used the lot-wide averaged coverage limit, so it
    said all limits were met while the non-corner portion was 88% covered (limit 80%)."""
    from multitude.metrics import zoning_checks

    lot = box(0, 0, 20, 50)
    nbrs = [box(20, 0, 50, 50), box(0, 50, 20, 80), box(-48, -48, -18, 80), box(-48, -48, 50, -18)]
    za = zoning.analyse("x", "R6", lot, nbrs)
    masses, trace = fill(za, Brief())
    checks = {c.key: c.assessment for c in zoning_checks(opt(masses), za)}
    assert trace[-1].applied and checks["lot_coverage"] == "pass"


def bent_rear_lot():
    """An interior lot whose rear line bends twice, as real lot lines do."""
    lot = Polygon([(0, 0), (60, 0), (60, 40), (40, 43), (20, 41), (0, 44)])
    behind = Polygon([(-30, 44), (0, 44), (20, 41), (40, 43), (60, 40), (90, 40), (90, 80),
                      (-30, 80)])
    nbrs = [box(-30, 0, 0, 44), box(60, 0, 90, 40), behind, box(-30, -60, 90, -30)]
    return zoning.analyse("x", "R7A", lot, nbrs, track="qualifying_affordable")


def test_a_bent_lot_line_leaves_no_slivers_in_the_yard():
    """User report, 31 Oct: separate rectangles left thin fins standing in the rear yard."""
    za = bent_rear_lot()
    assert za.lot_kind == "interior"
    ground = zoning.envelope_at(0.01, za)
    opened = ground.buffer(-1, join_style="mitre").buffer(1, join_style="mitre")
    assert ground.difference(opened).area < 0.5, "a sliver under 2 m wide stands in the yard"
    # Nothing buildable within the yard's depth of the rear line, at the bends too.
    rear = LineString([(60, 40), (40, 43), (20, 41), (0, 44)])
    assert ground.distance(rear) >= 20 * FT - 0.01


def test_every_storey_fits_where_the_rear_yard_deepens():
    """User report, 31 Oct: a base storey crossing 75 ft stood on the shallower yard's plan, so
    the recipe failed its own envelope check."""
    za = bent_rear_lot()
    masses, trace = fill(za, Brief(floor_to_floor_m=3.0))
    assert max(m.base_m + m.height_m for m in masses) > 75 * FT, "needs a storey over 75 ft"
    assert envelope_check(opt(masses), za)[0], envelope_check(opt(masses), za)[1]


def test_a_partial_storey_is_cut_square_to_the_building():
    """User report, 31 Oct: the cut followed map north, leaving a slanted end on a turned plan."""
    turned = affinity.rotate(box(0, 0, 60, 12), 37, origin=(0, 0))
    part = _part(turned, 300)
    assert part.area == pytest.approx(300, abs=0.5)
    pts = list(part.exterior.coords)
    sides = [math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 90
             for a, b in zip(pts, pts[1:], strict=False)]
    assert all(abs(s - 37) < 1e-3 for s in sides), sides


def test_a_sharp_inside_corner_grants_no_extra_land():
    """Review round 18: the mitre at a 90 degree corner gave land 35 m from a street the wide-street
    portion, adding about 112 m2 to the floor area cap."""
    from multitude.contracts import StreetEdge
    a = StreetEdge(a=(100, 50), b=(50, 50), length_m=50, normal=(0, 1), width_m=30, wide=True)
    b = StreetEdge(a=(50, 50), b=(50, 100), length_m=50, normal=(1, 0), width_m=30, wide=True)
    lot = Polygon([(0, 0), (100, 0), (100, 50), (50, 50), (50, 100), (0, 100)])
    edges = LineString([(100, 50), (50, 50), (50, 100)])
    for band in (zoning._band([a, b], 30.48), zoning._band([a, b], 30.48, lot)):
        assert not band.contains(Point(25, 25)), "35 m from the street"
        assert band.difference(edges.buffer(30.49)).area < 0.01


def test_a_very_short_rear_edge_leaves_no_slit_in_the_yard():
    """Review round 18: an edge under 0.3 m was dropped, leaving land 0.1 m from the rear line."""
    lot = Polygon([(0, 0), (60, 0), (60, 32), (30.1, 32), (29.9, 32.1), (0, 32.1)])
    behind = box(-30, 32.1, 90, 80)
    nbrs = [box(-30, 0, 0, 32.1), box(60, 0, 90, 32), behind, box(-30, -60, 90, -30)]
    za = zoning.analyse("x", "R7A", lot, nbrs, track="qualifying_affordable")
    assert not zoning.envelope_at(0.01, za).buffer(0.01).contains(Point(30, 31.9))


def test_tidying_never_adds_land():
    """Review round 18: a corner turning in by 5 mm was removed, moving the wall outward."""
    notched = Polygon([(0, 0), (20, 0), (20, 20), (10, 19.995), (0, 20)])
    assert trim_corners(notched).difference(notched).area < 1e-6
