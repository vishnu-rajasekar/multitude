"""Annual daylight in seconds: a room table, a sky mask and the year's sky.

The slow part of an annual daylight run is tracing light around a room. For a massing there are no
real rooms yet, so every room is the same assumed room, and that part can be done once:

  1. Room table. Radiance traces light from each of 145 sky patches and the ground through the
     window of one assumed room, with five bounces, for each facing. Calculated once and stored.
  2. Sky mask. For a window on a real massing, which of those patches can it see past its own
     building and its neighbours? Plain geometry, a few milliseconds.
  3. The year's sky. Radiance's gendaymtx (Perez all-weather model) turns the weather file into the
     brightness of each patch for each of the 8,760 hours. Calculated once per weather file.

  lux at a point, each hour = sum over patches of table x mask x sky brightness
                              + light reflected off the neighbours' walls that block the others
                              + light off the street, where the street itself sees the sky

The tables are traced in open ground, so part of their light arrives off sunlit ground. Between
buildings the street is mostly in shade, and below the horizon a window often sees the facade
opposite instead. So each table comes in two parts: the light that arrives with the ground black,
and the rest, the light by way of the ground. The second part counts only as far as the street in
front of the window sees each patch of sky; where the window looks down at a wall, the wall's
brightness takes the street's place. A neighbour's wall is as bright as the light on a wall facing
back at the window, from the sky it sees.

This is not a neural network: there is nothing to train and it does not guess outside its data.
Its error is measured against a full Radiance run by scripts/daylight_bench.py.

What it is not: a daylight certificate. The room is assumed, blinds are not modelled, sun through a
window is spread across a sky patch, and light reflected off neighbours and the street is worked out
from a few sample directions, not traced.
"""

from __future__ import annotations

import hashlib
import math

import numpy as np
import shapely
from shapely import STRtree
from shapely.geometry import Point

from .data.nyc import ROOT
from .geometry import polygons
from .windows import bracket

DATA = ROOT / "data" / "climate"
SKY_PATH = DATA / "sky_jfk_mf1.npz"
SOLAR_SKY_PATH = DATA / "sky_solar_jfk_mf1.npz"
TABLES_DIR = DATA / "room_tables_v2"
DEFAULT_LAYOUT = "punched"
DEFAULT_WWR = 0.4


def tables_path(layout: str):
    """The room tables for one window layout, every WWR step and facing (windows.LEVELS)."""
    return TABLES_DIR / f"{layout}.npz"


def level_key(wwr: float) -> str:
    return f"w{wwr:.4f}"


ADAPTER_VERSION = "daylight/0.7.1"  # 0.7: light off the street and neighbours; 0.7.1 first_wall

# The assumed room. A residential room with typical finishes and low-e double glazing.
ROOM = {
    "width_m": 3.6,
    "depth_m": 6.0,
    "height_m": 2.7,
    "wall_m": 0.25,
    "window_w_m": 2.4,
    "sill_m": 0.75,
    "head_m": 2.4,
    "floor_reflect": 0.2,
    "wall_reflect": 0.5,
    "ceiling_reflect": 0.7,
    "outside_reflect": 0.3,
    "glass_tn": 0.65,  # transmissivity for a visible transmittance of 0.6
    "grid_m": 0.6,
    "workplane_m": 0.76,
    "facings": 24,
}

# Spatial daylight autonomy thresholds, after IES LM-83: 300 lux for half of 8:00 to 18:00.
LUX = 300.0
TIME_SHARE = 0.5
OUTSIDE_REFLECT = ROOM["outside_reflect"]
GROUND_REFLECT = 0.2  # the open ground the tables were traced over (scripts/daylight_bench.py)

# Tregenza sky: patches per band, 12 degrees tall, plus one at the zenith.
BANDS = [30, 30, 24, 24, 18, 12, 6]


