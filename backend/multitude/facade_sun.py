"""Direct sun hours on the facades of a design option, with context.

Method: sample points along every exterior wall of each elevation band (every SPACING_M along
the wall, at the band's mid-height, 0.1 m outside the wall). A point is lit at a time step when
  1. the sun is above the horizon and in front of the wall (angle to the wall's outward normal
     under 90 degrees), and
  2. no building rises above the point in the sun's direction. At height z that is the
     ground-shadow test with every blocker's height reduced by z (blockers lower than z are
     ignored). The option's own masses count too: the point sits 0.1 m outside its wall and the
     sun is in front of that wall, so its own block can only shade it where the block really
     does (an inside corner of an L, for example).
Clear sky, flat ground, flat roofs, no reflections. This is geometric sun access on the wall, not
radiation, daylight or overheating.
"""

from __future__ import annotations

import math
from datetime import date

import numpy as np
import shapely
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient

from .contracts import DesignOption
from .geometry import facing_of, polygons, to_polygon
from .solar import STEP_MIN, day_steps, sun_hours_masked

SPACING_M = 3.0
OFFSET_M = 0.1


def facade_points(option: DesignOption) -> list[dict]:
    """Sample points on exterior walls: x, y, z, outward normal, facing, owning mass index."""
    masses = [(to_polygon(m.footprint), m.base_m, m.base_m + m.height_m) for m in option.masses]
    zs = sorted({z for _, b, t in masses for z in (b, t)})
    out = []
    for z0, z1 in zip(zs[:-1], zs[1:], strict=True):
        present = [i for i, (_, b, t) in enumerate(masses) if b <= z0 + 1e-9 and t >= z1 - 1e-9]
        if not present:
            continue
        union = shapely.union_all([masses[i][0] for i in present])
        zmid = (z0 + z1) / 2
        for poly in polygons(union):
            p = orient(poly, 1.0)
            for ring in (p.exterior, *p.interiors):
                c = list(ring.coords)
                for a, b in zip(c[:-1], c[1:], strict=True):
                    L = math.dist(a, b)
                    if L < 0.5:
                        continue
                    dx, dy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
                    nx, ny = dy, -dx  # outward for CCW exterior and CW holes
                    n = max(1, round(L / SPACING_M))
                    for k in range(n):
                        t = (k + 0.5) / n
                        out.append({"x": a[0] + dx * L * t + nx * OFFSET_M,
                                    "y": a[1] + dy * L * t + ny * OFFSET_M,
                                    "z": zmid, "nx": nx, "ny": ny,
                                    "facing": facing_of(b[0] - a[0], b[1] - a[1]),
                                    "length": L / n, "dz": z1 - z0})
    return out


def facade_sun(option: DesignOption, context: list[tuple[Polygon, float | None]], lat: float,
               lon: float, days: dict[str, date]) -> dict:
    """Mean direct sun hours per facing for each day, area-weighted over the wall samples."""
    pts = facade_points(option)
    # Solids as (plan, top, bottom). Seen from height z, each is a prism from max(0, bottom - z)
    # to top - z; anything wholly below z cannot shade the point.
    masses = [(to_polygon(m.footprint), m.base_m + m.height_m, m.base_m) for m in option.masses]
    known = [(p, h, 0.0) for p, h in context if h is not None]
    result: dict = {"spacing_m": SPACING_M, "points": len(pts), "days": {}}
    if not pts:
        return result
    by_z: dict[float, list[int]] = {}
    for i, p in enumerate(pts):
        by_z.setdefault(round(p["z"], 3), []).append(i)
    for key, day in days.items():
        steps = day_steps(day, lat, lon)
        hours = np.zeros(len(pts))
        for z, idx in by_z.items():
            blockers = [(p, t - z, max(0.0, b - z)) for p, t, b in known + masses if t > z]
            xy = np.array([[pts[i]["x"], pts[i]["y"]] for i in idx])
            normals = np.array([[pts[i]["nx"], pts[i]["ny"]] for i in idx])
            hours[idx] = sun_hours_masked(xy, normals, blockers, steps)
        weights = np.array([p["length"] * p["dz"] for p in pts])
        per = {}
        for f in "NESW":
            m = np.array([p["facing"] == f for p in pts])
            per[f] = float((hours[m] * weights[m]).sum() / weights[m].sum()) if m.any() else None
        result["days"][key] = {"date": day.isoformat(), "mean_h_by_facing": per,
                               "step_min": STEP_MIN}
    return result
