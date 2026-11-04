"""Edits that need solids (v1.0.1): Rhino's deformations, Booleans on any shape, transforms of
sloped masses, and ExtrudeCrv from an upright curve.

Edits made before v1.0.1 never reach this module: they name no solid, carry no `exact` flag and
use no new kind, so they replay exactly as before (edits.apply_model_edit decides).

Kinds and params (lengths in metres, angles in degrees, points as [x, y, z]):
  twist      a, b (axis), angle
  taper      a, b (axis), f0, f1 (scale at a and at b), flat (optional direction)
  shear      origin, along (direction points slide), by (direction measured), angle
  bend       a, b (spine), toward (direction it curves to), angle
  union      targets joined into one (the first target's id)
  difference targets minus params.cutters, with exact=True (any shape, any height)
  split      targets cut by params.cutters into the parts outside and inside them
Transforms (move, copy, rotate, scale, mirror) of a solid mass move its mesh.
"""

from __future__ import annotations

import math

import numpy as np
from shapely.geometry import Polygon

from . import curves as curves_mod
from . import solid as S
from .contracts import Curve, Edit, Mass

SOLID_EDITS_VERSION = "solid-edits/0.1.0"
DEFORM = {"twist", "taper", "shear", "bend"}
BOOLEAN = {"union", "split"}


class SolidEditError(ValueError):
    pass


def _pt(p: dict, k: str) -> tuple[float, float, float]:
    v = p.get(k)
    if v is None or len(v) != 3:
        raise SolidEditError(f"{k} needs x, y, z")
    return (float(v[0]), float(v[1]), float(v[2]))


def deformation(e: Edit):
    """The point function of a deformation edit, tagged with what defines it (for solid.warp's
    store of results)."""
    p = e.params
    if e.kind == "twist":
        F = S.twist_fn(_pt(p, "a"), _pt(p, "b"), float(p["angle"]))
    elif e.kind == "taper":
        flat = _pt(p, "flat") if p.get("flat") else None
        F = S.taper_fn(_pt(p, "a"), _pt(p, "b"), float(p["f0"]), float(p["f1"]), flat)
    elif e.kind == "shear":
        F = S.shear_fn(_pt(p, "origin"), _pt(p, "along"), _pt(p, "by"), float(p["angle"]))
    else:
        F = S.bend_fn(_pt(p, "a"), _pt(p, "b"), _pt(p, "toward"), float(p["angle"]))
    F.key = (e.kind, repr(sorted(p.items())), S.SOLID_VERSION)
    return F


def _above_ground(m: Mass) -> Mass:
    if m.base_m < -1e-6:
        raise SolidEditError(f"{m.id} would go below the ground")
    return m


def deform(masses: list[Mass], curves: list[Curve], e: Edit, ftf: float
           ) -> tuple[list[Mass], list[Curve], str]:
    f = deformation(e)
    ids = set(e.targets)
    if not ids & ({m.id for m in masses} | {c.id for c in curves}):
        raise SolidEditError(f"its objects no longer exist ({', '.join(e.targets) or 'none'})")
    try:
        out = [_above_ground(S.warp(m, f, ftf)) if m.id in ids else m for m in masses]
    except S.SolidError as err:
        raise SolidEditError(str(err)) from None
    g = S.scalar(f)
    cs = [c.model_copy(update={"points": [tuple(round(v, 9) for v in g(*q)) for q in c.points],
                               "circle": None}) if c.id in ids else c for c in curves]
    what = {"twist": "Twisted", "taper": "Tapered", "shear": "Sheared", "bend": "Bent"}[e.kind]
    return out, cs, f"{what} {', '.join(t for t in e.targets if t in ids)}."


def _centre(m: Mass) -> tuple[float, float]:
    c = Polygon(m.footprint[0], m.footprint[1:]).centroid
    return c.x, c.y


def transform_fn(e: Edit, m: Mass, ftf: float):
    """The point function of a transform edit for one mass, in the same terms as edits.py uses
    for straight masses (plan rotations and scales about the given point or the centroid)."""
    p = e.params
    if e.kind in ("move", "copy"):
        dz = int(p.get("dstoreys", 0)) * ftf
        d = np.array([float(p.get("dx", 0)), float(p.get("dy", 0)), dz])
        return lambda v: v + d
    if e.kind == "rotate":
        ox, oy = (float(p["ox"]), float(p["oy"])) if "ox" in p else _centre(m)
        a = math.radians(float(p.get("angle", 0)))
        R = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
        o = np.array([ox, oy, 0.0])
        return lambda v: (v - o) @ R.T + o
    if e.kind == "scale":
        fu, fv = float(p.get("fu", 1)), float(p.get("fv", 1))
        if fu <= 0 or fv <= 0:
            raise SolidEditError("scale factors must be above zero")
        ox, oy = (float(p["ox"]), float(p["oy"])) if "ox" in p else _centre(m)
        a = math.radians(float(p.get("angle", 0)))
        R = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
        M = R @ np.diag([fu, fv, 1.0]) @ R.T
        o = np.array([ox, oy, 0.0])
        return lambda v: (v - o) @ M.T + o
    ax, ay, bx, by = (float(p[k]) for k in ("ax", "ay", "bx", "by"))
    L = math.hypot(bx - ax, by - ay)
    if L < 1e-9:
        raise SolidEditError("the mirror line has no length")
    ux, uy = (bx - ax) / L, (by - ay) / L
    M = np.array([[2 * ux * ux - 1, 2 * ux * uy, 0], [2 * ux * uy, 2 * uy * uy - 1, 0], [0, 0, 1]])
    o = np.array([ax, ay, 0.0])
    return lambda v: (v - o) @ M.T + o