def patch_directions(samples: int = 3) -> tuple[np.ndarray, np.ndarray]:
    """Directions spread over each sky patch, and which patch each belongs to (1 to 145; 0 is the
    ground). Patch order follows Radiance's: each band starts north and turns east."""
    dirs, owner = [], []
    k = 1
    for b, n in enumerate(BANDS):
        for i in range(n):
            az_c = i * 360.0 / n
            az_w = 360.0 / n
            for sa in range(samples):
                for se in range(samples):
                    az = az_c + ((sa + 0.5) / samples - 0.5) * az_w
                    alt = b * 12 + (se + 0.5) / samples * 12
                    a, e = math.radians(az), math.radians(alt)
                    dirs.append((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)))
                    owner.append(k)
            k += 1
    # The zenith cap above 84 degrees.
    for i in range(samples * samples):
        a = 2 * math.pi * i / (samples * samples)
        e = math.radians(87.0)
        dirs.append((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)))
        owner.append(k)
    return np.array(dirs), np.array(owner)


_DIRS, _OWNER = patch_directions(samples=2)


class SkyScene:
    """Every solid's plan edges, ready for asking what a window can see."""

    def __init__(self, solids: list):
        rows = []
        self.solids = solids
        for plan, bottom, top in solids:
            for p in polygons(plan):
                for ring in (p.exterior, *p.interiors):
                    c = np.asarray(ring.coords)[:, :2]
                    for (ax, ay), (ex, ey) in zip(c[:-1], c[1:], strict=True):
                        rows.append((ax, ay, ex, ey, bottom, top))
        self.segs = np.array(rows) if rows else np.zeros((0, 6))
        self.tree = STRtree([s[0] for s in solids]) if solids else None
        self.lifted = [s for s in solids if s[1] > 0]
        self._up: dict = {}

    def _blocked(self, x0: float, y0: float, z0: float, d: np.ndarray, reach: float) -> np.ndarray:
        """For each direction, does a ray climbing from this point hit a solid? A rising ray can
        enter a prism through a wall or its underside; a solid wholly below it cannot block."""
        out = np.zeros(len(d), dtype=bool)
        if not len(d):
            return out
        horiz = np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-9)
        ux, uy = d[:, 0] / horiz, d[:, 1] / horiz
        rise = d[:, 2] / horiz
        segs = self.segs
        if len(segs):
            # Near if the edge's extent comes within reach: a long wall can pass close by while both
            # of its ends are far away.
            lo_x, hi_x = np.minimum(segs[:, 0], segs[:, 2]), np.maximum(segs[:, 0], segs[:, 2])
            lo_y, hi_y = np.minimum(segs[:, 1], segs[:, 3]), np.maximum(segs[:, 1], segs[:, 3])
            keep = (
                (segs[:, 5] > z0)
                & (lo_x - x0 < reach)
                & (x0 - hi_x < reach)
                & (lo_y - y0 < reach)
                & (y0 - hi_y < reach)
            )
            segs = segs[keep]
        if len(segs):
            ax, ay = segs[:, 0] - x0, segs[:, 1] - y0
            sx, sy = segs[:, 2] - segs[:, 0], segs[:, 3] - segs[:, 1]
            den = ux[:, None] * sy - uy[:, None] * sx
            den[np.abs(den) < 1e-12] = np.nan
            dist = (ax * sy - ay * sx) / den
            along = (ax * uy[:, None] - ay * ux[:, None]) / den
            z = z0 + dist * rise[:, None]
            hit = (
                (dist > 0.02) & (along >= 0) & (along <= 1) & (z >= segs[:, 4]) & (z <= segs[:, 5])
            )
            out |= hit.any(axis=1)
        for plan, bottom, _top in self.lifted:
            if bottom > z0:
                dist = (bottom - z0) / np.maximum(rise, 1e-9)
                out |= shapely.contains_xy(plan, x0 + ux * dist, y0 + uy * dist)
        return out

    def mask(
        self, at: tuple[float, float, float], normal: tuple[float, float], reach: float = 200.0
    ) -> np.ndarray:
        """Share of each sky patch a window at `at` can see, length 146, with the ground first.

        All zeros means no outlook at all: the window point is inside another solid, a wall where
        masses meet or a party wall against a neighbour.
        """
        x0, y0, z0 = at
        if self.tree is not None:
            here = Point(x0, y0)
            for i in self.tree.query(here):
                plan, b, t = self.solids[int(i)]
                if b <= z0 <= t and plan.contains(here):
                    return np.zeros(146)
        dirs = _DIRS
        front = dirs[:, 0] * normal[0] + dirs[:, 1] * normal[1] > 0
        seen = np.zeros(len(dirs))
        seen[front] = 1.0 - self._blocked(x0, y0, z0, dirs[front], reach)
        out = np.ones(146)
        # The ground stays: reflected light from it is in the table. A patch with no direction in
        # front of the wall cannot reach the window at all and the table already says so.
        in_front = np.bincount(_OWNER, weights=front.astype(float), minlength=146)
        totals = np.bincount(_OWNER, weights=seen, minlength=146)
        usable = in_front[1:] > 0
        out[1:][usable] = totals[1:][usable] / in_front[1:][usable]
        return out

    def _falling_hit(self, x0: float, y0: float, z0: float, d: np.ndarray) -> np.ndarray:
        """For each falling direction, the horizontal distance to the first wall it meets, or
        infinity. Rays fall away from their own wall, so they never meet it."""
        out = np.full(len(d), np.inf)
        segs = self.segs
        if len(segs):
            # Only walls standing below the window and within the farthest landing point.
            far = z0 / _DOWN_TAN.min()
            lo_x, hi_x = np.minimum(segs[:, 0], segs[:, 2]), np.maximum(segs[:, 0], segs[:, 2])
            lo_y, hi_y = np.minimum(segs[:, 1], segs[:, 3]), np.maximum(segs[:, 1], segs[:, 3])
            segs = segs[(segs[:, 4] < z0) & (lo_x - x0 < far) & (x0 - hi_x < far)
                        & (lo_y - y0 < far) & (y0 - hi_y < far)]
        if not len(segs):
            return out
        horiz = np.hypot(d[:, 0], d[:, 1])
        ux, uy, rise = d[:, 0] / horiz, d[:, 1] / horiz, d[:, 2] / horiz
        ax, ay = segs[:, 0] - x0, segs[:, 1] - y0
        sx, sy = segs[:, 2] - segs[:, 0], segs[:, 3] - segs[:, 1]
        den = ux[:, None] * sy - uy[:, None] * sx
        den[np.abs(den) < 1e-12] = np.nan
        dist = (ax * sy - ay * sx) / den
        along = (ax * uy[:, None] - ay * ux[:, None]) / den
        z = z0 + dist * rise[:, None]
        hit = (dist > 0.02) & (along >= 0) & (along <= 1) & (z >= segs[:, 4]) & (z <= segs[:, 5])
        dist = np.where(hit, dist, np.inf)
        return dist.min(axis=1)

    def first_wall(self, at: tuple[float, float, float], d: tuple[float, float],
                   far: float = 200.0) -> tuple[float, float]:
        """Straight out, level, from `at` along the plan direction `d`: the distance to the first
        wall met and the height of the solid it belongs to; (inf, 0) if none within `far`."""
        x0, y0, z0 = at
        segs = self.segs
        if not len(segs):
            return math.inf, 0.0
        lo_x, hi_x = np.minimum(segs[:, 0], segs[:, 2]), np.maximum(segs[:, 0], segs[:, 2])
        lo_y, hi_y = np.minimum(segs[:, 1], segs[:, 3]), np.maximum(segs[:, 1], segs[:, 3])
        segs = segs[(segs[:, 4] <= z0) & (segs[:, 5] >= z0) & (lo_x - x0 < far)
                    & (x0 - hi_x < far) & (lo_y - y0 < far) & (y0 - hi_y < far)]
        if not len(segs):
            return math.inf, 0.0
        ax, ay = segs[:, 0] - x0, segs[:, 1] - y0
        sx, sy = segs[:, 2] - segs[:, 0], segs[:, 3] - segs[:, 1]
        den = d[0] * sy - d[1] * sx
        with np.errstate(divide="ignore", invalid="ignore"):
            dist = (ax * sy - ay * sx) / den
            along = (ax * d[1] - ay * d[0]) / den
        ok = (np.abs(den) > 1e-12) & (dist > 0.02) & (along >= 0) & (along <= 1) & (dist < far)
        if not ok.any():
            return math.inf, 0.0
        i = int(np.argmin(np.where(ok, dist, np.inf)))
        return float(dist[i]), float(segs[i, 5])

    def _up_seen(self, x: float, y: float, z: float) -> np.ndarray:
        """Share of each patch a level surface sees, from the patch centres. Rooms side by side
        look down at the same street, so the first point found in a cell of GROUND_CELL_M stands
        for the cell (its own point, so it is always on the street or roof it landed on)."""
        key = (round(x / GROUND_CELL_M), round(y / GROUND_CELL_M), round(z))
        hit = self._up.get(key)
        if hit is None:
            hit = np.ones(146)
            hit[1:] = 1.0 - self._blocked(x, y, z + 0.05, _CENTRES, 200.0)
            self._up[key] = hit
        return hit

    def ground_view(self, at: tuple[float, float, float], normal: tuple[float, float]
                    ) -> tuple[np.ndarray, float]:
        """What a window sees below the horizon, from a few falling directions weighted by how much
        light each sends through a vertical window. Returns, per sky patch, the share of that view
        that is ground or roof lit by the patch, and the share that is a wall instead."""
        x0, y0, z0 = at
        nx, ny = normal
        dirs = np.array([(c_ * (nx * ca - ny * sa), c_ * (nx * sa + ny * ca), -s_)
                         for (c_, s_), (ca, sa) in _DOWN])
        walls = self._falling_hit(x0, y0, z0, dirs)
        tan = _DOWN_TAN
        hx, hy = dirs[:, 0] / _DOWN_COS, dirs[:, 1] / _DOWN_COS
        reach, z_land = z0 / tan, np.zeros(len(dirs))
        # A lower roof can come first: only solids under the view's footprint are asked.
        if self.tree is not None:
            far = reach.max()
            near = self.tree.query(shapely.box(x0 - far, y0 - far, x0 + far, y0 + far))
            for j in near:
                plan, _b, top = self.solids[int(j)]
                if not 0.0 < top < z0:
                    continue
                r = (z0 - top) / tan
                on = (r < reach) & shapely.contains_xy(plan, x0 + hx * r, y0 + hy * r)
                reach, z_land = np.where(on, r, reach), np.where(on, top, z_land)
        seen = np.zeros(146)
        wall = 0.0
        for i in range(len(dirs)):
            w = _DOWN_W[i]
            if walls[i] < reach[i]:
                wall += w
                continue
            seen += w * self._up_seen(x0 + hx[i] * reach[i], y0 + hy[i] * reach[i], z_land[i])
        return seen, wall

    def mask_up(self, at: tuple[float, float, float], reach: float = 200.0) -> np.ndarray:
        """Share of each sky patch a point on a roof can see: every direction counts."""
        x0, y0, z0 = at
        seen = 1.0 - self._blocked(x0, y0, z0, _DIRS, reach)
        out = np.ones(146)
        counts = np.bincount(_OWNER, minlength=146)
        out[1:] = np.bincount(_OWNER, weights=seen, minlength=146)[1:] / counts[1:]
        return out


