"""Edits: an option is its recipe plus the designer's changes, played in order.

Before this, a verb or a hand edit saved only its result. Regenerating then started again from
the bare recipe and the work was lost. Now each change is a step (contracts.Edit), so the same
steps can be played on a different base: fewer storeys, a new floor height, a thinner depth.

Rules of the replay:
  - Heights in edits are storeys, so they follow the floor height.
  - A step that can no longer apply (its mass is gone, the cut no longer fits) is skipped and
    says why in the trace. The other steps still run; nothing is dropped silently.
  - Locks are applied last. A locked mass is the parent's copy, exactly. New edits may not target
    a locked mass (the service refuses them), but old ones still play, so that the masses they
    made are rebuilt. Without that, locking a wing would lose the notch on the wing beside it.
"""

from __future__ import annotations

import hashlib
import json
import math

import shapely
from shapely import affinity
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient

from . import curves as curves_mod
from . import solid_edits
from . import verbs as verbs_mod
from .contracts import (
    Brief,
    Curve,
    DesignOption,
    DesignParams,
    Edit,
    Mass,
    OperationRecord,
    ZoningAnalysis,
)
from .fill import FILL_VERSION, fill
from .geometry import polygons, to_polygon, to_rings
from .grammar import METHOD_VERSION, generate, option_id
from .grammar import geometry_hash as _prism_hash

EDITS_VERSION = "edits/0.6.0"  # 0.5: curves, ExtrudeCrv; 0.6: solids (v1.0.1)
# Option ids carry this key, not EDITS_VERSION. Edits that were valid before 0.5 replay to exactly
# the same masses (scripts/saved_projects.py checks every saved option), so their ids must not
# change: a new id would mark every saved result out of date for no reason. Change this key only
# when an existing kind of edit gives a different result.
EDIT_KEY_VERSION = "edits/0.4.0"
MANUAL_VERSION = "manual/0.1.0"
MIN_AREA = 1.0


class EditError(ValueError):
    pass


def geometry_hash(masses: list[Mass]) -> str:
    """grammar.geometry_hash, with a solid's mesh counted when there is one. Straight masses hash
    exactly as before, so saved options keep their hashes."""
    if not any(m.solid is not None for m in masses):
        return _prism_hash(masses)
    payload = [(m.id, m.footprint, m.floors, m.base_m, m.height_m)
               + ((m.solid.vertices, m.solid.triangles) if m.solid is not None else ())
               for m in sorted(masses, key=lambda m: m.id)]
    return hashlib.sha256(json.dumps(payload).encode()).hexdigest()[:16]


def _plan(m: Mass, poly: Polygon) -> Mass:
    if not poly.is_valid or poly.area < MIN_AREA:
        raise EditError(f"{m.id}: the result is not a valid plan of {MIN_AREA:g} m2 or more")
    return m.model_copy(update={"footprint": to_rings(poly)})


def _shift(m: Mass, dx: float, dy: float, dk: int, ftf: float) -> Mass:
    out = _plan(m, affinity.translate(to_polygon(m.footprint), dx, dy))
    base = m.base_m + dk * ftf
    if base < -1e-6:
        raise EditError(f"{m.id}: cannot go below the ground")
    return out.model_copy(update={"base_m": round(max(0.0, base), 6)})


def _push_wall(poly: Polygon, p: dict) -> Polygon:
    """Move one wall along its normal; its two neighbours stretch to stay attached. The wall is
    found by direction and nearest middle, so it survives the plan changing a little upstream."""
    mx, my, nx, ny = float(p["mx"]), float(p["my"]), float(p["nx"]), float(p["ny"])
    d = float(p["distance"])
    ccw = orient(poly, 1.0)
    rings = [list(ccw.exterior.coords)[:-1]] + [list(r.coords)[:-1] for r in ccw.interiors]
    best = None
    for ri, ring in enumerate(rings):
        n = len(ring)
        for i in range(n):
            a, b = ring[i], ring[(i + 1) % n]
            L = math.dist(a, b)
            if L < 1e-6:
                continue
            ex, ey = (b[1] - a[1]) / L, -(b[0] - a[0]) / L  # outward from the solid
            if ex * nx + ey * ny < 0.9:
                continue
            dist = math.dist(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), (mx, my))
            if best is None or dist < best[0]:
                best = (dist, ri, i, ex, ey)
    if best is None:
        raise EditError("no wall faces that way any more")
    _, ri, i, ex, ey = best
    ring = rings[ri]
    j = (i + 1) % len(ring)
    ring[i] = (ring[i][0] + ex * d, ring[i][1] + ey * d)
    ring[j] = (ring[j][0] + ex * d, ring[j][1] + ey * d)
    return Polygon(rings[0], rings[1:])


