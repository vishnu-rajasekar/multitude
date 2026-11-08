"""EN 17037's other three parts for each room: view out, sunlight exposure and glare.

Daylight provision, the first part, is in daylight.py. These use the same rooms, windows and sky
scene. Levels are the standard's (minimum, medium, high); the overall level of a part is the
weakest of its criteria.

  view out     horizontal sight angle at least 14, 28 or 54 degrees; distance to what blocks the
               view at least 6, 20 or 50 m; layers seen (sky, landscape, ground): landscape, then
               landscape and one more, then all three. Seen from the middle of the room, 3 m
               behind the glass, at a seated eye height of 1.2 m (declared: the standard leaves
               the position to the assessor).
  sunlight     hours the sun reaches the window on 21 March, counted only above a lowest sun
               altitude: at least 1.5, 3 or 4 hours. The reference point is on the inside face of
               the glass, at the middle of its width, 1.2 m up and at least 0.3 m above the sill.
               The standard lists the lowest altitude by city and New York is not on the list;
               19 degrees is Madrid's, the listed city at the same latitude (declared).
  glare        daylight glare probability from the light at the eyes (the simplified DGP of
               Wienold 2009: 6.22e-5 x vertical lux + 0.184), facing the window from the view
               out position, no blinds. A level is met if the probability is above 0.45, 0.40 or
               0.35 for no more than 5% of the occupied hours (8:00 to 18:00). The simplified DGP
               leaves out the sun seen directly, and the standard expects the blinds to be used,
               so this is a first check of the bare window, not a rating.

Sources: EN 17037:2018+A1:2022 levels as reproduced in arXiv 2109.11037 (view, sunlight) and KIT
publication 1000184216 (glare); the Madrid altitude from the table quoted on the Ladybug Tools
forum.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

import numpy as np

from .daylight import ROOM, TABLES_DIR, level_key
from .solar import sun_position
from .windows import bracket

ENVIEW_VERSION = "en17037/0.1.0"

EYE_M = 1.2
VIEW_DEPTH_M = 3.0
VIEW_LEVELS = ((14.0, 6.0, 1), (28.0, 20.0, 2), (54.0, 50.0, 3))
SUN_LEVELS = (1.5, 3.0, 4.0)
SUN_DAY = (3, 21)
SUN_STEP_MIN = 5
GAMMA_MIN_DEG = 19.0
GLARE_LEVELS = (0.45, 0.40, 0.35)
GLARE_SHARE = 0.05


def eye_tables_path(layout: str):
    """The glare tables for one window layout: light at the eyes from each sky patch."""
    return TABLES_DIR / f"{layout}_eye.npz"


def view_out(scene, at_floor, normal, along, wins) -> dict:
    """The view out of one room. `at_floor` is the window wall's middle at floor level, `normal`
    points out, `along` runs along the wall; `wins` are the room's windows (windows.py)."""
    x, y, z = at_floor
    nx, ny = normal
    q = VIEW_DEPTH_M
    half = ROOM["width_m"] / 2
    angle = sum(math.degrees(math.atan((s1 - half) / q) - math.atan((s0 - half) / q))
                for s0, s1, _z0, _z1 in wins)
    sill = z + min(w[2] for w in wins)
    head = z + max(w[3] for w in wins)
    eye = z + EYE_M
    mid = (sill + head) / 2
    dist, top = scene.first_wall((x + nx * 0.1, y + ny * 0.1, mid), (nx, ny), far=200.0)
    up, down = (head - eye) / q, (eye - sill) / q
    sky = up > 0 and (math.isinf(dist) or head + up * dist > top)
    ground = down > 0 and sill / down < dist
    landscape = (not math.isinf(dist)) or (sill <= eye <= head)
    layers = [n for n, seen in (("sky", sky), ("landscape", landscape), ("ground", ground)) if seen]
    level = 0
    for k, (a_min, d_min, n_min) in enumerate(VIEW_LEVELS):
        if angle >= a_min and dist >= d_min and landscape and len(layers) >= n_min:
            level = k + 1
    return {"level": level, "angle": round(angle, 1),
            "distance": None if math.isinf(dist) else round(dist, 1), "layers": layers}


