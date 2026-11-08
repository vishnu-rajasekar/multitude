"""Window layouts (windows.py) and how the room study reads them."""

import numpy as np
import pytest

from multitude import daylight, windows
from multitude.contracts import Brief, Glazing
from multitude.energy import room_areas

ROOM_WALL = windows.WIDTH_M * windows.STOREY_M


@pytest.mark.parametrize("layout", windows.LAYOUTS)
def test_every_layout_glazes_exactly_its_ratio_and_stays_in_the_room(layout):
    for wwr in np.linspace(windows.MIN_WWR, windows.MAX_WWR[layout], 9):
        ws = windows.windows(layout, float(wwr))
        assert windows.glass_m2(layout, float(wwr)) == pytest.approx(wwr * ROOM_WALL, rel=1e-9)
        for s0, s1, z0, z1 in ws:
            assert 0 <= s0 < s1 <= windows.WIDTH_M and 0 <= z0 < z1 <= windows.CLEAR_M
        # Windows of one room never overlap.
        for i, a in enumerate(ws):
            for b in ws[i + 1:]:
                assert a[1] <= b[0] or b[1] <= a[0]


def test_the_old_assumed_window_is_punched_at_its_own_ratio():
    old = 2.4 * 1.65 / ROOM_WALL
    (s0, s1, z0, z1), = windows.windows("punched", old)
    assert (s1 - s0, z0, z1) == pytest.approx((2.4, 0.75, 2.4))


def test_ratios_outside_a_layout_are_refused():
    with pytest.raises(windows.WindowError):
        windows.windows("paired", 0.8)
    with pytest.raises(windows.WindowError):
        windows.windows("ribbon", 0.1)
    with pytest.raises(windows.WindowError):
        windows.windows("bay", 0.4)


def test_table_steps_cover_each_layout_and_blend_between_them():
    for layout in windows.LAYOUTS:
        lv = windows.LEVELS[layout]
        assert lv[0] == windows.MIN_WWR and lv[-1] == windows.MAX_WWR[layout]
        assert list(lv) == sorted(set(lv))
    lo, hi, t = windows.bracket("punched", 0.4)
    assert (lo, hi) == (0.3, 0.45) and t == pytest.approx(2 / 3)
    assert windows.bracket("punched", 0.45)[2] in (0.0, 1.0)


def test_more_glass_gives_more_daylight_at_every_layout():
    for layout in windows.LAYOUTS:
        lv = windows.LEVELS[layout]
        lo = daylight.table_for((0.0, 1.0), layout, lv[0]).sum()
        hi = daylight.table_for((0.0, 1.0), layout, lv[-1]).sum()
        assert hi > 1.5 * lo


def test_energy_counts_the_glass_it_is_given():
    one = np.array([False])
    a = room_areas(one, one, one, np.array([2.0]))
    b = room_areas(one, one, one, np.array([6.0]))
    assert a["window_m2"][0] == 2.0 and b["window_m2"][0] == 6.0
    assert a["wall_m2"][0] - b["wall_m2"][0] == pytest.approx(4.0)


def test_glazing_lives_in_the_brief_and_checks_its_ratios():
    assert Brief().glazing == Glazing(layout="punched", wwr=0.4)
    with pytest.raises(ValueError):
        Glazing(wwr=0.95)
    with pytest.raises(ValueError):
        Glazing(wwr_by_facing={"S": 0.05})