def _difference(m: Mass, cutters: list[Mass]) -> list[Mass]:
    """A mass minus others, storey by storey where they really overlap. Plans come from Shapely;
    this only decides which storeys each plan applies to, so the result is still made of straight
    extrusions and every metric stays exact. A cut must therefore start and stop on this mass's
    own storey lines; one that does not is refused rather than rounded (review round 9: rounding
    removed the wrong volume). A mass the cutters miss comes back untouched."""
    storey = m.height_m / m.floors
    poly = to_polygon(m.footprint)
    plans = [poly] * m.floors
    for c in cutters:
        cut = to_polygon(c.footprint)
        lo = (c.base_m - m.base_m) / storey
        hi = (c.base_m + c.height_m - m.base_m) / storey
        if hi <= 1e-6 or lo >= m.floors - 1e-6 or not poly.intersection(cut).area > 1e-9:
            continue
        for edge in (lo, hi):
            if 1e-6 < edge < m.floors - 1e-6 and abs(edge - round(edge)) > 1e-3:
                raise EditError(f"{c.id} does not start and stop on the storey lines of {m.id}")
        for k in range(max(0, round(lo)), min(m.floors, round(hi))):
            plans[k] = plans[k].difference(cut)
    if all(q is poly for q in plans):
        return [m]
    out: list[Mass] = []
    k = 0
    n = 0
    while k < m.floors:
        j = k
        while j + 1 < m.floors and plans[j + 1].equals(plans[k]):
            j += 1
        for q in polygons(plans[k]):
            if q.area < MIN_AREA:
                continue
            mid = m.id if not out else f"{m.id}.d{n}"
            n += 1
            out.append(_plan(m, q).model_copy(update={
                "id": mid, "floors": j - k + 1, "height_m": round((j - k + 1) * storey, 6),
                "base_m": round(m.base_m + k * storey, 6)}))
        k = j + 1
    return out


def _new_ids(e: Edit, count: int) -> list[str]:
    ids = list(e.params.get("new_ids") or [])
    return ids + [f"{e.id}.{i}" for i in range(len(ids), count)]


def _describe_targets(ts: list[Mass]) -> str:
    return ", ".join(m.id for m in ts[:3]) + (f" and {len(ts) - 3} more" if len(ts) > 3 else "")


