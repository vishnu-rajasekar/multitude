"""EN 17037 view out, sunlight and glare (en17037.py), on cases that can be worked by hand."""

import math

import numpy as np
import pytest
from shapely.geometry import box

from multitude import climate, en17037
from multitude.daylight import SkyScene
from multitude.windows import windows

SOUTH = (0.0, -1.0)
ALONG = (1.0, 0.0)


def test_view_out_from_an_open_site_is_limited_by_the_window_width():
    punched = windows("punched", 0.4)
    v = en17037.view_out(SkyScene([]), (0.0, 0.0, 3.0), SOUTH, ALONG, punched)
    w = punched[0][1] - punched[0][0]
    assert v["angle"] == pytest.approx(math.degrees(2 * math.atan(w / 2 / 3.0)), abs=0.1)
    assert v["distance"] is None and v["layers"] == ["sky", "landscape", "ground"]
    assert v["level"] == 2  # 47 degrees: medium, not the 54 high needs
    ribbon = en17037.view_out(SkyScene([]), (0.0, 0.0, 3.0), SOUTH, ALONG, windows("ribbon", 0.6))
    assert ribbon["level"] == 3


def test_a_building_across_the_street_shortens_the_view():
    across = SkyScene([(box(-50, -22, 50, -10), 0.0, 40.0)])  # 10 m away, 40 m tall
    v = en17037.view_out(across, (0.0, 0.0, 3.0), SOUTH, ALONG, windows("ribbon", 0.6))
    assert v["distance"] == pytest.approx(10.0, abs=0.2)
    assert "sky" not in v["layers"] and v["level"] == 1  # 6 m < 10 m < 20 m


def test_sun_reaches_a_south_window_and_never_a_north_one():
    c = climate.summary()
    suns = en17037.sun_directions(c["lat"], c["lon"], round(c["lon"] / 15))
    alt = np.degrees(np.arcsin(suns[:, 2]))
    assert alt.min() >= en17037.GAMMA_MIN_DEG
    wins = windows("punched", 0.4)
    south = en17037.sun_hours(SkyScene([]), (0.0, 0.0, 3.0), SOUTH, ALONG, wins, suns)
    north = en17037.sun_hours(SkyScene([]), (0.0, 0.0, 3.0), (0.0, 1.0), (-1.0, 0.0), wins, suns)
    assert south >= 4.0 and north == 0.0
    blocked = SkyScene([(box(-50, -22, 50, -10), 0.0, 60.0)])
    assert en17037.sun_hours(blocked, (0.0, 0.0, 3.0), SOUTH, ALONG, wins, suns) < south


def test_glare_levels_follow_the_five_percent_rule():
    dark = np.full(1000, 500.0)
    assert en17037.glare(dark) == (3, 0.0)
    # Above the 0.45 limit (about 4,280 lux at the eyes) for 6% of the hours: no level.
    ev = np.full(1000, 500.0)
    ev[:60] = 5000.0
    level, share = en17037.glare(ev)
    assert level == 0 and share == pytest.approx(0.06)
