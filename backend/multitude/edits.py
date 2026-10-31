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

from . import verbs as verbs_mod
from .contracts import (
    Brief,
    DesignOption,
    DesignParams,
    Edit,
    Mass,
    OperationRecord,
    ZoningAnalysis,
)
from .fill import FILL_VERSION, fill
from .geometry import polygons, to_polygon, to_rings
from .grammar import METHOD_VERSION, generate, geometry_hash, option_id

EDITS_VERSION = "edits/0.4.0"
MANUAL_VERSION = "manual/0.1.0"
MIN_AREA = 1.0


class EditError(ValueError):
    pass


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


def replay(base: list[Mass], edits: list[Edit], ftf: float
           ) -> tuple[list[Mass], list[OperationRecord]]:
    """Play the edits in order. A step that cannot apply is recorded as skipped, with the reason."""
    masses = [m.model_copy(update={"locked": False}) for m in base]
    log: list[OperationRecord] = []
    for e in edits:
        op = f"edit:{e.params.get('verb') if e.kind == 'verb' else e.kind}"
        info = {"edit": e.id, "targets": e.targets}
        if not e.enabled:
            log.append(OperationRecord(op=op, params=info, applied=False, reason="Switched off."))
            continue
        try:
            masses, sentence = apply_edit(masses, e, ftf)
        except (EditError, KeyError, ValueError, shapely.errors.GEOSException) as err:
            log.append(OperationRecord(op=op, params=info, applied=False,
                                       reason=f"Skipped: {err}"))
            continue
        log.append(OperationRecord(op=op, params=info, applied=True, reason=sentence,
                                   masses_out=[m.id for m in masses]))
    return masses, log


def rescale(m: Mass, ftf: float) -> Mass:
    """A saved mass at a new floor height: same storeys, same level, new metres. Whether it is
    locked is decided by the current lock list, later, not by what was stored with it."""
    if m.floors < 1 or m.height_m <= 0:
        return m
    old = m.height_m / m.floors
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
               base_masses: list[Mass], geom: str | None = None) -> str:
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
    payload.append(_edits_payload(edits))
    payload.append(EDITS_VERSION)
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
            parent: DesignOption | None = None, base_masses: list[Mass] | None = None
            ) -> DesignOption:
    """Build an option: recipe, then edits, then locks."""
    edits = list(edits or [])
    locks = list(locks or [])
    family = params.family
    base_masses = list(base_masses or []) if family == "manual" else []
    ftf = brief.floor_to_floor_m
    base, trace, method, early = recipe_base(site_bbl, site, brief, zoning, params, edits, locks,
                                             parent, base_masses)
    masses, log = replay(base, edits, ftf)
    masses = _apply_late_locks(masses, locks, early, parent, log)
    masses = [m.model_copy(update={"locked": m.id in set(locks)}) for m in masses]
    gh = geometry_hash(masses)
    oid = option_key(site_bbl, params, brief, zoning, edits, locks, parent, base_masses, gh)
    return DesignOption(
        id=oid, site_bbl=site_bbl, parent_id=parent.id if parent else None, family=family,
        params=params, locks=locks,
        method_version=method if not edits else f"{method}+{EDITS_VERSION}",
        masses=masses, trace=[*trace, *log], geometry_hash=gh,
        generated=bool(masses), edits=edits, base_masses=base_masses,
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