def apply_edit(masses: list[Mass], e: Edit, ftf: float) -> tuple[list[Mass], str]:
    """Play one edit. Raises EditError if it cannot apply."""
    by_id = {m.id: m for m in masses}
    p = e.params
    if e.kind == "add":
        rings = p["footprint"]
        floors = int(p.get("floors", 1))
        if floors < 1:
            raise EditError("a mass needs at least one storey")
        new = Mass(id=p.get("mass_id") or e.id, role="manual", footprint=[[(0, 0)]], floors=floors,
                   height_m=round(floors * ftf, 6),
                   base_m=round(int(p.get("base_storeys", 0)) * ftf, 6), created_by="add")
        new = _plan(new, to_polygon(rings))
        return verbs_mod._unique_ids(masses, [new]), f"Added {new.id}, {floors} storeys."
    if e.kind == "verb":
        verb = str(p.get("verb"))
        args = {k: v for k, v in p.items() if k != "verb"}
        try:
            return verbs_mod.apply(verb, masses, e.targets, args, ftf)
        except verbs_mod.VerbError as err:
            raise EditError(str(err)) from None

    ts = [by_id[t] for t in e.targets if t in by_id]
    if not ts:
        gone = ", ".join(e.targets) or "nothing selected"
        raise EditError(f"its mass no longer exists ({gone})")
    ids = {m.id for m in ts}
    rest = [m for m in masses if m.id not in ids]

    if e.kind == "delete":
        return rest, f"Deleted {_describe_targets(ts)}."
    if e.kind == "move":
        dx, dy, dk = float(p.get("dx", 0)), float(p.get("dy", 0)), int(p.get("dstoreys", 0))
        moved = [_shift(m, dx, dy, dk, ftf) if m.id in ids else m for m in masses]
        return moved, f"Moved {_describe_targets(ts)} by {dx:.1f}, {dy:.1f} m, {dk:+d} storeys."
    if e.kind == "copy":
        dx, dy, dk = float(p.get("dx", 0)), float(p.get("dy", 0)), int(p.get("dstoreys", 0))
        names = _new_ids(e, len(ts))
        new = [_shift(m, dx, dy, dk, ftf).model_copy(update={"id": n, "created_by": "copy",
                                                             "locked": False})
               for m, n in zip(ts, names, strict=True)]
        return verbs_mod._unique_ids(masses, new), f"Copied {_describe_targets(ts)}."
    if e.kind == "rotate":
        ang = float(p.get("angle", 0))
        org = (float(p["ox"]), float(p["oy"])) if "ox" in p else "centroid"
        out = [_plan(m, affinity.rotate(to_polygon(m.footprint), ang, origin=org))
               if m.id in ids else m for m in masses]
        return out, f"Rotated {_describe_targets(ts)} by {ang:g} degrees."
    if e.kind == "scale":
        fu, fv = float(p.get("fu", 1)), float(p.get("fv", 1))
        if fu <= 0 or fv <= 0:
            raise EditError("scale factors must be above zero")
        a = float(p.get("angle", 0))
        org = (float(p["ox"]), float(p["oy"])) if "ox" in p else None

        def scaled(m: Mass) -> Mass:
            poly = to_polygon(m.footprint)
            o = org or (poly.centroid.x, poly.centroid.y)
            q = affinity.rotate(poly, -a, origin=o)
            q = affinity.scale(q, fu, fv, origin=o)
            return _plan(m, affinity.rotate(q, a, origin=o))

        return [scaled(m) if m.id in ids else m for m in masses], (
            f"Scaled {_describe_targets(ts)} by {fu:.2f} x {fv:.2f}.")
    if e.kind == "mirror":
        ax, ay, bx, by = (float(p[k]) for k in ("ax", "ay", "bx", "by"))
        L2 = (bx - ax) ** 2 + (by - ay) ** 2
        if L2 < 1e-9:
            raise EditError("the mirror line has no length")
        ux, uy = (bx - ax) / math.sqrt(L2), (by - ay) / math.sqrt(L2)
        m2 = [2 * ux * ux - 1, 2 * ux * uy, 2 * ux * uy, 2 * uy * uy - 1]

        def flipped(m: Mass) -> Polygon:
            q = affinity.translate(to_polygon(m.footprint), -ax, -ay)
            q = affinity.affine_transform(q, [*m2, 0, 0])
            return affinity.translate(q, ax, ay)

        if p.get("copy"):
            new = [_plan(m, flipped(m)).model_copy(update={"id": n, "created_by": "mirror",
                                                           "locked": False})
                   for m, n in zip(ts, _new_ids(e, len(ts)), strict=True)]
            return verbs_mod._unique_ids(masses, new), (
                f"Mirrored a copy of {_describe_targets(ts)}.")
        return [_plan(m, flipped(m)) if m.id in ids else m for m in masses], (
            f"Mirrored {_describe_targets(ts)}.")
    if e.kind == "storeys":
        def set_floors(m: Mass) -> Mass:
            n = int(p["floors"]) if "floors" in p else m.floors + int(p.get("delta", 0))
            if n < 1:
                raise EditError(f"{m.id}: at least one storey must remain")
            return m.model_copy(update={"floors": n, "height_m": round(n * ftf, 6)})

        out = [set_floors(m) if m.id in ids else m for m in masses]
        what = f"{int(p['floors'])}" if "floors" in p else f"{int(p.get('delta', 0)):+d}"
        return out, f"Storeys {what} on {_describe_targets(ts)}."
    if e.kind == "wall":
        out = [_plan(m, _push_wall(to_polygon(m.footprint), p)) if m.id in ids else m
               for m in masses]
        return out, f"Pushed a wall of {_describe_targets(ts)} by {float(p['distance']):.1f} m."
    if e.kind == "outline":
        poly = to_polygon(p["footprint"])
        return [_plan(m, poly) if m.id in ids else m for m in masses], (
            f"Redrew the plan of {_describe_targets(ts)}.")
    if e.kind == "difference":
        cutters = [by_id[c] for c in p.get("cutters", []) if c in by_id]
        if not cutters:
            raise EditError("its cutting mass no longer exists")
        cut_ids = {c.id for c in cutters}
        out: list[Mass] = []
        for m in rest:
            if m.id not in cut_ids:
                out.append(m)
        for m in ts:
            if m.id not in cut_ids:
                out = verbs_mod._unique_ids(out, _difference(m, cutters))
        return out, f"Cut {', '.join(cut_ids)} out of {_describe_targets(ts)}."
    raise EditError(f"unknown kind of edit {e.kind!r}")