def sun_directions(lat: float, lon: float, tz_hours: float) -> np.ndarray:
    """Unit vectors to the sun on 21 March, every SUN_STEP_MIN minutes, above GAMMA_MIN_DEG."""
    tz = timezone(timedelta(hours=tz_hours))
    start = datetime(2026, *SUN_DAY, tzinfo=tz)
    out = []
    for i in range(0, 24 * 60, SUN_STEP_MIN):
        az, alt = sun_position(start + timedelta(minutes=i + SUN_STEP_MIN / 2), lat, lon)
        if alt >= GAMMA_MIN_DEG:
            a, e = math.radians(az), math.radians(alt)
            out.append((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)))
    return np.array(out).reshape(-1, 3)


def sun_hours(scene, at_floor, normal, along, wins, suns: np.ndarray) -> float:
    """Hours of sun reaching the reference point on the inside face of the glass, on 21 March:
    through the window opening (the wall's thickness shades it) and past every solid."""
    if not len(suns):
        return 0.0
    x, y, z = at_floor
    nx, ny = normal
    dx, dy = along
    t = ROOM["wall_m"]
    s0, s1, z0, z1 = max(wins, key=lambda w: (w[1] - w[0]) * (w[3] - w[2]))
    half = ROOM["width_m"] / 2
    sc = (s0 + s1) / 2
    pz = max(EYE_M, z0 + 0.3)
    if pz > z1 - 0.05:
        pz = (z0 + z1) / 2
    out_ = suns[:, 0] * nx + suns[:, 1] * ny
    side = suns[:, 0] * dx + suns[:, 1] * dy
    front = out_ > 1e-6
    lateral = np.where(front, t * side / np.maximum(out_, 1e-6), np.inf)
    rise = np.where(front, t * suns[:, 2] / np.maximum(out_, 1e-6), np.inf)
    # The room runs along the wall the other way to (dx, dy) in the tables; windows here are
    # symmetric about the room's middle or nearly, so the offset is taken either way round.
    through = front & (np.abs(sc - half + lateral) <= (s1 - s0) / 2 + 1e-9) & (rise <= z1 - pz)
    if not through.any():
        return 0.0
    ox = x + dx * (sc - half) + nx * 0.05
    oy = y + dy * (sc - half) + ny * 0.05
    blocked = scene._blocked(ox, oy, z + pz, suns[through], 200.0)
    return float((~blocked).sum() * SUN_STEP_MIN / 60.0)


def level_of(value: float, levels: tuple) -> int:
    return sum(value >= v for v in levels)


def eye_table(normal, layout: str, wwr: float, part: str = "") -> np.ndarray:
    """Light at the eyes from each patch (1 x 146), from the stored glare tables, blended between
    WWR steps like the floor tables."""
    from .daylight import _read_tables, _stored

    tables = _stored(eye_tables_path(layout), _read_tables)
    az = math.degrees(math.atan2(normal[0], normal[1])) % 360
    n = ROOM["facings"]
    f = f"f{round(az / (360 / n)) % n}"
    lo, hi, t = bracket(layout, wwr)
    a = tables[f"{level_key(lo)}/{f}{part}"].astype(np.float32)
    if t <= 0.0:
        return a
    return np.float32(1.0 - t) * a + np.float32(t) * tables[f"{level_key(hi)}/{f}{part}"]


def glare(ev: np.ndarray) -> tuple[int, float]:
    """The glare level met (0 to 3) and the share of hours above the lowest level's limit, from
    the light at the eyes each occupied hour (lux)."""
    dgp = 6.22e-5 * ev + 0.184
    level = 0
    for k, lim in enumerate(GLARE_LEVELS):
        if (dgp > lim).mean() <= GLARE_SHARE:
            level = k + 1
    return level, float((dgp > GLARE_LEVELS[0]).mean())