# Falling directions for ground_view: depression below the horizon and turn from the window's
# normal, each weighted by cos^2(depression) x cos(turn), the light a vertical window gets from it.
_DOWN = [((math.cos(math.radians(e)), math.sin(math.radians(e))),
          (math.cos(math.radians(a)), math.sin(math.radians(a))))
         for e in (10.0, 30.0, 60.0) for a in (-45.0, 0.0, 45.0)]
_DOWN_W = np.array([c * c * ca for (c, _s), (ca, _sa) in _DOWN])
_DOWN_W = _DOWN_W / _DOWN_W.sum()
_DOWN_COS = np.array([c for (c, _s), _a in _DOWN])
_DOWN_TAN = np.array([s_ / c for (c, s_), _a in _DOWN])
GROUND_CELL_M = 8.0


def sky_mask(
    at: tuple[float, float, float], normal: tuple[float, float], solids: list
) -> np.ndarray:
    """One-off version of SkyScene.mask, for checks and tests."""
    return SkyScene(solids).mask(at, normal)


def room_sensors(a, d, n, s0: float, z0: float) -> np.ndarray:
    """The floor grid of a room behind wall point a + d*s0 whose outward normal is n."""
    w, dp, t = ROOM["width_m"], ROOM["depth_m"], ROOM["wall_m"]
    g = ROOM["grid_m"]
    xs = np.arange(g / 2, w, g)
    qs = np.arange(g / 2, dp, g)
    out = []
    for q in qs:
        for s in xs:
            out.append(
                (
                    a[0] + d[0] * (s0 + s) - n[0] * (t + q),
                    a[1] + d[1] * (s0 + s) - n[1] * (t + q),
                    z0 + ROOM["workplane_m"],
                )
            )
    return np.array(out)