CURVE_KINDS = {"delete", "move", "copy", "rotate", "scale", "mirror"}


def _unique_curves(taken: set[str], new: list[Curve]) -> list[Curve]:
    out = []
    for c in new:
        cid, n = c.id, 1
        while cid in taken:
            n += 1
            cid = f"{c.id}~{n}"
        taken.add(cid)
        out.append(c if cid == c.id else c.model_copy(update={"id": cid}))
    return out


def _edit_curves(curves: list[Curve], ids: list[str], e: Edit, ftf: float,
                 taken: set[str]) -> list[Curve]:
    """A transform or delete on the curves named in `ids` (in the edit's target order)."""
    p = e.params
    sel = set(ids)
    if e.kind == "delete":
        return [c for c in curves if c.id not in sel]
    if e.kind in ("move", "copy"):
        dz = int(p.get("dstoreys", 0)) * ftf

        def f(c):
            return curves_mod.move(c, float(p.get("dx", 0)), float(p.get("dy", 0)), dz)
    elif e.kind == "rotate":
        org = (float(p["ox"]), float(p["oy"])) if "ox" in p else None

        def f(c):
            return curves_mod.rotate(c, float(p.get("angle", 0)), org)
    elif e.kind == "scale":
        fu, fv = float(p.get("fu", 1)), float(p.get("fv", 1))
        if fu <= 0 or fv <= 0:
            raise EditError("scale factors must be above zero")
        org = (float(p["ox"]), float(p["oy"])) if "ox" in p else None

        def f(c):
            return curves_mod.scale(c, fu, fv, float(p.get("angle", 0)), org)
    else:  # mirror
        ax, ay, bx, by = (float(p[k]) for k in ("ax", "ay", "bx", "by"))
        if (bx - ax) ** 2 + (by - ay) ** 2 < 1e-9:
            raise EditError("the mirror line has no length")

        def f(c):
            return curves_mod.mirror(c, ax, ay, bx, by)
    by_id = {c.id: c for c in curves}
    if e.kind == "copy" or (e.kind == "mirror" and p.get("copy")):
        names = _new_ids(e, len(e.targets))
        new = [f(by_id[t]).model_copy(update={"id": names[e.targets.index(t)],
                                              "created_by": e.kind})
               for t in ids]
        return [*curves, *_unique_curves(taken, new)]
    return [f(c) if c.id in sel else c for c in curves]


