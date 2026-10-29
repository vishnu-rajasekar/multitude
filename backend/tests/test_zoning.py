"""Zoning envelope control cases on simple lots, with answers worked out by hand from ZR text."""

import pytest
from shapely.geometry import box

from multitude import zoning
from multitude.contracts import DesignOption, Mass
from multitude.geometry import to_rings
from multitude.metrics import envelope_check

FT = 0.3048


def street_block(street_w: float, depth: float = 30.0):
    """A 30 m wide lot facing a street to the south, with lots on the other three sides."""
    lot = box(0, 0, 30, depth)
    nbrs = [box(-30, 0, 0, depth), box(30, 0, 60, depth), box(0, depth, 30, depth + 30),
            box(-30, -street_w - 30, 60, -street_w)]
    return lot, nbrs


def limit(za, key, portion=None):
    return next(x.value for x in za.limits
                if x.key == key and (portion is None or x.portion == portion))


def test_interior_lot_on_narrow_street():
    lot, nbrs = street_block(18.0)
    za = zoning.analyse("x", "R6", lot, nbrs)
    assert za.lot_kind == "interior"
    assert len(za.streets) == 1 and za.streets[0].wide is False
    assert za.streets[0].width_m == pytest.approx(18.0, abs=0.01)
    assert za.max_floor_area_m2 == pytest.approx(2.20 * 900)
    assert limit(za, "max_height") == pytest.approx(55 * FT)
    assert limit(za, "max_base") == pytest.approx(45 * FT)
    # Ground tier: lot minus a 20 ft rear yard. Upper tier: also minus a 15 ft setback.
    ground = zoning.envelope_at(1.0, za)
    assert ground.area == pytest.approx(30 * (30 - 20 * FT), rel=1e-6)
    upper = zoning.envelope_at(15.0, za)
    assert upper.area == pytest.approx(30 * (30 - 20 * FT - 15 * FT), rel=1e-6)
    assert zoning.envelope_at(55 * FT + 0.1, za).is_empty


def test_wide_street_whole_lot_within_100_ft():
    lot, nbrs = street_block(25.0)
    za = zoning.analyse("x", "R6", lot, nbrs)
    assert za.streets[0].wide is True
    assert za.max_floor_area_m2 == pytest.approx(3.00 * 900)
    assert limit(za, "max_height") == pytest.approx(75 * FT)
    assert limit(za, "setback") == pytest.approx(10 * FT)
    # Above the base, a wide-street wall sets back 10 ft (not 15).
    upper = zoning.envelope_at(21.0, za)
    assert upper.area == pytest.approx(30 * (30 - 20 * FT - 10 * FT), rel=1e-6)


def test_deep_lot_splits_at_100_ft_from_wide_street():
    lot, nbrs = street_block(25.0, depth=50.0)
    za = zoning.analyse("x", "R6", lot, nbrs)
    near = 30 * 100 * FT
    assert za.max_floor_area_m2 == pytest.approx(3.00 * near + 2.20 * (1500 - near), rel=1e-6)
    assert {p["rules"] for p in za.portions} == {"R6-wide", "R6-narrow"}


def test_affordable_track_raises_far_and_height():
    lot, nbrs = street_block(18.0)
    za = zoning.analyse("x", "R6", lot, nbrs, "qualifying_affordable")
    assert za.max_floor_area_m2 == pytest.approx(3.90 * 900)
    assert limit(za, "max_height") == pytest.approx(85 * FT)
    # Above 75 ft the rear yard deepens to 30 ft.
    top = zoning.envelope_at(80 * FT, za)
    assert top.area == pytest.approx(30 * (30 - 30 * FT - 15 * FT), rel=1e-6)


def test_corner_lot_has_no_rear_yard_and_full_coverage():
    lot = box(0, 0, 30, 30)
    nbrs = [box(30, 0, 60, 30), box(0, 30, 30, 60), box(-48, -48, -18, 60), box(-48, -48, 60, -18)]
    za = zoning.analyse("x", "R7A", lot, nbrs)
    assert za.lot_kind == "corner"
    assert limit(za, "coverage") == 1.0
    assert zoning.envelope_at(1.0, za).area == pytest.approx(900, rel=1e-6)
    assert za.max_floor_area_m2 == pytest.approx(4.00 * 900)