_files: dict = {}


def _stored(path, make):
    """A value made from a stored file, made again if the file changes. Nothing is read on import,
    so a missing file fails the study that needs it, not the whole app."""
    st = path.stat()
    stamp = (st.st_mtime_ns, st.st_size)
    hit = _files.get((path, make))
    if hit is None or hit[0] != stamp:
        hit = (stamp, make(path))
        _files[(path, make)] = hit
    return hit[1]


def file_sha(path) -> str:
    """Checksum of a stored file, kept until the file changes. A missing file reads as missing."""
    try:
        return _stored(path, _sha_of)
    except FileNotFoundError:
        return "missing"


def _sha_of(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_tables(path) -> dict:
    data = np.load(path)
    return {k: data[k] for k in data.files}


def _read_occupied_sky(path) -> np.ndarray:
    return np.load(path)["sky"][:, OCCUPIED_IDX]


def _read_sky(path) -> np.ndarray:
    return np.load(path)["sky"]


def load_sky() -> np.ndarray:
    """The year's sky in visible light, patches x occupied hours."""
    return _stored(SKY_PATH, _read_occupied_sky)


def table_for(
    normal: tuple[float, float], layout: str = DEFAULT_LAYOUT, wwr: float = DEFAULT_WWR,
    part: str = "",
) -> np.ndarray:
    """The stored room table nearest to this facing, for this window layout and ratio: sensors x
    146. Between two calculated ratios the tables are blended in proportion: light through a window
    grows close to in step with its area, and eval E12b measures what that blend costs.
    `part="/ground"` gives the share of it that arrives by way of the open ground."""
    tables = _stored(tables_path(layout), _read_tables)
    az = math.degrees(math.atan2(normal[0], normal[1])) % 360
    n = ROOM["facings"]
    f = f"f{round(az / (360 / n)) % n}"
    lo, hi, t = bracket(layout, wwr)
    a = tables[f"{level_key(lo)}/{f}{part}"].astype(np.float32)
    if t <= 0.0:
        return a
    return np.float32(1.0 - t) * a + np.float32(t) * tables[f"{level_key(hi)}/{f}{part}"].astype(
        np.float32)


def ground_for(
    normal: tuple[float, float], layout: str = DEFAULT_LAYOUT, wwr: float = DEFAULT_WWR
) -> np.ndarray:
    """The part of table_for's light that arrives off the open ground: the table traced with grey
    ground less the same table traced with black ground."""
    return table_for(normal, layout, wwr, "/ground")


def _occupied() -> np.ndarray:
    """Hours of the year counted by LM-83: 8:00 to 18:00, every day. Row 0 is 00:00 to 01:00."""
    hours = np.arange(8760) % 24
    return (hours >= 8) & (hours < 18)


OCCUPIED = _occupied()
OCCUPIED_IDX = np.flatnonzero(OCCUPIED)


class Outside:
    """The year's sky, ready for many rooms: light on level ground each hour, and the brightness of
    open ground it gives."""

    def __init__(self, sky: np.ndarray):
        v, omega = patch_vectors()
        self.sky = sky
        self.level = (omega[1:] * v[1:, 2]).astype(sky.dtype) @ sky[1:]
        self.ground = GROUND_REFLECT * self.level / math.pi
        self.vec, self.omega = v, omega
        self._on_wall: dict = {}

    def wall(self, normal: tuple[float, float], mask: np.ndarray) -> np.ndarray:
        """Brightness each hour of the neighbours' walls a window looks at: a wall facing back at
        the window, lit by the sky it sees and by the street. The street is taken to be even, so
        the opposite wall sees as much of the sky as the window does."""
        v, omega = self.vec, self.omega
        out_ = np.clip(v[1:, 0] * normal[0] + v[1:, 1] * normal[1], 0.0, None)
        back = np.clip(-(v[1:, 0] * normal[0] + v[1:, 1] * normal[1]), 0.0, None)
        open_ = (mask[1:] * omega[1:] * out_).sum() / (omega[1:] * out_).sum()
        key = (round(normal[0], 4), round(normal[1], 4))
        on_wall = self._on_wall.get(key)
        if on_wall is None:
            on_wall = ((omega[1:] * back).astype(self.sky.dtype) @ self.sky[1:]
                       + GROUND_REFLECT * self.level / 2.0)
            self._on_wall[key] = on_wall
        return np.float32(OUTSIDE_REFLECT / math.pi * open_) * on_wall


def annual_lux(
    table: np.ndarray, mask: np.ndarray, sky: np.ndarray, normal: tuple[float, float],
    ground: np.ndarray | None = None, view: tuple[np.ndarray, float] | None = None,
    outside: Outside | None = None,
) -> np.ndarray:
    """Illuminance in lux, sensors x the hours given in `sky`.

    `table` is the room's light from each patch, `ground` the part of it that arrives off the open
    ground, and `view` what the window sees below the horizon (SkyScene.ground_view). A masked
    patch still sends light: the neighbour's wall that blocks it reflects. Without `view` the
    ground is open; without `ground` the whole table is taken as direct. A mask of all zeros is no
    outlook at all: no window, so no light."""
    if mask.max() == 0.0:
        return np.zeros((table.shape[0], sky.shape[1]))
    out = outside or Outside(sky)
    wall = out.wall(normal, mask)
    m = mask.astype(table.dtype)
    wall = wall.astype(table.dtype)
    if ground is None:
        lux = (table * m) @ sky + np.outer((table * (1 - m)).sum(axis=1), wall)
        return 179.0 * lux
    seen, walls = view if view is not None else (np.ones(146), 0.0)
    direct = table - ground
    n = len(table)
    # One product with the sky for both: what the room sees directly plus what the street, lit by
    # the patches it sees, reflects; and the light off the open ground, for where the window looks
    # down at a wall instead and that wall's brightness takes open ground's place.
    both = np.vstack([direct * m + ground * seen.astype(table.dtype), ground]) @ sky
    ratio = np.divide(wall, out.ground, out=np.zeros_like(wall), where=out.ground > 0)
    lux = both[:n]
    lux += np.outer((direct * (1 - m)).sum(axis=1), wall)
    lux += both[n:] * (np.float32(walls) * ratio)[None, :]
    return 179.0 * lux


def point_shares(lux: np.ndarray) -> np.ndarray:
    """For each point, the share of occupied hours with at least 300 lux (daylight autonomy)."""
    return (lux >= LUX).mean(axis=1)


# EN 17037 daylight provision through vertical openings: a target illuminance over half the
# reference plane and a minimum over 95% of it, each for at least half of the daylight hours.
EN_LEVELS = (("minimum", 300.0, 100.0), ("medium", 500.0, 300.0), ("high", 750.0, 500.0))


def _read_union_sky(path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The year's sky for the hours either standard counts: LM-83's 8:00 to 18:00 and EN 17037's
    daylight hours (the sky not dark). Returns the sky and where each standard's hours sit in it."""
    full = np.load(path)["sky"]
    day = full[1:].sum(axis=0) > 0
    hours = np.flatnonzero(OCCUPIED | day)
    pos = {h: i for i, h in enumerate(hours)}
    return (full[:, hours], np.array([pos[h] for h in OCCUPIED_IDX]),
            np.array([pos[h] for h in np.flatnonzero(day)]))


def load_union_sky() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return _stored(SKY_PATH, _read_union_sky)


def en17037(lux_day: np.ndarray) -> tuple[int, float]:
    """The EN 17037 level a room reaches (0 none, 1 minimum, 2 medium, 3 high) and the share of
    its floor reaching 300 lux for half of the daylight hours."""
    level = 0
    for k, (target, least, ) in enumerate((t, m) for _, t, m in EN_LEVELS):
        over_t = ((lux_day >= target).mean(axis=1) >= 0.5).mean()
        over_m = ((lux_day >= least).mean(axis=1) >= 0.5).mean()
        if over_t >= 0.5 and over_m >= 0.95:
            level = k + 1
    return level, float(((lux_day >= 300.0).mean(axis=1) >= 0.5).mean())


def sda(lux: np.ndarray) -> float:
    """Share of the room's points that reach 300 lux for at least half of the occupied hours."""
    return sda_of(point_shares(lux))


def sda_of(shares: np.ndarray) -> float:
    return float((shares >= TIME_SHARE).mean())


def load_solar_sky() -> np.ndarray:
    """The year's sky in solar watts per square metre and steradian, patches x 8760."""
    return _stored(SOLAR_SKY_PATH, _read_sky)


def patch_vectors() -> tuple[np.ndarray, np.ndarray]:
    """Centre direction and solid angle of each patch, with the ground first (unused there)."""
    v = np.zeros((146, 3))
    omega = np.zeros(146)
    k = 1
    for b, n in enumerate(BANDS):
        lo, hi = math.radians(b * 12), math.radians((b + 1) * 12)
        area = 2 * math.pi * (math.sin(hi) - math.sin(lo)) / n
        mid = (lo + hi) / 2
        for i in range(n):
            a = math.radians(i * 360.0 / n)
            v[k] = (math.sin(a) * math.cos(mid), math.cos(a) * math.cos(mid), math.sin(mid))
            omega[k] = area
            k += 1
    v[k] = (0, 0, 1)
    omega[k] = 2 * math.pi * (1 - math.sin(math.radians(84)))
    return v, omega


_CENTRES = patch_vectors()[0][1:]


def window_sun(
    masks: np.ndarray,
    normals,
    tops: np.ndarray,
    sky: np.ndarray,
    vec,
    areas: dict,
    ground_reflect: float = 0.2,
    roof_masks: np.ndarray | None = None,
    env: dict | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Solar watts through each room's window and absorbed by its opaque skin, rooms x 8760.

    Sky light on a vertical window is each visible patch's brightness x solid angle x cosine.
    Ground light is half the ground's reflected light. Masks are rooms x 146; a row of zeros is no
    outlook, so no sun. Without roof masks a roof sees the whole sky.
    """
    from .energy import ENVELOPE

    # Values may be per room (arrays), from each room's facade and windows (envelope.py).
    e = {**ENVELOPE, **(env or {})}

    def col(x):
        return np.asarray(x, dtype=float).reshape(-1, 1) if np.ndim(x) else x

    v, omega = vec
    ghi = (sky[1:] * (omega[1:] * v[1:, 2])[:, None]).sum(axis=0)
    ground = ground_reflect * ghi / 2.0  # on a vertical surface
    n = np.array([(x, y, 0.0) for x, y in normals])
    cos = np.clip(n @ v.T, 0.0, None)
    cos[:, 0] = 0.0
    outlook = masks.max(axis=1) > 0.0
    on_wall = (((masks * cos * omega) @ sky) + ground) * outlook[:, None]
    glass = (col(e["g_window"]) * col(e["frame_factor"]) * e["incidence_factor"]
             * areas["window_m2"][:, None])
    win = glass * on_wall
    u_wall = np.asarray(e["u_wall"])
    wall_abs = (u_wall * areas["wall_m2"] * e["solar_absorb"] * e["surface_resist"])[:, None]
    wall_abs = wall_abs * on_wall
    on_roof = ghi if roof_masks is None else (roof_masks * v[:, 2] * omega) @ sky
    roof_abs = (e["u_roof"] * areas["roof_m2"] * e["solar_absorb"] * e["surface_resist"])[
        :, None
    ] * on_roof
    return win, wall_abs + roof_abs