def apply_model_edit(masses: list[Mass], curves: list[Curve], e: Edit, ftf: float
                     ) -> tuple[list[Mass], list[Curve], str]:
    """Play one edit on masses and curves. Edits that name no curve take exactly the path they
    always took (apply_edit), so saved projects rebuild as before."""
    taken = {m.id for m in masses} | {c.id for c in curves}
    try:
        if e.kind == "curve":
            c = curves_mod.make(e)
            new = _unique_curves(taken, [c])[0]
            shape = "closed curve" if new.closed else "curve"
            return masses, [*curves, new], f"Drew {new.id}, a {shape} of {len(new.points)} points."
        cids = {c.id for c in curves}
        if e.kind == "extrude":
            ts = [t for t in e.targets if t in cids]
            if not ts:
                raise EditError(f"its curve no longer exists ({', '.join(e.targets) or 'none'})")
            by_id = {c.id: c for c in curves}
            names = _new_ids(e, len(e.targets))
            floors = int(e.params.get("floors", 1))
            dist = float(e.params.get("distance", floors * ftf))
            made = [curves_mod.extrude(by_id[t], floors, ftf, names[e.targets.index(t)])
                    if solid_edits.curve_is_level(by_id[t]) or not by_id[t].closed
                    else solid_edits.extrude_upright(by_id[t], dist, ftf, names[e.targets.index(t)])
                    for t in ts]
            made = verbs_mod._unique_ids(masses, made)[len(masses):]
            keep = [c for c in curves if c.id not in set(ts)] if e.params.get("delete_input") \
                else curves
            into = ", ".join(m.id for m in made)
            return [*masses, *made], keep, (
                f"Extruded {', '.join(ts)} by {floors} storeys into {into}.")
    except (curves_mod.CurveError, solid_edits.SolidEditError) as err:
        raise EditError(str(err)) from None
    if e.kind == "array":
        return _array(masses, curves, e, ftf)
    try:
        done = _solid_edit(masses, curves, e, ftf)
    except solid_edits.SolidEditError as err:
        raise EditError(str(err)) from None
    if done[0] == "done":
        return done[1], done[2], done[3]
    _, e, masses, prefix = done
    if prefix and not e.targets:  # every target was a solid, and is done
        return masses, curves, prefix
    cts = [t for t in e.targets if t in cids]
    if not cts:
        out, sentence = apply_edit(masses, e, ftf)
        return out, curves, (f"{prefix} " if prefix else "") + sentence
    if e.kind not in CURVE_KINDS:
        mts = [t for t in e.targets if t not in cids]
        if not mts:
            raise EditError(f"{e.kind} works on masses, not curves")
        out, sentence = apply_edit(masses, e.model_copy(update={"targets": mts}), ftf)
        return out, curves, sentence
    new_curves = _edit_curves(curves, cts, e, ftf, taken)
    mts = [t for t in e.targets if t not in cids]
    out, sentence = masses, ""
    if mts:
        names = _new_ids(e, len(e.targets))
        mp = dict(e.params)
        if "new_ids" in mp or e.kind == "copy" or (e.kind == "mirror" and mp.get("copy")):
            mp["new_ids"] = [names[e.targets.index(t)] for t in mts]
        out, sentence = apply_edit(masses, e.model_copy(update={"targets": mts, "params": mp}), ftf)
    what = f"{len(cts)} curve{'s' if len(cts) > 1 else ''}"
    verb = {"delete": "Deleted", "move": "Moved", "copy": "Copied", "rotate": "Rotated",
            "scale": "Scaled", "mirror": "Mirrored"}[e.kind]
    return out, new_curves, (f"{sentence} " if sentence else "") + f"{verb} {what}."


TRANSFORMS = {"move", "copy", "rotate", "scale", "mirror"}


def _array(masses: list[Mass], curves: list[Curve], e: Edit, ftf: float
           ) -> tuple[list[Mass], list[Curve], str]:
    """Rhino's Array: copies in rows along x, y (unit plan directions, spacings in metres) and up
    (spacing in metres, in whole storeys for masses). One edit, so one Undo takes it all back.
    Copies are named target.r{i}.{j}.{k}."""
    p = e.params
    nx, ny, nz = (max(1, int(p.get(k, 1))) for k in ("nx", "ny", "nz"))
    if nx * ny * nz < 2:
        raise EditError("Array needs more than one in some direction")
    (ux, uy), (vx, vy) = p.get("x", [1, 0]), p.get("y", [0, 1])
    sx, sy, sz = float(p.get("sx", 0)), float(p.get("sy", 0)), float(p.get("sz", 0))
    dk = round(sz / ftf)
    if nz > 1 and dk == 0:
        raise EditError("the vertical spacing is under half a storey")
    for i in range(nx):
        for j in range(ny):
            for k in range(nz):
                if (i, j, k) == (0, 0, 0):
                    continue
                copy = Edit(id=f"{e.id}.{i}.{j}.{k}", kind="copy", targets=e.targets, params={
                    "dx": i * sx * float(ux) + j * sy * float(vx),
                    "dy": i * sx * float(uy) + j * sy * float(vy), "dstoreys": k * dk,
                    "new_ids": [f"{t}.r{i}.{j}.{k}" for t in e.targets]})
                masses, curves, _ = apply_model_edit(masses, curves, copy, ftf)
    return masses, curves, f"Arrayed {', '.join(e.targets)} {nx} x {ny} x {nz}."


