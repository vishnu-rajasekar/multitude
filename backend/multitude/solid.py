"""Solids that are not plans pushed straight up (v1.0.1, decision D24): sloped, twisted, bent.

The Manifold kernel (manifold3d, Apache-2.0) does the geometry: Booleans, warps, slices. A mass
that is still a straight extrusion is stored as before (footprint, base, height) and every exact
prism calculation keeps working. Any other shape is stored as a closed triangle mesh in
`Mass.solid`; then:

  footprint   the mass's outline seen from above (its plan projection), so the lot check and the
              Top view see everything that overhangs
  base_m      lowest point; height_m: highest minus lowest point
  floors      storeys of the brief's floor height that fit, at least one; storey height is
              height_m / floors, as for straight masses
  plates      the floor plate of each storey is the slice through the solid at mid-storey
              (declared convention: a sloped wall is measured at half the storey's height)

Curved faces (twist, bend) are made of flat pieces about a metre across, so volumes of curved
solids are a little off (about 0.3% on a 45 degree twist); slices through the pieces are exact.
After every change a result that is a straight extrusion again is stored as one.
"""

from __future__ import annotations

import math
from collections.abc import Callable

import manifold3d as m3
import numpy as np
import shapely
from shapely.geometry import Polygon
from shapely.ops import unary_union

from .contracts import Mass, SolidMesh
from .geometry import polygons, to_polygon, to_rings

SOLID_VERSION = "solid/0.1.0"
TOL = 1e-6
PIECE_M = 1.0  # curved faces are cut into pieces about this long before a warp
MIN_VOLUME_M3 = 1.0


class SolidError(ValueError):
    pass


# ------------------------------------------------------------------ conversions


def _cross_section(poly: Polygon) -> m3.CrossSection:
    rings = [list(poly.exterior.coords)[:-1]] + [list(r.coords)[:-1] for r in poly.interiors]
    return m3.CrossSection(rings, m3.FillRule.EvenOdd)


def of_mass(m: Mass) -> m3.Manifold:
    """The mass as a Manifold solid."""
    if m.solid is not None:
        verts = np.asarray(m.solid.vertices, dtype=np.float32)
        tris = np.asarray(m.solid.triangles, dtype=np.uint32)
        out = m3.Manifold(m3.Mesh(vert_properties=verts, tri_verts=tris))
        if out.status() != m3.Error.NoError:
            raise SolidError(f"{m.id}: its stored solid is not closed ({out.status()})")
        return out
    parts = [_cross_section(p) for p in polygons(to_polygon(m.footprint))]
    if not parts or m.height_m <= 0:
        return m3.Manifold()
    cs = parts[0]
    for c in parts[1:]:
        cs = cs + c
    return m3.Manifold.extrude(cs, m.height_m).translate((0.0, 0.0, m.base_m))


def plan_of(s: m3.Manifold) -> Polygon:
    """The plan projection (outline seen from above)."""
    polys = [Polygon(p) for p in s.project().to_polygons() if len(p) >= 3]
    return _even_odd(polys)


def slice_at(s: m3.Manifold, z: float) -> Polygon:
    polys = [Polygon(p) for p in s.slice(z).to_polygons() if len(p) >= 3]
    return _even_odd(polys)


def _even_odd(polys: list[Polygon]) -> Polygon:
    """Rings from Manifold are outlines and holes in any order: inside is where an odd number of
    rings overlap."""
    out = Polygon()
    for p in polys:
        p = p if p.is_valid else p.buffer(0)
        out = out.symmetric_difference(p)
    return unary_union(polygons(out)) if not out.is_empty else Polygon()


def _is_prism(s: m3.Manifold, z0: float, z1: float, plan: Polygon) -> bool:
    """Is the solid its plan outline pushed straight up? Every horizontal slice lies inside the
    outline seen from above, so the volume can equal outline area times height only if every slice
    is the whole outline. (Points partway up an upright wall, left by a warp, do not matter.)"""
    return abs(s.volume() - plan.area * (z1 - z0)) < 1e-4 * max(1.0, s.volume())


