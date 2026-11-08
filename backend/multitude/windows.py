"""Window layouts on the assumed room's outside wall, sized by wall-to-window ratio (WWR).

WWR here is glass opening area over the room's share of the facade, one storey high: the room's
width (3.6 m) times the storey (3.0 m). The room's clear height is 2.7 m, so no layout can glaze
more than 90%. Each layout is a rule that turns a WWR into window rectangles on the wall, in the
room's own coordinates: s along the wall from the room's left edge (0 to 3.6 m), z above its floor.

  punched           one window, centred, head at 2.4 m and 1.65 m tall (the old assumed window
                    at 37%); wider for more glass, up to 0.2 m from each side wall, then taller
  ribbon            a strip the full width of the room, head at 2.4 m, taller for more glass
                    (it runs on into the next room, as a ribbon window does)
  floor_to_ceiling  full height, floor to ceiling, centred, wider for more glass
  paired            two windows centred at the room's quarter points, head at 2.4 m and 1.65 m
                    tall, then taller

The daylight room tables are calculated with Radiance for each layout at the WWR steps in
`LEVELS` (scripts/daylight_bench.py --tables); values between steps are interpolated.
"""

from __future__ import annotations

from typing import Literal

Layout = Literal["punched", "ribbon", "floor_to_ceiling", "paired"]
LAYOUTS: tuple[Layout, ...] = ("punched", "ribbon", "floor_to_ceiling", "paired")
LABELS = {
    "punched": "Punched",
    "ribbon": "Ribbon",
    "floor_to_ceiling": "Floor to ceiling",
    "paired": "Paired",
}

WIDTH_M = 3.6  # the assumed room's width, as daylight.ROOM
CLEAR_M = 2.7  # floor to ceiling
STOREY_M = 3.0  # floor to floor, for the ratio
HEAD_M = 2.4
TALL_M = 1.65
SIDE_M = 0.2  # least wall beside a punched window
PAIR_GAP_M = 0.3  # least wall between and beside paired windows

MIN_WWR = 0.15
# The most glass each layout can hold in the room, and the steps its tables are calculated at.
MAX_WWR: dict[Layout, float] = {
    "punched": round((WIDTH_M - 2 * SIDE_M) * CLEAR_M / (WIDTH_M * STOREY_M), 4),
    "ribbon": round(CLEAR_M / STOREY_M, 4),
    "floor_to_ceiling": round(CLEAR_M / STOREY_M, 4),
    "paired": round(2 * (WIDTH_M / 2 - 1.5 * PAIR_GAP_M) * CLEAR_M / (WIDTH_M * STOREY_M), 4),
}
STEPS = (0.15, 0.3, 0.45, 0.6, 0.75, 0.9)
LEVELS: dict[Layout, tuple[float, ...]] = {
    k: tuple(sorted({*(v for v in STEPS if v < MAX_WWR[k] - 1e-6), MAX_WWR[k]})) for k in LAYOUTS
}

Rect = tuple[float, float, float, float]  # s from, s to, z from, z to


class WindowError(ValueError):
    pass


def _band(width: float, area: float, head: float = HEAD_M) -> tuple[float, float]:
    """Sill and head of a window this wide holding this area: 1.65 m tall at first, taller below
    a 2.4 m head next, then up to the ceiling."""
    h = area / width
    if h <= head:
        return head - h, head
    return 0.0, min(CLEAR_M, h)


def windows(layout: str, wwr: float) -> list[Rect]:
    """Window rectangles on the room's wall for this layout and ratio."""
    if layout not in LAYOUTS:
        raise WindowError(f"unknown window layout {layout!r}; one of {', '.join(LAYOUTS)}")
    top = MAX_WWR[layout]  # type: ignore[index]
    if not MIN_WWR - 1e-9 <= wwr <= top + 1e-9:
        raise WindowError(
            f"{LABELS[layout]} windows hold {MIN_WWR:.0%} to {top:.0%} of the wall, not {wwr:.0%}"
        )
    area = wwr * WIDTH_M * STOREY_M
    if layout == "ribbon":
        z0, z1 = _band(WIDTH_M, area)
        return [(0.0, WIDTH_M, z0, z1)]
    if layout == "floor_to_ceiling":
        w = min(WIDTH_M, area / CLEAR_M)
        s0 = (WIDTH_M - w) / 2
        return [(s0, s0 + w, 0.0, CLEAR_M)]
    if layout == "punched":
        w = min(WIDTH_M - 2 * SIDE_M, area / TALL_M)
        z0, z1 = _band(w, area)
        s0 = (WIDTH_M - w) / 2
        return [(s0, s0 + w, z0, z1)]
    # paired
    w_max = WIDTH_M / 2 - 1.5 * PAIR_GAP_M
    w = min(w_max, area / 2 / TALL_M)
    z0, z1 = _band(w, area / 2)
    out = []
    for c in (WIDTH_M / 4, 3 * WIDTH_M / 4):
        out.append((c - w / 2, c + w / 2, z0, z1))
    return out


def glass_m2(layout: str, wwr: float) -> float:
    return sum((s1 - s0) * (z1 - z0) for s0, s1, z0, z1 in windows(layout, wwr))


def bracket(layout: str, wwr: float) -> tuple[float, float, float]:
    """The two table steps either side of wwr and the weight of the upper one."""
    lv = LEVELS[layout]  # type: ignore[index]
    if wwr <= lv[0]:
        return lv[0], lv[0], 0.0
    for a, b in zip(lv[:-1], lv[1:], strict=True):
        if wwr <= b + 1e-12:
            return a, b, (wwr - a) / (b - a)
    return lv[-1], lv[-1], 0.0


def centre_height(layout: str, wwr: float) -> float:
    """Height of the glass's centre above the floor, area-weighted: where the sky is looked for."""
    ws = windows(layout, wwr)
    a = sum((s1 - s0) * (z1 - z0) for s0, s1, z0, z1 in ws)
    return sum((s1 - s0) * (z1 - z0) * (z0 + z1) / 2 for s0, s1, z0, z1 in ws) / a