def _solid_edit(masses: list[Mass], curves: list[Curve], e: Edit, ftf: float):
    """What needs solids (solid_edits.py). Returns ("done", masses, curves, sentence), or
    ("narrow", edit, masses, sentence): the edit narrowed to what is left for the older paths.
    An edit made before v1.0.1 names no solid and comes back untouched."""
    by_mass = {m.id: m for m in masses}
    if e.kind in solid_edits.DEFORM:
        return ("done", *solid_edits.deform(masses, curves, e, ftf))
    involved = [by_mass[t] for t in [*e.targets, *e.params.get("cutters", [])] if t in by_mass]
    if e.kind in solid_edits.BOOLEAN or (e.kind == "difference" and (
            e.params.get("exact") or any(m.solid is not None for m in involved))):
        out, sentence = solid_edits.boolean(masses, e, ftf)
        return ("done", out, curves, sentence)
    sts = [t for t in e.targets if t in by_mass and by_mass[t].solid is not None]
    if not sts or e.kind == "delete":
        return ("narrow", e, masses, "")
    if e.kind not in TRANSFORMS:
        what = "is" if len(sts) == 1 else "are"
        raise solid_edits.SolidEditError(
            f"{e.kind} works on straight masses only; {', '.join(sts)} {what} sloped")
    names = _new_ids(e, len(e.targets))
    copying = e.kind == "copy" or (e.kind == "mirror" and bool(e.params.get("copy")))
    moved = {t: solid_edits.transform(by_mass[t], e, ftf) for t in sts}
    if copying:
        new = [moved[t].model_copy(update={"id": names[e.targets.index(t)], "created_by": e.kind,
                                           "locked": False}) for t in sts]
        masses = verbs_mod._unique_ids(masses, new)
    else:
        masses = [moved.get(m.id, m) for m in masses]
    rest = [t for t in e.targets if t not in moved]
    params = dict(e.params)
    if copying or "new_ids" in params:
        params["new_ids"] = [names[e.targets.index(t)] for t in rest]
    verb = {"move": "Moved", "copy": "Copied", "rotate": "Rotated", "scale": "Scaled",
            "mirror": "Mirrored"}[e.kind]
    return ("narrow", e.model_copy(update={"targets": rest, "params": params}), masses,
            f"{verb} {', '.join(sts)}.")


def replay(base: list[Mass], edits: list[Edit], ftf: float
           ) -> tuple[list[Mass], list[OperationRecord]]:
    """Play the edits in order. A step that cannot apply is recorded as skipped, with the reason."""
    masses, _, log = replay_model(base, [], edits, ftf)
    return masses, log


def replay_model(base: list[Mass], base_curves: list[Curve], edits: list[Edit], ftf: float
                 ) -> tuple[list[Mass], list[Curve], list[OperationRecord]]:
    """replay, with the curves in the model as well."""
    masses = [m.model_copy(update={"locked": False}) for m in base]
    curves = list(base_curves)
    log: list[OperationRecord] = []
    for e in edits:
        op = f"edit:{e.params.get('verb') if e.kind == 'verb' else e.kind}"
        info = {"edit": e.id, "targets": e.targets}
        if not e.enabled:
            log.append(OperationRecord(op=op, params=info, applied=False, reason="Switched off."))
            continue
        try:
            masses, curves, sentence = apply_model_edit(masses, curves, e, ftf)
        except (EditError, KeyError, ValueError, shapely.errors.GEOSException) as err:
            log.append(OperationRecord(op=op, params=info, applied=False,
                                       reason=f"Skipped: {err}"))
            continue
        log.append(OperationRecord(op=op, params=info, applied=True, reason=sentence,
                                   masses_out=[m.id for m in masses]))
    return masses, curves, log