def test_unsupported_district_is_not_guessed():
    lot, nbrs = street_block(18.0)
    za = zoning.analyse("x", "R3-2", lot, nbrs)
    assert not za.supported and za.max_floor_area_m2 is None and not za.envelope


def _option(fp, floors, ftf=3.0):
    m = Mass(id="m1", role="wing", footprint=to_rings(fp), floors=floors, height_m=floors * ftf,
             created_by="test")
    return DesignOption(id="o", site_bbl="x", family="court", params={"family": "court"},
                        masses=[m], trace=[], generated=True, geometry_hash="h", method_version="t")


def test_envelope_check_catches_rear_yard_and_height():
    lot, nbrs = street_block(18.0)
    za = zoning.analyse("x", "R6", lot, nbrs)
    ok, _ = envelope_check(_option(box(0, 0, 30, 10), 4), za)  # 12 m, front 10 m only
    assert ok
    ok, why = envelope_check(_option(box(0, 0, 30, 30), 2), za)  # fills the rear yard
    assert not ok and "outside" in why[0]
    ok, _ = envelope_check(_option(box(0, 0, 30, 10), 6), za)  # 18 m > 55 ft and no setback
    assert not ok


# ---- review round 4 regressions ------------------------------------------------------------


def test_street_just_under_75_ft_is_not_wide():
    lot, nbrs = street_block(22.5)  # 73.8 ft
    za = zoning.analyse("x", "R6", lot, nbrs)
    assert za.streets[0].wide is None and not za.complete
    assert za.max_floor_area_m2 == pytest.approx(2.20 * 900)


def test_missing_rear_neighbour_does_not_remove_the_rear_yard():
    lot, nbrs = street_block(18.0)
    nbrs = [n for n in nbrs if n.bounds[1] < 30]  # drop the lot behind
    za = zoning.analyse("x", "R6", lot, nbrs)
    assert za.lot_kind == "interior" and not za.complete
    assert zoning.envelope_at(1.0, za).area == pytest.approx(30 * (30 - 20 * FT), rel=1e-6)


def test_corner_allowance_only_on_the_corner_portion():
    lot = box(0, 0, 50, 50)
    nbrs = [box(50, 0, 80, 50), box(0, 50, 50, 80), box(-48, -48, -18, 80), box(-48, -48, 80, -18)]
    za = zoning.analyse("x", "R6", lot, nbrs)
    corner = (100 * FT) ** 2
    assert za.lot_kind == "corner" and not za.complete
    assert limit(za, "coverage") == pytest.approx((corner + 0.8 * (2500 - corner)) / 2500)


def test_r7_within_100_ft_of_a_wide_street_gets_far_4():
    lot, nbrs = street_block(25.0)
    za = zoning.analyse("x", "R7-1", lot, nbrs)
    assert za.max_floor_area_m2 == pytest.approx(4.00 * 900)


def test_recessed_base_still_needs_an_upper_setback():
    lot, nbrs = street_block(25.0)  # R6 wide street: base up to 65 ft (19.8 m), 75 ft max
    za = zoning.analyse("x", "R6", lot, nbrs)
    recessed = box(0, 10 * FT, 30, 30 - 20 * FT)  # base wall 10 ft back, clear of the rear yard
    ok, why = envelope_check(_option(recessed, 7), za)  # 21 m, no step at all
    assert not ok and "street line" in " ".join(why)
    stepped = [_option(recessed, 6).masses[0],
               _option(box(0, 10 * FT + 7 * FT, 30, 30 - 20 * FT), 1).masses[0]
               .model_copy(update={"id": "m2", "base_m": 18.0})]
    o = _option(recessed, 6)
    o.masses = stepped
    assert envelope_check(o, za)[0]


# ---- review round 5 regressions ------------------------------------------------------------


def _solids(*specs):
    from multitude.contracts import Mass
    from multitude.geometry import to_rings as tr

    ms = [Mass(id=f"m{i}", role="wing", footprint=tr(fp), floors=round(h / 3), height_m=h,
               base_m=b, created_by="t") for i, (fp, b, h) in enumerate(specs)]
    o = _option(box(0, 0, 1, 1), 1)
    o.masses = ms
    return o


