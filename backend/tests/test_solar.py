"""Solar checks: analytical shadow controls and an independent sun-position reference."""

import math
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import pvlib
import pytest
from shapely.geometry import box

from multitude.solar import TZ, day_steps, grid_points, shadow, sun_hours, sun_position

LAT, LON = 40.6567, -73.8762  # the study area


def test_shadow_length_of_a_column_matches_trigonometry():
    col = box(-0.05, -0.05, 0.05, 0.05)  # 10 cm column, 10 m high
    for alt in (15, 30, 45, 60):
        s = shadow(col, 10.0, az=180.0, alt=alt)  # sun due south -> shadow points north
        expected = 10.0 / math.tan(math.radians(alt))
        assert s.bounds[3] - 0.05 == pytest.approx(expected, rel=1e-6)
        assert s.bounds[1] == pytest.approx(-0.05)


def test_shadow_direction_follows_azimuth():
    col = box(-0.05, -0.05, 0.05, 0.05)
    s = shadow(col, 10.0, az=90.0, alt=45.0)  # sun in the east -> shadow to the west
    assert s.bounds[0] == pytest.approx(-10.05, rel=1e-6)


def test_equinox_noon_altitude_is_90_minus_latitude():
    # Solar noon near the March equinox: altitude about 90 - lat + declination (about 0.1 deg).
    steps = day_steps(datetime(2026, 3, 20).date(), LAT, LON)
    peak = max(alt for _, _, alt in steps)
    assert peak == pytest.approx(90 - LAT, abs=0.6)


def test_sun_position_agrees_with_pvlib_over_a_year():
    """pvlib (NREL SPA) is an independent implementation. Compare geometric angles."""
    times = [datetime(2026, 1, 1, 6, 0, tzinfo=TZ) + timedelta(days=d, hours=h)
             for d in range(0, 365, 9) for h in range(0, 14)]
    ref = pvlib.solarposition.get_solarposition(pd.DatetimeIndex(times), LAT, LON,
                                                method="nrel_numpy")
    errs_alt, errs_az = [], []
    for t, (_, r) in zip(times, ref.iterrows(), strict=True):
        az, alt = sun_position(t, LAT, LON)
        if r["elevation"] > 1:
            errs_alt.append(abs(alt - r["elevation"]))
            errs_az.append(abs((az - r["azimuth"] + 180) % 360 - 180))
    assert len(errs_alt) > 300
    assert max(errs_alt) < 0.05 and max(errs_az) < 0.1


def test_open_field_gets_all_daylight_and_a_wall_blocks_it():
    pts = np.array([[0.0, 0.0]])
    steps = day_steps(datetime(2026, 3, 21).date(), LAT, LON)
    daylight = len(steps) * 15 / 60
    assert sun_hours(pts, [], steps)[0] == pytest.approx(daylight)
    # A 30 m tall, 200 m long wall just south of the point shades it at midday on 21 March.
    wall = box(-100, -4, 100, -2)
    assert sun_hours(pts, [(wall, 30.0)], steps)[0] < daylight - 4


def test_grid_points_lie_inside_region():
    pts = grid_points(box(0, 0, 10, 4), 2.0)
    assert len(pts) == 10
    assert pts[:, 0].min() == pytest.approx(1.0) and pts[:, 1].max() == pytest.approx(3.0)


def test_raised_block_lets_sun_under_it_and_casts_its_shadow_further_away():
    """Regression (review round 4): ground shadows ignored a mass's base, so a block lifted 30 m
    shaded the ground as if it stood on it."""
    import numpy as np
    from shapely.geometry import box as _box

    from multitude.solar import DAYS, day_steps, sun_hours

    steps = day_steps(DAYS["mar21"], 40.66, -73.88)
    under = np.array([[5.0, 5.0]])
    block = _box(0, 0, 10, 10)
    on_ground = sun_hours(under, [(block, 3.0)], steps)[0]
    same = sun_hours(under, [(block, 3.0, 0.0)], steps)[0]
    lifted = sun_hours(under, [(block, 33.0, 30.0)], steps)[0]
    assert on_ground == 0 and same == on_ground
    assert lifted == 12  # at 30 m up, a 10 m block's shadow lands well away from its foot
    # About 30 m north the lifted block's midday shadow lands where a ground block's never does.
    north = np.array([[5.0, 30.0]])
    high = sun_hours(north, [(block, 33.0, 30.0)], steps)[0]
    low = sun_hours(north, [(block, 3.0)], steps)[0]
    assert high < low