def rescale(m: Mass, ftf: float) -> Mass:
    """A saved mass at a new floor height: same storeys, same level, new metres. Whether it is
    locked is decided by the current lock list, later, not by what was stored with it."""
    if m.floors < 1 or m.height_m <= 0:
        return m
    old = m.height_m / m.floors
    if m.solid is not None:  # every height in proportion, as for a straight mass
        k = ftf / old  # new storey height over old
        verts = [(x, y, round(z * k, 6)) for x, y, z in m.solid.vertices]
        return m.model_copy(update={"height_m": round(m.height_m * k, 6),
                                    "base_m": round(m.base_m * k, 6),
                                    "solid": m.solid.model_copy(update={"vertices": verts})})
    return m.model_copy(update={"height_m": round(m.floors * ftf, 6),
                                "base_m": round(m.base_m / old * ftf, 6)})


def _zoning_hash(za: ZoningAnalysis | None) -> str:
    if za is None:
        return "none"
    return hashlib.sha256(za.model_dump_json().encode()).hexdigest()[:16]


_FILL_CACHE: dict[str, tuple[list[Mass], list[OperationRecord]]] = {}


def _fill_key(za: ZoningAnalysis | None, brief: Brief) -> str:
    return json.dumps([FILL_VERSION, _zoning_hash(za), brief.floor_to_floor_m,
                       brief.target_floor_area_m2.value, brief.max_floorplate_depth_m.value])


def _fill_base(za: ZoningAnalysis | None, brief: Brief):
    """The fill recipe takes much longer than the grammar, and every edit replays it."""
    key = _fill_key(za, brief)
    if key not in _FILL_CACHE:
        if len(_FILL_CACHE) > 32:
            _FILL_CACHE.clear()
        _FILL_CACHE[key] = fill(za, brief) if za is not None else ([], [])
    return _FILL_CACHE[key]


def _names_from_id(e: Edit) -> bool:
    """Does this edit name new masses after its own id? Then the id shapes the model: later edits
    can target those names (review round 9). Otherwise the same step with another id is the same."""
    if e.kind == "add":
        return not e.params.get("mass_id")
    if e.kind == "copy" or (e.kind == "mirror" and e.params.get("copy")):
        return len(e.params.get("new_ids") or []) < len(e.targets)
    return False


def _edits_payload(edits: list[Edit]) -> list:
    return [[e.kind, e.targets, e.params, e.enabled, e.id if _names_from_id(e) else None]
            for e in edits]


def option_key(site_bbl: str, params: DesignParams, brief: Brief, zoning: ZoningAnalysis | None,
               edits: list[Edit], locks: list[str], parent: DesignOption | None,
               base_masses: list[Mass], geom: str | None = None,
               base_curves: list[Curve] | None = None) -> str:
    """The id an option should have. Without edits, recipes keep the id they always had, so an
    option made before edits existed is still found (and "manual" ids stay the shape's own)."""
    family = params.family
    if family in ("court", "bars"):
        recipe = option_id(site_bbl, params, brief, locks, parent)
        if not edits:
            return recipe
        payload: list = [recipe]
    elif family == "fill":
        payload = [_fill_key(zoning, brief), sorted(locks),
                   parent.geometry_hash if parent and locks else None]
    else:
        # The shape's own id is only for a plain shape. Locks and the settings kept for going back
        # to a recipe make it a different option (review round 12: locking overwrote the unlocked
        # one and became its own parent, so there was no undo step).
        if not edits and not locks and geom is not None and params == DesignParams(family="manual"):
            return "opt-" + geom[:10]
        payload = [geometry_hash(base_masses), brief.floor_to_floor_m, sorted(locks),
                   parent.geometry_hash if parent and locks else None, params.model_dump()]
        if base_curves:  # only when there are any, so options made before curves keep their ids
            payload.append([c.model_dump() for c in base_curves])
    payload.append(_edits_payload(edits))
    payload.append(EDIT_KEY_VERSION)
    return "opt-" + hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:10]