def transform(m: Mass, e: Edit, ftf: float) -> Mass:
    try:
        return _above_ground(S.transform(m, transform_fn(e, m, ftf), ftf))
    except S.SolidError as err:
        raise SolidEditError(str(err)) from None


def _named(pieces: list, like: Mass, ftf: float, first: str, more: str) -> list[Mass]:
    out = []
    for i, s in enumerate(sorted(pieces, key=lambda q: -q.volume())):
        out.append(_above_ground(S.to_mass(s, like, ftf, first if i == 0 else f"{more}{i}")))
    return out


def boolean(masses: list[Mass], e: Edit, ftf: float) -> tuple[list[Mass], str]:
    """union, split, and difference with exact=True: any shapes, any heights, as in Rhino."""
    by_id = {m.id: m for m in masses}
    ts = [by_id[t] for t in e.targets if t in by_id]
    cutters = [by_id[c] for c in e.params.get("cutters", []) if c in by_id]
    if not ts:
        raise SolidEditError(f"its masses no longer exist ({', '.join(e.targets) or 'none'})")
    used = {m.id for m in ts}
    try:
        if e.kind == "union":
            if len(ts) < 2:
                raise SolidEditError("BooleanUnion needs two or more masses")
            whole = S.boolean(ts, [], "union")
            parts = S.pieces(whole)
            if len(parts) != 1:
                raise SolidEditError("these masses do not touch, so they cannot join into one")
            keep = [m for m in masses if m.id not in used]
            new = S.to_mass(parts[0], ts[0], ftf)
            joined = ", ".join(m.id for m in ts)
            return [*keep, _above_ground(new)], f"Joined {joined} into {new.id}."
        if not cutters:
            raise SolidEditError("its cutting masses no longer exist")
        cut_ids = {c.id for c in cutters}
        keep = [m for m in masses if m.id not in used or m.id in cut_ids]
        made: list[Mass] = []
        for m in ts:
            if m.id in cut_ids:
                continue
            outside = S.pieces(S.boolean([m], cutters, "difference"))
            made += _named(outside, m, ftf, m.id, f"{m.id}.d") if outside else []
            if e.kind == "split":
                inside = S.pieces(S.boolean([m], cutters, "intersection"))
                made += _named(inside, m, ftf, f"{m.id}.i0", f"{m.id}.i") if inside else []
        if e.kind == "difference":
            keep = [m for m in keep if m.id not in cut_ids]  # Rhino deletes the cutters
        return [*keep, *made], (
            f"{'Split' if e.kind == 'split' else 'Cut'} {', '.join(m.id for m in ts)} "
            f"with {', '.join(sorted(cut_ids))}.")
    except S.SolidError as err:
        raise SolidEditError(str(err)) from None


def extrude_upright(c: Curve, distance: float, ftf: float, mass_id: str) -> Mass:
    """ExtrudeCrv on a closed flat curve that is not level: along its plane's normal."""
    import manifold3d as m3

    pts = np.array(c.points, dtype=float)
    o = pts[0]
    n = None
    for i in range(1, len(pts)):
        for j in range(i + 1, len(pts)):
            k = np.cross(pts[i] - o, pts[j] - o)
            if np.linalg.norm(k) > 1e-6:
                n = k / np.linalg.norm(k)
                break
        if n is not None:
            break
    if n is None or np.any(np.abs((pts - o) @ n) > 1e-6):
        raise SolidEditError(f"{c.id} does not lie on one plane")
    x = (pts[1] - o) / np.linalg.norm(pts[1] - o)
    y = np.cross(n, x)
    uv = [((p - o) @ x, (p - o) @ y) for p in pts]
    poly = Polygon(uv)
    if not poly.is_valid or poly.area < 1.0:
        raise SolidEditError(f"{c.id} crosses itself or encloses less than 1 m2")
    if abs(distance) < 1e-6:
        raise SolidEditError("the extrusion distance is zero")
    ring = list(poly.exterior.coords)[:-1]
    s = m3.Manifold.extrude(m3.CrossSection([ring]), abs(distance))
    if distance < 0:
        s = s.translate((0.0, 0.0, distance))
    T = np.c_[x, y, n, o]  # 3 x 4: local to world
    s = s.transform(T.tolist())
    like = Mass(id=mass_id, role="manual", footprint=[[(0, 0)]], floors=1, height_m=1.0,
                created_by="extrude")
    try:
        return _above_ground(S.to_mass(s, like, ftf, mass_id))
    except S.SolidError as err:
        raise SolidEditError(str(err)) from None


def curve_is_level(c: Curve) -> bool:
    z = c.points[0][2]
    return all(abs(q[2] - z) <= curves_mod.FLAT_TOL for q in c.points)