def to_mass(s: m3.Manifold, like: Mass, ftf: float, mid: str | None = None) -> Mass:
    """A Manifold solid back as a mass: a straight extrusion when it is one, else a mesh."""
    if s.is_empty() or s.volume() < MIN_VOLUME_M3:
        raise SolidError(f"{mid or like.id}: nothing is left of it")
    lo, hi = s.bounding_box()[2], s.bounding_box()[5]
    height = hi - lo
    floors = max(1, round(height / ftf))
    plan = plan_of(s)
    base = {"id": mid or like.id, "role": like.role, "base_m": round(lo, 6),
            "floors": floors, "locked": False, "created_by": like.created_by}
    if _is_prism(s, lo, hi, plan) and abs(height - floors * ftf) < 1e-6:
        return Mass(footprint=to_rings(plan), height_m=round(floors * ftf, 6), solid=None, **base)
    mesh = s.to_mesh()
    verts = [tuple(round(float(v), 6) for v in row[:3]) for row in np.asarray(mesh.vert_properties)]
    tris = [tuple(int(i) for i in t) for t in np.asarray(mesh.tri_verts)]
    return Mass(footprint=to_rings(plan), height_m=round(height, 6),
                solid=SolidMesh(vertices=verts, triangles=tris), **base)


def pieces(s: m3.Manifold) -> list[m3.Manifold]:
    return [p for p in s.decompose() if p.volume() >= MIN_VOLUME_M3]


# ------------------------------------------------------------------ measuring


def storey_plates(m: Mass) -> list[tuple[Polygon, float, float]]:
    """(floor plate, storey bottom, storey top) for each storey. Straight masses: the footprint.
    Solids: the slice at mid-storey."""
    if m.floors < 1:
        return []
    h = m.height_m / m.floors
    if m.solid is None:
        p = to_polygon(m.footprint)
        return [(p, m.base_m + k * h, m.base_m + (k + 1) * h) for k in range(m.floors)]
    s = of_mass(m)
    out = []
    for k in range(m.floors):
        z0 = m.base_m + k * h
        out.append((slice_at(s, z0 + h / 2), z0, z0 + h))
    return out


def volume_outside(m: Mass, keep: m3.Manifold) -> float:
    """Volume of the mass outside a region (for the lot and envelope checks)."""
    return max(0.0, (of_mass(m) - keep).volume())


def region(tiers: list[tuple[Polygon, float, float]]) -> m3.Manifold:
    """A solid region from plans with a bottom and top each (envelope tiers, a lot prism)."""
    out = m3.Manifold()
    for plan, z0, z1 in tiers:
        for p in polygons(plan):
            if p.area <= TOL or z1 <= z0:
                continue
            out = out + m3.Manifold.extrude(_cross_section(p), z1 - z0).translate((0.0, 0.0, z0))
    return out


# ------------------------------------------------------------------ changing


def transform(m: Mass, f: Callable[[np.ndarray], np.ndarray], ftf: float) -> Mass:
    """A rigid or affine change of a solid mass's points (move, rotate, scale, mirror)."""
    s = of_mass(m)
    mesh = s.to_mesh()
    v = np.asarray(mesh.vert_properties, dtype=np.float64)[:, :3]
    nv = f(v)
    tris = np.asarray(mesh.tri_verts)
    if _flips(f):
        tris = tris[:, ::-1]
    out = m3.Manifold(m3.Mesh(vert_properties=nv.astype(np.float32),
                              tri_verts=tris.astype(np.uint32)))
    return to_mass(out, m, ftf)


def _flips(f: Callable[[np.ndarray], np.ndarray]) -> bool:
    """Does the change turn solids inside out (a mirror)? The sign of its linear part."""
    e = f(np.array([[0.0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]]))
    return float(np.linalg.det(e[1:] - e[0])) < 0


def warp(m: Mass, F: Callable[[np.ndarray], np.ndarray], ftf: float,
         piece: float = PIECE_M) -> Mass:
    """A deformation (twist, bend, taper, shear): faces are cut into pieces first so they can
    curve, then flat areas are merged again."""
    key = (_mass_key(m), getattr(F, "key", None), piece, ftf)
    if key[1] is not None and key in _WARPS:
        return _WARPS[key].model_copy(update={"id": m.id, "role": m.role,
                                              "created_by": m.created_by})
    out = _warp(m, F, ftf, piece)
    if key[1] is not None:
        if len(_WARPS) > 256:
            _WARPS.clear()
        _WARPS[key] = out
    return out


