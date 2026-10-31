"""Authored design grammar for residential massing.

Each operation is a small, named architectural move. It declares:
  - what it needs (the state it reads),
  - when it applies (and says why when it does not),
  - what it changes (masses added, removed or altered),
  - a trace record the user can read.

Two families share the same operations where it makes sense:
  court: offset_site -> perimeter_court -> open_passage* -> step_roof*  (one per chosen side)
  bars:  offset_site -> parallel_bars -> connect_bars?
Then for both: apply_locks, which carries locked masses over from the parent option unchanged.

Stable ids: a mass id is built from the operation and a geometric key (facing and order),
so the same wing keeps the same id when a parameter such as floors changes.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field

from shapely import affinity
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from .contracts import Brief, DesignOption, DesignParams, Mass, OperationRecord
from .geometry import (
    TOL,
    clean_outline,
    facing_of,
    long_axis_deg,
    mitre_inset,
    polygons,
    rotate,
    to_polygon,
    to_rings,
)

METHOD_VERSION = "grammar/0.5.0"
MIN_PIECE_M2 = 30.0
MIN_WING_LEN_M = 6.0
MIN_BAR_GAP_M = 6.0


@dataclass
class _M:
    id: str
    role: str
    poly: Polygon
    floors: int
    locked: bool = False
    created_by: str = ""
    rings: list | None = None  # original stored footprint of a locked mass, copied verbatim
    height: float | None = None  # locked mass height, kept even if floor height changes
    base: float = 0.0


@dataclass
class State:
    site: Polygon
    params: DesignParams
    brief: Brief
    buildable: Polygon | None = None  # cleaned outline used to place geometry
    exact: Polygon | None = None  # exact offset lot, the hard limit for all geometry
    masses: list[_M] = field(default_factory=list)
    trace: list[OperationRecord] = field(default_factory=list)

    def log(self, op, params, applied, reason, out=()):
        self.trace.append(OperationRecord(op=op, params=params, applied=applied, reason=reason,
                                          masses_out=list(out)))


# ---------------------------------------------------------------- operations


def offset_site(s: State) -> bool:
    d = s.params.edge_offset_m
    b = s.site.buffer(-d, join_style="mitre") if d > 0 else s.site
    parts = polygons(b)
    if not parts:
        s.log("offset_site", {"edge_offset_m": d}, False, "Offset removes the whole site.")
        return False
    s.exact = max(parts, key=lambda p: p.area)
    s.buildable = clean_outline(s.exact)
    s.log("offset_site", {"edge_offset_m": d}, True,
          f"Buildable outline {s.buildable.area:.0f} m2 after a {d:.1f} m offset from the lot line "
          f"(declared, not a zoning yard rule).")
    return True


def perimeter_court(s: State) -> bool:
    d = s.params.depth_m
    outer = s.buildable
    inner = mitre_inset(outer, d)
    p = {"depth_m": d}
    if inner is None:
        s.log("perimeter_court", p, False,
              f"The site is too narrow for a {d:.1f} m deep perimeter with a court. Try bars or "
              f"a shallower depth.")
        return False
    court = Polygon(inner)
    width = 2 * court.area / court.length if court.length else 0  # hydraulic-style width
    min_w = court.minimum_rotated_rectangle
    rect = list(min_w.exterior.coords)
    short = min(math.dist(rect[0], rect[1]), math.dist(rect[1], rect[2]))
    need = s.brief.min_court_width_m.value or 0
    if short < need:
        s.log("perimeter_court", p, False,
              f"Court would be {short:.1f} m across, below the declared minimum {need:.1f} m.")
        return False
    o = list(outer.exterior.coords)[:-1]
    n = len(o)
    counts: dict[str, int] = {}
    pieces: list[tuple[str, Polygon, float]] = []
    for i in range(n):
        a, b = o[i], o[(i + 1) % n]
        quad = Polygon([a, b, inner[(i + 1) % n], inner[i]])
        if not quad.is_valid or quad.area < TOL:
            continue
        pieces.append((facing_of(b[0] - a[0], b[1] - a[1]), quad, math.dist(a, b)))
    # Merge short jogs into the previous wing so tiny wings do not appear.
    merged: list[list] = []
    for f, q, L in pieces:
        if merged and (L < d or merged[-1][0] == f):
            merged[-1][1] = merged[-1][1].union(q)
            merged[-1][2] = max(merged[-1][2], L) if merged[-1][0] == f else merged[-1][2]
        else:
            merged.append([f, q, L])
    if len(merged) > 1 and merged[0][0] == merged[-1][0]:
        merged[0][1] = merged[0][1].union(merged.pop()[1])
    out = []
    placed = Polygon()
    for item in merged:
        # Quads overlap at concave corners. Give the overlap to the earlier wing.
        item[1] = max(polygons(item[1].difference(placed)), key=lambda q: q.area)
        placed = placed.union(item[1])
    for f, q, _ in merged:
        counts[f] = counts.get(f, 0) + 1
        mid = f"court.wing.{f}{counts[f]}"
        s.masses.append(_M(mid, "wing", q, s.params.floors, created_by="perimeter_court"))
        out.append(mid)
    s.log("perimeter_court", p, True,
          f"{len(out)} wings around a court about {short:.1f} m across "
          f"(court area {court.area:.0f} m2, mean width {width:.1f} m).", out)
    s._court = court  # used by later operations and metrics
    return True


def open_passages(s: State) -> bool:
    for side in s.params.passage_sides:
        _open_passage(s, side, s.params.passage_width_m)
    return True


def _open_passage(s: State, side: str, w: float) -> bool:
    p = {"side": side, "width_m": w}
    cands = [m for m in s.masses if m.role == "wing" and m.id.startswith(f"court.wing.{side}")]
    if not cands:
        s.log("open_passage", p, False, f"No wing faces {side}; nothing to open.")
        return True
    wing = max(cands, key=lambda m: m.poly.area)
    rect = wing.poly.minimum_rotated_rectangle
    c = list(rect.exterior.coords)
    e0 = (c[1][0] - c[0][0], c[1][1] - c[0][1])
    e1 = (c[2][0] - c[1][0], c[2][1] - c[1][1])
    along = e0 if math.hypot(*e0) >= math.hypot(*e1) else e1
    length = math.hypot(*along)
    if length < w + 2 * MIN_WING_LEN_M:
        s.log("open_passage", p, False,
              f"Wing {wing.id} is {length:.1f} m long; a {w:.1f} m passage would leave pieces "
              f"shorter than {MIN_WING_LEN_M:.0f} m.")
        return True
    court = getattr(s, "_court", None)
    if court is not None:
        # A passage is an opening in the court wall, not the removal of that wall: keep at
        # least 1 m of wall on each side of it on the court face.
        inner = wing.poly.exterior.intersection(court.exterior.buffer(0.01)).length
        if w > inner - 2.0:
            s.log("open_passage", p, False,
                  f"The court side of {wing.id} is {inner:.1f} m; a {w:.1f} m passage would "
                  f"remove that wall rather than open it. Use a passage of at most "
                  f"{max(inner - 2.0, 0):.1f} m.")
            return True
    ang = math.degrees(math.atan2(along[1], along[0]))
    cx, cy = wing.poly.centroid.x, wing.poly.centroid.y
    # The cutter is w wide along the wing and long across it, so it opens the wing from the
    # street side through to the court.
    cut = affinity.translate(rotate(box(-w / 2, -50, w / 2, 50), ang), cx, cy)
    rest = [q for q in polygons(wing.poly.difference(cut)) if q.area >= MIN_PIECE_M2]
    removed = wing.poly.area - sum(q.area for q in rest)
    depth = wing.poly.area / length
    if len(rest) != 2 or removed > 1.5 * w * depth:
        s.log("open_passage", p, False,
              f"A {w:.1f} m cut through {wing.id} would not leave two clean pieces; not opened.")
        return True
    # The gap itself, kept so the court can be measured whatever later happens to the pieces.
    gap = polygons(wing.poly.difference(unary_union(rest)))
    p["gap"] = to_rings(max(gap, key=lambda q: q.area))
    p["pieces_m2"] = sum(q.area for q in rest)
    ux, uy = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    rest.sort(key=lambda q: q.centroid.x * ux + q.centroid.y * uy)  # order along the wing
    s.masses.remove(wing)
    out = []
    for k, q in enumerate(rest):
        mid = f"{wing.id}.{'ab'[k]}"
        s.masses.append(_M(mid, "wing", q, wing.floors, created_by="open_passage"))
        out.append(mid)
    s.log("open_passage", p, True,
          f"Opened a {w:.1f} m passage through {wing.id}, connecting the court to the {side} side.",
          out)
    return True


def step_roofs(s: State) -> bool:
    k = s.params.step_floors
    for side in s.params.step_sides:
        p = {"side": side, "step_floors": k}
        hit = [m for m in s.masses if m.role == "wing" and m.id.startswith(f"court.wing.{side}")]
        if not hit:
            s.log("step_roof", p, False, f"No wing faces {side}; nothing to step.")
            continue
        if s.params.floors - k < 1:
            s.log("step_roof", p, False, f"Cannot lower {k} floors from {s.params.floors}.")
            continue
        for m in hit:
            m.floors = s.params.floors - k
        s.log("step_roof", p, True,
              f"Lowered {len(hit)} {side}-facing wing(s) to {s.params.floors - k} floors to let "
              f"more sun into the court (to be checked by the solar study).", [m.id for m in hit])
    return True


def parallel_bars(s: State) -> bool:
    prm = s.params
    d = prm.depth_m
    height = prm.floors * s.brief.floor_to_floor_m
    ratio = s.brief.min_bar_spacing_ratio.value or 0
    gap = max(ratio * height, MIN_BAR_GAP_M)
    ang = {"east_west": 0.0, "north_south": 90.0}.get(prm.bar_axis)
    if ang is None:
        ang = long_axis_deg(s.buildable)
    p = {"depth_m": d, "axis": prm.bar_axis, "axis_deg": round(ang, 1), "gap_m": round(gap, 2)}
    local = rotate(s.buildable, -ang)
    minx, miny, maxx, maxy = local.bounds
    extent = maxy - miny
    n = int((extent + gap) // (d + gap))
    if n < 1:
        s.log("parallel_bars", p, False, f"Site is {extent:.1f} m across the bar axis; "
              f"one {d:.1f} m bar does not fit.")
        return False
    total = n * d + (n - 1) * gap
    y = maxy - (extent - total) / 2  # centre the set across the site
    out = []
    for i in range(n):
        strip = box(minx - 1, y - d, maxx + 1, y)
        pieces = sorted(polygons(strip.intersection(local)), key=lambda q: q.centroid.x)
        pieces = [q for q in pieces if q.area >= MIN_PIECE_M2]
        for j, q in enumerate(pieces):
            mid = f"bars.bar.{i + 1}" + (f".{j + 1}" if len(pieces) > 1 else "")
            s.masses.append(_M(mid, "bar", rotate(q, ang), prm.floors, created_by="parallel_bars"))
            out.append(mid)
        y -= d + gap
    if not out:
        s.log("parallel_bars", p, False, "No bar piece is large enough on this site.")
        return False
    s.log("parallel_bars", p, True,
          f"{len(out)} bar(s) {d:.1f} m deep at {gap:.1f} m spacing "
          f"({ratio:.2f} x {height:.1f} m height, minimum {MIN_BAR_GAP_M:.0f} m).", out)
    s._bar_frame = ang
    return True


def connect_bars(s: State) -> bool:
    if not s.params.connector:
        return True
    bars = [m for m in s.masses if m.role == "bar"]
    p = {"connector": True}
    if len(bars) < 2:
        s.log("connect_bars", p, False, "Needs at least two bars.")
        return True
    ang = s._bar_frame
    local_bars = [rotate(m.poly, -ang) for m in bars]
    minx = min(b.bounds[0] for b in local_bars)
    miny = min(b.bounds[1] for b in local_bars)
    maxy = max(b.bounds[3] for b in local_bars)
    link = box(minx, miny, minx + s.params.depth_m, maxy)
    link = link.intersection(rotate(s.buildable, -ang)).difference(unary_union(local_bars))
    pieces = [q for q in polygons(link) if q.area >= MIN_PIECE_M2]
    out = []
    for k, q in enumerate(sorted(pieces, key=lambda q: q.centroid.y)):
        mid = f"bars.link.{k + 1}"
        s.masses.append(_M(mid, "connector", rotate(q, ang), s.params.floors,
                           created_by="connect_bars"))
        out.append(mid)
    s.log("connect_bars", p, bool(out),
          f"Linked the bars at their west/south end with {len(out)} connector(s)."
          if out else "No room for a connector inside the buildable outline.", out)
    return True


def clip_to_lot(s: State) -> None:
    """Hard rule: no generated geometry outside the exact offset lot."""
    lost = 0.0
    kept = []
    for m in s.masses:
        q = m.poly.intersection(s.exact)
        parts = polygons(q)
        lost += m.poly.area - q.area
        if parts:
            m.poly = max(parts, key=lambda p: p.area)
            kept.append(m)
    s.masses = kept
    if lost > 0.05:
        s.log("clip_to_lot", {}, True,
              f"Trimmed {lost:.1f} m2 that the simplified outline placed outside the lot.")


def apply_locks(s: State, parent: DesignOption | None, locks: list[str]) -> None:
    """Carry locked masses over unchanged and clip new masses around them."""
    if not locks:
        return
    p = {"locks": locks}
    if parent is None:
        s.log("apply_locks", p, False, "Locks need a parent option to copy from.")
        return
    keep = [m for m in parent.masses if m.id in locks]
    missing = sorted(set(locks) - {m.id for m in keep})
    locked_union = unary_union([to_polygon(m.footprint) for m in keep]) if keep else None
    new = []
    for m in s.masses:
        if m.id in locks:
            continue  # the locked version wins
        # Meet the locked mass exactly. A safety gap would leave slits that break the court
        # and add false facade area on both sides of the slit.
        rest = m.poly.difference(locked_union) if locked_union else m.poly
        parts = [q for q in polygons(rest) if q.area >= MIN_PIECE_M2]
        for k, q in enumerate(parts):
            new.append(_M(m.id if len(parts) == 1 else f"{m.id}.{k + 1}", m.role, q, m.floors,
                          created_by=m.created_by))
    for m in keep:
        new.append(_M(m.id, m.role, to_polygon(m.footprint), m.floors, locked=True,
                      created_by="lock", rings=m.footprint, height=m.height_m, base=m.base_m))
    s.masses = new
    ftf = s.brief.floor_to_floor_m
    clash = [m.id for m in keep if abs(m.height_m - m.floors * ftf) > 1e-6]
    if clash:
        s.log("apply_locks", p, True,
              f"Conflict: {', '.join(clash)} keep their locked height, which no longer equals "
              f"storeys x the current {ftf} m floor height. Unlock them to rebuild at the new "
              f"floor height.", clash)
    s.log("apply_locks", p, True,
          f"Kept {len(keep)} locked mass(es) unchanged and fitted new geometry around them."
          + (f" Not found in parent: {', '.join(missing)}." if missing else ""),
          [m.id for m in keep])


# ---------------------------------------------------------------- driver


def option_id(site_bbl: str, params: DesignParams, brief: Brief, locks: list[str],
              parent: DesignOption | None) -> str:
    payload = {
        "site": site_bbl, "params": params.model_dump(), "brief": brief.floor_to_floor_m,
        "spacing": brief.min_bar_spacing_ratio.value, "court": brief.min_court_width_m.value,
        "locks": sorted(locks), "parent_geom": parent.geometry_hash if parent and locks else None,
        "method": METHOD_VERSION,
    }
    return "opt-" + hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:10]


def geometry_hash(masses: list[Mass]) -> str:
    payload = [(m.id, m.footprint, m.floors, m.base_m, m.height_m)
               for m in sorted(masses, key=lambda m: m.id)]
    return hashlib.sha256(json.dumps(payload).encode()).hexdigest()[:16]


def generate(site_bbl: str, site: Polygon, brief: Brief, params: DesignParams,
             locks: list[str] | None = None, parent: DesignOption | None = None) -> DesignOption:
    locks = list(locks or [])
    s = State(site=site, params=params, brief=brief)
    ok = offset_site(s)
    if ok and params.family == "court":
        ok = perimeter_court(s) and open_passages(s) and step_roofs(s)
    elif ok and params.family == "bars":
        ok = parallel_bars(s) and connect_bars(s)
    if ok:
        clip_to_lot(s)
        apply_locks(s, parent, locks)
    ftf = brief.floor_to_floor_m
    masses = [
        Mass(id=m.id, role=m.role, footprint=m.rings or to_rings(m.poly), floors=m.floors,
             height_m=m.height if m.height is not None else round(m.floors * ftf, 3),
             base_m=m.base, locked=m.locked, created_by=m.created_by)
        for m in (s.masses if ok else [])
    ]
    return DesignOption(
        id=option_id(site_bbl, params, brief, locks, parent), site_bbl=site_bbl,
        parent_id=parent.id if parent else None, family=params.family, params=params,
        locks=locks, method_version=METHOD_VERSION, masses=masses, trace=s.trace,
        geometry_hash=geometry_hash(masses), generated=ok and bool(masses),
    )
