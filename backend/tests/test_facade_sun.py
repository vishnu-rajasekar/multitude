"""Facade sun: controls with answers known from sun geometry alone."""

from datetime import date

import pytest
from shapely.geometry import box

from multitude.contracts import DesignOption, DesignParams, Mass
from multitude.facade_sun import facade_sun
from multitude.geometry import to_rings
from multitude.solar import STEP_MIN, day_steps

LAT, LON = 40.66, -73.88
DEC, JUN = date(2026, 12, 21), date(2026, 6, 21)


def lone_box(h=12.0):
    m = Mass(id="m", role="bar", footprint=to_rings(box(0, 0, 20, 10)), floors=4, height_m=h,
             created_by="t")
    return DesignOption(id="t", site_bbl="t", family="bars", params=DesignParams(family="bars"),
                        method_version="t", masses=[m], trace=[], geometry_hash="t",
                        generated=True)


def test_lone_box_in_december():
    r = facade_sun(lone_box(), [], LAT, LON, {"dec21": DEC})["days"]["dec21"]["mean_h_by_facing"]
    steps = day_steps(DEC, LAT, LON)
    daylight = len(steps) * STEP_MIN / 60
    morning = sum(1 for _, az, _ in steps if az < 180) * STEP_MIN / 60
    assert r["N"] == 0.0  # the winter sun never reaches a north wall at 40.7 N
    assert r["S"] == pytest.approx(daylight)  # sun rises south of east and sets south of west
    assert r["E"] == pytest.approx(morning)
    assert r["W"] == pytest.approx(daylight - morning, abs=STEP_MIN / 60)


def test_north_wall_gets_early_and_late_sun_in_june():
    r = facade_sun(lone_box(), [], LAT, LON, {"jun21": JUN})["days"]["jun21"]["mean_h_by_facing"]
    # Expected straight from sun geometry: steps with the sun north of the east-west line.
    north = sum(1 for _, az, _ in day_steps(JUN, LAT, LON) if az < 90 or az > 270)
    assert r["N"] == pytest.approx(north * STEP_MIN / 60)  # about 7 h at 40.7 N


def test_tall_neighbour_to_the_south_shades_the_south_wall():
    wall = box(-50, -40, 70, -30)  # 30 m south of the box, 60 m tall
    free = facade_sun(lone_box(), [], LAT, LON, {"dec21": DEC})
    shaded = facade_sun(lone_box(), [(wall, 60.0)], LAT, LON, {"dec21": DEC})
    s0 = free["days"]["dec21"]["mean_h_by_facing"]["S"]
    s1 = shaded["days"]["dec21"]["mean_h_by_facing"]["S"]
    assert s1 < 0.25 * s0