# Replays play every deformation again on each edit; the same mass and the same deformation give
# the same solid, so it is kept. The key is the mass's shape and the deformation's own parameters.
_WARPS: dict[tuple, Mass] = {}


def _mass_key(m: Mass) -> str:
    import hashlib
    import json
    return hashlib.sha256(json.dumps([m.footprint, m.base_m, m.height_m, m.floors,
                                      m.solid.model_dump() if m.solid else None]).encode()
                          ).hexdigest()


def _warp(m: Mass, F: Callable[[np.ndarray], np.ndarray], ftf: float, piece: float) -> Mass:
    if m.solid is None and _plan_only(F, m):
        return _warp_plan(m, F, piece)
    s = of_mass(m).refine_to_length(piece)
    out = s.warp_batch(lambda P: F(np.asarray(P, dtype=float)))
    if out.status() != m3.Error.NoError or out.is_empty():
        raise SolidError(f"{m.id}: the deformation folds the solid through itself")
    lo, hi = out.bounding_box()[2], out.bounding_box()[5]
    if _is_prism(out, lo, hi, plan_of(out)):
        return to_mass(out, m, ftf)  # judged before merging faces, which may shift points 2 mm
    return to_mass(out.simplify(0.002), m, ftf)


def _plan_only(F: Callable[[np.ndarray], np.ndarray], m: Mass) -> bool:
    """Does the deformation change only the plan, the same at every height (a bend, shear or taper
    lying flat)? Tried on points across the mass at its bottom and top."""
    x0, y0, x1, y1 = to_polygon(m.footprint).bounds
    z0, z1 = m.base_m, m.base_m + m.height_m
    xy = np.array([(x, y) for x in (x0, (x0 + x1) / 2, x1) for y in (y0, (y0 + y1) / 2, y1)])
    lo = F(np.c_[xy, np.full(len(xy), z0)])
    hi = F(np.c_[xy, np.full(len(xy), z1)])
    return bool(np.all(np.abs(lo[:, 2] - z0) < 1e-9) and np.all(np.abs(hi[:, 2] - z1) < 1e-9)
                and np.all(np.abs(lo[:, :2] - hi[:, :2]) < 1e-9))


def _warp_plan(m: Mass, F: Callable[[np.ndarray], np.ndarray], piece: float) -> Mass:
    """A plan-only deformation applied to the outline itself: its edges get points every `piece`
    metres so they can curve, and the mass stays a plan pushed straight up, measured exactly."""
    plan = shapely.segmentize(to_polygon(m.footprint), piece)
    z = m.base_m

    def ring(r):
        xy = np.asarray(r.coords, dtype=float)
        return [tuple(q) for q in F(np.c_[xy, np.full(len(xy), z)])[:, :2]]

    out = Polygon(ring(plan.exterior), [ring(h) for h in plan.interiors])
    if not out.is_valid or out.area < 1.0:
        raise SolidError(f"{m.id}: the deformation folds its plan through itself")
    return m.model_copy(update={"footprint": to_rings(out)})


def boolean(a: list[Mass], b: list[Mass], op: str) -> m3.Manifold:
    """Union of a, then with b: 'union', 'difference' or 'intersection'."""
    sa = m3.Manifold.batch_boolean([of_mass(x) for x in a], m3.OpType.Add) if a else m3.Manifold()
    sb = m3.Manifold.batch_boolean([of_mass(x) for x in b], m3.OpType.Add) if b else m3.Manifold()
    if op == "union":
        return sa + sb
    if op == "difference":
        return sa - sb
    return sa ^ sb


# ------------------------------------------------------------------ deformations, as in Rhino
# Each returns a function of an (n, 3) array of points, so Manifold warps every point at once.


def scalar(F: Callable[[np.ndarray], np.ndarray]) -> Callable[[float, float, float], tuple]:
    """One point at a time, for curves and small tests."""
    return lambda x, y, z: tuple(float(v) for v in F(np.array([[x, y, z]], dtype=float))[0])


