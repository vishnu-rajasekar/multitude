"""European standards next to the US ones: EN 17037 daylight, EN 16798-1 adaptive limit."""

import numpy as np
import pytest

from multitude.daylight import en17037
from multitude.energy import adaptive_limit, adaptive_limit_en


def test_en16798_limit_by_hand_for_a_steady_year():
    # A year at 20 C: running mean 20, comfort 0.33 x 20 + 18.8 = 25.4, Category II + 3 K.
    lim = adaptive_limit_en(np.full(8760, 20.0))
    assert lim[24 * 100] == pytest.approx(28.4)
    # ASHRAE 55 at the same mean: 0.31 x 20 + 17.8 + 3.5 = 27.5.
    assert adaptive_limit(np.full(8760, 20.0))[24 * 100] == pytest.approx(27.5)


def test_en16798_does_not_apply_outside_its_range():
    assert np.isnan(adaptive_limit_en(np.full(8760, 5.0))).all()


def test_en17037_levels_from_the_floor_grid():
    hours = 100
    # Every point at 800 lux all the time: high.
    assert en17037(np.full((60, hours), 800.0))[0] == 3
    # Half the points at 350 lux, the rest at 150: target met on half the floor, 100 lux on all.
    lux = np.vstack([np.full((30, hours), 350.0), np.full((30, hours), 150.0)])
    level, share = en17037(lux)
    assert level == 1 and share == pytest.approx(0.5)
    # A dark back: 10 of 60 points under 100 lux fails the 95% minimum.
    lux[-10:] = 50.0
    assert en17037(lux)[0] == 0