def test_a_flush_wing_does_not_excuse_a_recessed_wing_from_its_setback():
    lot, nbrs = street_block(25.0)  # wide street, base up to 19.8 m
    za = zoning.analyse("x", "R6", lot, nbrs)
    flush = (box(0, 0, 15, 15), 0.0, 18.0)
    recessed_tall = (box(15, 10 * FT, 30, 20), 0.0, 21.0)  # no step above the base
    ok, why = envelope_check(_solids(flush, recessed_tall), za)
    assert not ok and "7 ft" in " ".join(why)


def test_each_zoning_portion_uses_its_own_base_height():
    lot, nbrs = street_block(25.0, depth=50.0)  # wide portion near the street, narrow behind
    za = zoning.analyse("x", "R6", lot, nbrs)
    wing = (box(0, 0, 30, 10), 0.0, 18.0)  # flush, 18 m, wholly in the wide portion (65 ft base)
    assert envelope_check(_solids(wing), za)[0]


def test_unused_corner_coverage_cannot_be_spent_on_the_rest():
    from multitude.metrics import coverage_issues

    lot = box(0, 0, 50, 50)
    nbrs = [box(50, 0, 80, 50), box(0, 50, 50, 80), box(-48, -48, -18, 80), box(-48, -48, 80, -18)]
    za = zoning.analyse("x", "R6", lot, nbrs)
    corner = box(0, 0, 100 * FT, 100 * FT)
    plan = lot.difference(box(0, 0, 20, 20))  # empty square in the corner, the rest all built
    worst, bad = coverage_issues(_solids((plan, 0.0, 9.0)), za)
    assert bad and "rest of the lot" in bad[0]
    assert corner.area > 400


def test_failures_that_depend_only_on_uncertain_data_are_unassessed():
    from multitude.metrics import zoning_checks

    lot, nbrs = street_block(23.0)  # within 1 m of 75 ft: uncertain
    za = zoning.analyse("x", "R6", lot, nbrs)
    assert not za.complete and za.permissive is not None
    # 18 m tall, flush: over the narrow base (13.7 m) but under the wide one (19.8 m).
    run = zoning_checks(_solids((box(0, 0, 30, 10), 0.0, 18.0)), za)
    checks = {c.key: c.assessment for c in run}
    assert checks["envelope"] == "unassessed"
    # 30 m tall fails on every reading.
    run = zoning_checks(_solids((box(0, 0, 30, 10), 0.0, 30.0)), za)
    checks = {c.key: c.assessment for c in run}
    assert checks["envelope"] == "fail"


def test_a_sliver_portion_does_not_crash_the_analysis():
    """Regression: a lot portion under 1 m2 snapped to nothing and crashed the ring code."""
    lot, nbrs = street_block(25.0, depth=30.0 + 100 * FT - 30.0 + 0.01)  # 1 cm past 100 ft
    za = zoning.analyse("x", "R6", lot, nbrs)
    assert all(p["parts"] for p in za.height_portions)


# ---- review round 6 regressions ------------------------------------------------------------


def test_a_wall_narrower_than_a_metre_cannot_slip_between_stations():
    lot, nbrs = street_block(25.0)
    za = zoning.analyse("x", "R6", lot, nbrs)
    thin = (box(0.6, 10 * FT, 1.4, 23.0), 0.0, 21.0)  # 0.8 m wide, recessed, no upper step
    ok, why = envelope_check(_solids(thin), za)
    assert not ok, "a thin wall between stations passed"


def test_coverage_fails_definitely_only_if_no_reading_of_the_frontage_allows_it():
    from multitude.metrics import zoning_checks

    lot = box(0, 0, 50, 80)
    nbrs = [box(50, 0, 80, 80), box(-30, -48, 80, -18)]  # east neighbour, south street only
    za = zoning.analyse("x", "R6A", lot, nbrs)
    assert not za.complete
    run = zoning_checks(_solids((box(0, 0, 50, 67.7), 0.0, 9.0)), za)
    assert {c.key: c.assessment for c in run}["lot_coverage"] in ("pass", "unassessed")