def twist_fn(a: tuple, b: tuple, deg: float):
    """Rhino Twist: turn about the axis a-b, from nothing at a to `deg` at b, held beyond."""
    A, B = np.array(a, float), np.array(b, float)
    L = np.linalg.norm(B - A)
    if L < TOL:
        raise SolidError("the twist axis has no length")
    u = (B - A) / L
    th = math.radians(deg)

    def F(P):
        p = P - A
        s = p @ u
        ang = th * np.clip(s / L, 0.0, 1.0)
        along = np.outer(s, u)
        r = p - along
        c, sn = np.cos(ang)[:, None], np.sin(ang)[:, None]
        return r * c + np.cross(u, r) * sn + along + A

    return F


def taper_fn(a: tuple, b: tuple, f0: float, f1: float, flat_dir: tuple | None = None):
    """Rhino Taper: scale across the axis a-b, from f0 at a to f1 at b. With flat_dir, only along
    that direction (Rhino's Flat=Yes)."""
    A, B = np.array(a, float), np.array(b, float)
    L = np.linalg.norm(B - A)
    if L < TOL or f0 <= 0 or f1 <= 0:
        raise SolidError("the taper needs an axis and factors above zero")
    u = (B - A) / L
    d = None if flat_dir is None else np.array(flat_dir, float)
    if d is not None:
        d = d - u * (d @ u)
        if np.linalg.norm(d) < TOL:
            raise SolidError("the flat direction runs along the axis")
        d = d / np.linalg.norm(d)

    def F(P):
        p = P - A
        s = p @ u
        k = (f0 + (f1 - f0) * np.clip(s / L, 0.0, 1.0))[:, None]
        r = p - np.outer(s, u)
        if d is None:
            q = np.outer(s, u) + r * k
        else:
            q = np.outer(s, u) + r + np.outer(r @ d, d) * (k - 1)
        return q + A

    return F


def shear_fn(o: tuple, along: tuple, by: tuple, deg: float):
    """Rhino Shear: points slide along `along` in proportion to their distance from o in
    direction `by`; the angle is the tilt given to lines in `by`."""
    O = np.array(o, float)
    u, v = np.array(along, float), np.array(by, float)
    u, v = u / np.linalg.norm(u), v - u * (v @ u) / (u @ u)
    if np.linalg.norm(v) < TOL or abs(deg) >= 89:
        raise SolidError("the shear needs two different directions and an angle under 89")
    v = v / np.linalg.norm(v)
    k = math.tan(math.radians(deg))

    def F(P):
        return P + np.outer(k * ((P - O) @ v), u)

    return F


def bend_fn(a: tuple, b: tuple, toward: tuple, deg: float):
    """Rhino Bend, by angle: the spine a-b curves into an arc turning `deg` toward `toward`; past
    b the solid carries on straight along the arc's end; before a nothing moves."""
    A, B = np.array(a, float), np.array(b, float)
    L = np.linalg.norm(B - A)
    if L < TOL or abs(deg) < 1e-6:
        raise SolidError("the bend needs a spine and an angle")
    u = (B - A) / L
    d = np.array(toward, float)
    d = d - u * (d @ u)
    if np.linalg.norm(d) < TOL:
        raise SolidError("the bend direction runs along the spine")
    d = d / np.linalg.norm(d)
    th = math.radians(deg)
    R = L / th
    O = A + d * R

    def F(P):
        p = P - A
        s, t = p @ u, p @ d
        w = p - np.outer(s, u) - np.outer(t, d)
        phi = np.clip(s, 0.0, L) / R
        q = O + (R - t)[:, None] * (-np.outer(np.cos(phi), d) + np.outer(np.sin(phi), u)) + w
        past = np.maximum(s - L, 0.0)[:, None]
        q = q + past * (np.outer(np.sin(phi), d) + np.outer(np.cos(phi), u))
        return np.where((s <= 0)[:, None], P, q)

    return F


def is_solid(m: Mass) -> bool:
    return m.solid is not None


def outline_ok(p: Polygon) -> bool:
    return p.is_valid and not p.is_empty and shapely.area(p) > TOL