def recipe_base(site_bbl: str, site: Polygon, brief: Brief, zoning: ZoningAnalysis | None,
                params: DesignParams, edits: list[Edit], locks: list[str],
                parent: DesignOption | None, base_masses: list[Mass]
                ) -> tuple[list[Mass], list[OperationRecord], str, list[str]]:
    """What the edits play on: masses, trace, method, and the locks the recipe took."""
    family = params.family
    ftf = brief.floor_to_floor_m

    def recipe(recipe_locks: list[str]) -> tuple[list[Mass], list[OperationRecord], str]:
        if family in ("court", "bars"):
            opt = generate(site_bbl, site, brief, params, recipe_locks, parent)
            return opt.masses, opt.trace, METHOD_VERSION
        if family == "fill":
            masses, trace = _fill_base(zoning, brief)
            return list(masses), list(trace), FILL_VERSION
        return [rescale(m, ftf) for m in base_masses], [], MANUAL_VERSION

    # Locks on what the recipe made, and that no edit touched, are fitted around by the recipe,
    # as they always were. Locks on anything an edit made or changed wait until the end: the
    # recipe knows nothing of them, and clipping a lower storey around a mass that sits on top
    # of it would be wrong.
    early = locks
    if family not in ("court", "bars"):
        early = []
    elif edits and locks:
        raw, _, _ = recipe([])
        played, _ = replay(raw, edits, ftf)
        before = {m.id: (m.footprint, m.floors, m.base_m) for m in raw}
        touched = {m.id for m in played if before.get(m.id) != (m.footprint, m.floors, m.base_m)}
        touched |= {t for e in edits if e.enabled for t in e.targets}
        touched |= {m.id for m in raw} - {m.id for m in played}  # deleted or used up as a cutter
        early = [x for x in locks if x not in touched]
    return (*recipe(early), early)


def compose(site_bbl: str, site: Polygon, brief: Brief, zoning: ZoningAnalysis | None,
            params: DesignParams, edits: list[Edit] | None = None, locks: list[str] | None = None,
            parent: DesignOption | None = None, base_masses: list[Mass] | None = None,
            base_curves: list[Curve] | None = None) -> DesignOption:
    """Build an option: recipe, then edits, then locks."""
    edits = list(edits or [])
    locks = list(locks or [])
    family = params.family
    base_masses = list(base_masses or []) if family == "manual" else []
    base_curves = list(base_curves or []) if family == "manual" else []
    ftf = brief.floor_to_floor_m
    base, trace, method, early = recipe_base(site_bbl, site, brief, zoning, params, edits, locks,
                                             parent, base_masses)
    masses, curves, log = replay_model(base, base_curves, edits, ftf)
    masses = _apply_late_locks(masses, locks, early, parent, log)
    masses = [m.model_copy(update={"locked": m.id in set(locks)}) for m in masses]
    gh = geometry_hash(masses)
    oid = option_key(site_bbl, params, brief, zoning, edits, locks, parent, base_masses, gh,
                     base_curves)
    return DesignOption(
        id=oid, site_bbl=site_bbl, parent_id=parent.id if parent else None, family=family,
        params=params, locks=locks,
        method_version=method if not edits else f"{method}+{EDITS_VERSION}",
        masses=masses, trace=[*trace, *log], geometry_hash=gh,
        generated=bool(masses), edits=edits, base_masses=base_masses,
        curves=curves, base_curves=base_curves,
    )


def _apply_late_locks(masses: list[Mass], locks: list[str], early: list[str],
                      parent: DesignOption | None, log: list[OperationRecord]) -> list[Mass]:
    """Locked masses are the parent's copies, exactly, whatever the replay produced for them."""
    late = [x for x in locks if x not in early]
    if not late:
        return masses
    if parent is None:
        log.append(OperationRecord(op="apply_locks", params={"locks": late}, applied=False,
                                   reason="Locks need a parent option to copy from."))
        return masses
    keep = {m.id: m for m in parent.masses if m.id in late}
    out = [keep.get(m.id, m) for m in masses]
    have = {m.id for m in out}
    out += [m for mid, m in keep.items() if mid not in have]
    log.append(OperationRecord(op="apply_locks", params={"locks": late}, applied=True,
                               reason=f"Kept {len(keep)} locked mass(es) exactly as they were.",
                               masses_out=list(keep)))
    return out

