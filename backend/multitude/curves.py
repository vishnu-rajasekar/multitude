"""Curves as objects, as in Rhino (v1.0.1).

A curve is drawn on the construction plane (Line, Polyline, Rectangle, Circle), stays in the model,
and can be moved, copied, rotated, scaled, mirrored and deleted like a mass. ExtrudeCrv turns a
closed curve into a mass; like Rhino it keeps the curve unless DeleteInput is chosen.

Masses here are still plans pushed straight up, so ExtrudeCrv takes a closed curve lying flat on a
horizontal plane. A curve drawn on a vertical plane is kept, but extruding it needs solids, which
come in the next step of v1.0.1; until then it is refused with that reason.

Heights in edits are storeys (as for masses), so a curve moved up moves by whole storeys.
"""

from __future__ import annotations

import math

from shapely.geometry import Polygon

from .contracts import Curve, Edit, Mass
from .geometry import to_rings

CURVES_VERSION = "curves/0.1.0"
FLAT_TOL = 1e-6


class CurveError(ValueError):
    pass


def make(e: Edit) -> Curve:
    """The curve a "curve" edit draws."""
    p = e.params
    pts = [(float(x), float(y), float(z)) for x, y, z in p.get("points", [])]
    closed = bool(p.get("closed", False))
    if closed and len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    if len(pts) < 2 or (closed and len(pts) < 3):
        raise CurveError("a curve needs two points, or three to be closed")
    if all(math.dist(pts[0], q) < 1e-9 for q in pts[1:]):
        raise CurveError("all the points of the curve are in the same place")
    circle = p.get("circle")
    return Curve(id=str(p.get("curve_id") or e.id), points=pts, closed=closed,
                 circle=tuple(float(v) for v in circle) if circle else None)


def _map(c: Curve, f, keeps_circle: bool) -> Curve:
    pts = [f(x, y, z) for x, y, z in c.points]
    circle = None
    if c.circle and keeps_circle:
        cx, cy, cz = f(c.circle[0], c.circle[1], c.circle[2])
        circle = (cx, cy, cz, c.circle[3])
    return c.model_copy(update={"points": [tuple(round(v, 9) for v in q) for q in pts],
                                "circle": circle})


def move(c: Curve, dx: float, dy: float, dz: float) -> Curve:
    return _map(c, lambda x, y, z: (x + dx, y + dy, z + dz), True)


def rotate(c: Curve, deg: float, origin: tuple[float, float] | None) -> Curve:
    ox, oy = origin or centre(c)
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    return _map(c, lambda x, y, z: (ox + (x - ox) * ca - (y - oy) * sa,
                                    oy + (x - ox) * sa + (y - oy) * ca, z), True)


def scale(c: Curve, fu: float, fv: float, deg: float, origin: tuple[float, float] | None
          ) -> Curve:
    """Scale in plan along axes turned `deg` from x and y, about `origin` (default: centre)."""
    ox, oy = origin or centre(c)
    a = math.radians(deg)
    ux, uy, vx, vy = math.cos(a), math.sin(a), -math.sin(a), math.cos(a)

    def f(x, y, z):
        u = (x - ox) * ux + (y - oy) * uy
        v = (x - ox) * vx + (y - oy) * vy
        u, v = u * fu, v * fv
        return ox + u * ux + v * vx, oy + u * uy + v * vy, z

    out = _map(c, f, abs(fu - fv) < 1e-12)
    if out.circle:
        out = out.model_copy(update={"circle": (*out.circle[:3], c.circle[3] * fu)})
    return out


def mirror(c: Curve, ax: float, ay: float, bx: float, by: float) -> Curve:
    L = math.hypot(bx - ax, by - ay)
    ux, uy = (bx - ax) / L, (by - ay) / L

    def f(x, y, z):
        px, py = x - ax, y - ay
        d = px * ux + py * uy
        return ax + 2 * d * ux - px, ay + 2 * d * uy - py, z

    out = _map(c, f, True)
    return out.model_copy(update={"points": list(reversed(out.points))}) if c.closed else out


def centre(c: Curve) -> tuple[float, float]:
    if c.circle:
        return c.circle[0], c.circle[1]
    xs = [q[0] for q in c.points]
    ys = [q[1] for q in c.points]
    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2


def extrude(c: Curve, floors: int, ftf: float, mass_id: str) -> Mass:
    """ExtrudeCrv: a closed curve lying flat, pushed up by whole storeys, as a mass."""
    if not c.closed:
        raise CurveError(f"{c.id} is open: an open curve would make a surface, and Multitude "
                         "models solids only")
    z0 = c.points[0][2]
    if any(abs(q[2] - z0) > FLAT_TOL for q in c.points):
        raise CurveError(f"{c.id} does not lie flat on a horizontal plane; extruding it needs "
                         "solids, which come in the next step")
    if z0 < -FLAT_TOL:
        raise CurveError(f"{c.id} is below the ground")
    if floors < 1:
        raise CurveError("the extrusion needs at least one storey")
    poly = Polygon([(x, y) for x, y, _ in c.points])
    if not poly.is_valid or poly.area < 1.0:
        raise CurveError(f"{c.id} crosses itself or encloses less than 1 m2")
    return Mass(id=mass_id, role="manual", footprint=to_rings(poly), base_m=round(max(0.0, z0), 6),
                floors=floors, height_m=round(floors * ftf, 6), created_by="extrude")
