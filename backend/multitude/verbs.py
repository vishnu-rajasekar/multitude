"""Spatial verbs: named operations on masses, after Di Mari and Yoo, Operative Design (2012).

The book sorts verbs by what they do to volume: add, displace, subtract, and aggregations that
repeat a unit. This pilot implements the verbs whose result is still made of straight extrusions
(a plan pushed up between two heights), because every metric, check and sun study in Multitude is
exact for those. Verbs that need sloped or twisted solids (Skew, Twist, Bend, Inflate, smooth
Taper) wait for a solid geometry kernel; "taper" here is the stepped version and says so.

Each verb takes the current masses, the ids it acts on, and its parameters, and returns new
masses plus a plain sentence saying what it did. Verbs never fix the result: if a verb pushes a
mass outside the lot or the zoning envelope, the checks say so.

Plan directions are compass directions in the local frame: x east, y north.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import shapely
from shapely import affinity
from shapely.geometry import Polygon, box

from .contracts import Mass
from .geometry import polygons, to_polygon, to_rings

VERBS_VERSION = "verbs/0.3.0"  # 0.3: Notch cuts the building corner across wings
DIRS = {"N": (0, 1), "E": (1, 0), "S": (0, -1), "W": (-1, 0)}
MIN_AREA = 4.0


@dataclass
class VerbSpec:
    name: str
    group: str  # add | displace | subtract | aggregate
    multi: bool  # acts on several masses together
    params: dict  # name -> (default, help)
    summary: str


CATALOGUE = [
    VerbSpec(
        "extrude",
        "add",
        False,
        {
            "side": ("S", "N, E, S or W"),
            "depth": (8.0, "m"),
            "width": (0.5, "share of that side, 0 to 1"),
            "floors": (0, "0 = same as the mass"),
        },
        "Push a new volume out from one side of a mass.",
    ),
    VerbSpec("merge", "add", True, {}, "Join touching or overlapping masses into one."),
    VerbSpec(
        "lift",
        "displace",
        False,
        {
            "storeys": (2, "storeys to raise"),
            "support": (0.35, "share of the plan kept as a support"),
        },
        "Raise a mass and leave a smaller support under it.",
    ),
    VerbSpec(
        "shift",
        "displace",
        False,
        {"axis": ("long", "long or short axis"), "distance": (6.0, "m")},
        "Split a mass in two along its length and slide one half.",
    ),
    VerbSpec(
        "rotate",
        "displace",
        False,
        {"angle": (15.0, "degrees, anticlockwise")},
        "Turn a mass about its centre.",
    ),
    VerbSpec(
        "notch",
        "subtract",
        False,
        {
            "corner": ("NE", "NE, NW, SE or SW"),
            "width": (6.0, "m"),
            "depth": (6.0, "m"),
            "storeys": (0, "0 = full height"),
            "cut": ("building", "building: every mass at that corner; mass: the selected only"),
        },
        "Cut a rectangular bite out of one corner.",
    ),
    VerbSpec(
        "carve",
        "subtract",
        False,
        {"side": ("S", "N, E, S or W"), "depth": (4.0, "m"), "storeys": (2, "top storeys removed")},
        "Cut the top storeys back along one side, making a terrace.",
    ),
    VerbSpec(
        "puncture",
        "subtract",
        False,
        {
            "width": (8.0, "m, along the alignment"),
            "depth": (8.0, "m, across it"),
            "angle": (0.0, "degrees, anticlockwise from the alignment"),
            "align": ("world", "world (east), mass (its longest edge) or cplane"),
            "cplane_deg": (0.0, "direction of the CPlane's x axis when placed (align=cplane)"),
        },
        "Cut a light well through the full height at the centre, square to the world, the "
        "mass or the CPlane, turned by an angle.",
    ),
    VerbSpec(
        "taper",
        "subtract",
        False,
        {
            "side": ("S", "N, E, S or W"),
            "step": (2.0, "m per storey"),
            "from_storey": (2, "first storey that steps"),
        },
        "Step each storey back from one side (a stepped taper, not a sloped one).",
    ),
    VerbSpec(
        "array",
        "aggregate",
        False,
        {
            "count": (3, "copies including the original"),
            "direction": ("E", "N, E, S or W"),
            "gap": (12.0, "m between copies"),
        },
        "Repeat a mass in a row.",
    ),
]
BY_NAME = {v.name: v for v in CATALOGUE}


class VerbError(ValueError):
    pass


def _rect_dir(poly: Polygon, side: str) -> tuple[float, float]:
    if side not in DIRS:
        raise VerbError(f"side must be one of N, E, S, W, not {side!r}")
    return DIRS[side]


def _alignment(poly: Polygon, align: str, cplane_deg: float) -> float:
    """Degrees anticlockwise from east: 0 for world, the longest edge of the plan for mass (the
    first one found if several tie), the CPlane's x axis as recorded when placed for cplane."""
    a = align.lower()
    if a == "world":
        return 0.0
    if a == "cplane":
        return cplane_deg
    if a != "mass":
        raise VerbError(f"align must be world, mass or cplane, not {align!r}")
    ring = list(poly.exterior.coords)
    p, q = max(zip(ring[:-1], ring[1:], strict=True), key=lambda e: math.dist(*e))
    return math.degrees(math.atan2(q[1] - p[1], q[0] - p[0])) % 180.0


def _band(poly: Polygon, side: str, depth: float) -> Polygon:
    """The strip of the plan within `depth` of its extreme edge on one side."""
    x0, y0, x1, y1 = poly.bounds
    return {
        "N": box(x0 - 1, y1 - depth, x1 + 1, y1 + 1),
        "S": box(x0 - 1, y0 - 1, x1 + 1, y0 + depth),
        "E": box(x1 - depth, y0 - 1, x1 + 1, y1 + 1),
        "W": box(x0 - 1, y0 - 1, x0 + depth, y1 + 1),
    }[side]


def _mass(
    src: Mass, mid: str, poly: Polygon, floors: int, base: float, ftf: float, created_by: str
) -> Mass:
    return Mass(
        id=mid,
        role="manual",
        footprint=to_rings(poly),
        base_m=round(base, 6),
        floors=floors,
        height_m=round(floors * ftf, 6),
        locked=False,
        created_by=created_by,
    )


def _pieces(geom) -> list[Polygon]:
    return [p for p in polygons(geom) if p.area >= MIN_AREA]


def apply(
    verb: str, masses: list[Mass], targets: list[str], params: dict, ftf: float
) -> tuple[list[Mass], str]:
    """Apply one verb. Returns the new list of masses and a sentence describing the change."""
    spec = BY_NAME.get(verb)
    if spec is None:
        raise VerbError(f"unknown verb {verb!r}")
    p = {k: params.get(k, d) for k, (d, _) in spec.params.items()}
    by_id = {m.id: m for m in masses}
    ts = [by_id[t] for t in targets if t in by_id]
    if not ts:
        raise VerbError("select at least one mass")
    locked = [m.id for m in ts if m.locked]
    if locked:
        raise VerbError(f"locked masses cannot change: {', '.join(locked)}")
    keep = [m for m in masses if m.id not in {t.id for t in ts}]
    tag = f"{verb}"

    if verb == "merge":
        if len(ts) < 2:
            raise VerbError("merge needs two or more masses")
        u = shapely.union_all([to_polygon(m.footprint) for m in ts])
        parts = _pieces(u)
        if len(parts) != 1:
            raise VerbError("these masses do not touch, so they cannot merge into one")
        # Only masses that occupy the same heights can become one extrusion without changing
        # volume; anything else would silently add or delete floor area.
        if len({(round(m.base_m, 3), m.floors, round(m.height_m, 3)) for m in ts}) != 1:
            raise VerbError(
                "merge needs masses with the same base and storeys; set storeys "
                "first (Floors n), or merge level by level"
            )
        floors = ts[0].floors
        base = ts[0].base_m
        new = [_mass(ts[0], f"{ts[0].id}+", parts[0], floors, base, ftf, tag)]
        return _unique_ids(
            keep, new
        ), f"Merged {', '.join(m.id for m in ts)} into one {floors}-storey mass."

    out: list[Mass] = []
    notes = []
    for m in ts:
        poly = to_polygon(m.footprint)
        f = m.floors
        if verb == "extrude":
            dx, dy = _rect_dir(poly, p["side"])
            depth, share = float(p["depth"]), min(1.0, max(0.05, float(p["width"])))
            # Attach to a real wall: the longest exterior edge facing the requested side
            # (outward normal within 60 degrees of it). The new volume grows from the middle of
            # that edge, along its normal, so rotated masses work too.
            ring = list(shapely.geometry.polygon.orient(poly, 1.0).exterior.coords)
            best = None
            for a, b in zip(ring[:-1], ring[1:], strict=True):
                L = math.dist(a, b)
                if L < 0.5:
                    continue
                nx, ny = (b[1] - a[1]) / L, -(b[0] - a[0]) / L
                if nx * dx + ny * dy >= 0.5 and (best is None or L > best[2]):
                    best = (a, b, L, nx, ny)
            if best is None:
                raise VerbError(f"{m.id} has no wall facing {p['side']} to extrude from")
            a, b, L, nx, ny = best
            ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            h = L * share / 2
            piece = Polygon(
                [
                    (mx - ux * h, my - uy * h),
                    (mx + ux * h, my + uy * h),
                    (mx + ux * h + nx * depth, my + uy * h + ny * depth),
                    (mx - ux * h + nx * depth, my - uy * h + ny * depth),
                ]
            )
            piece = piece.difference(poly)
            if piece.area < MIN_AREA:
                raise VerbError(f"the extrusion from {m.id} would be smaller than {MIN_AREA:g} m2")
            nf = int(p["floors"]) or f
            out += [m, _mass(m, f"{m.id}.x{p['side']}", piece, nf, m.base_m, ftf, tag)]
            notes.append(
                f"{m.id}: added {piece.area:.0f} m2, {nf} storeys, on the {p['side']} side"
            )
        elif verb == "lift":
            k = int(p["storeys"])
            if k < 1:
                raise VerbError("lift needs at least one storey")
            share = min(0.9, max(0.1, float(p["support"])))
            core = affinity.scale(poly, math.sqrt(share), math.sqrt(share), origin="centroid")
            core = core.intersection(poly)
            out += [
                _mass(m, f"{m.id}.support", core, k, m.base_m, ftf, tag),
                _mass(m, m.id, poly, f, m.base_m + k * ftf, ftf, m.created_by),
            ]
            notes.append(f"{m.id}: raised {k} storeys on a support of {core.area:.0f} m2")
        elif verb == "shift":
            from .geometry import long_axis_deg

            ang = long_axis_deg(poly) + (90 if p["axis"] == "short" else 0)
            ux, uy = math.cos(math.radians(ang)), math.sin(math.radians(ang))
            c = poly.centroid
            # Cut across the length (perpendicular to the axis) through the centre.
            L = 1000
            cut = Polygon(
                [
                    (c.x - uy * L, c.y + ux * L),
                    (c.x + uy * L, c.y - ux * L),
                    (c.x + uy * L + ux * L, c.y - ux * L + uy * L),
                    (c.x - uy * L + ux * L, c.y + ux * L + uy * L),
                ]
            )
            a, b = poly.intersection(cut), poly.difference(cut)
            # Slide the second half sideways (across the axis) so the halves offset.
            d = float(p["distance"])
            b = affinity.translate(b, -uy * d, ux * d)
            pa, pb = _pieces(a), _pieces(b.difference(a))
            out += [_mass(m, f"{m.id}.a{i}", q, f, m.base_m, ftf, tag) for i, q in enumerate(pa)]
            out += [_mass(m, f"{m.id}.b{i}", q, f, m.base_m, ftf, tag) for i, q in enumerate(pb)]
            notes.append(f"{m.id}: split across its length, one half slid {d:g} m")
        elif verb == "rotate":
            r = affinity.rotate(poly, float(p["angle"]), origin="centroid")
            out.append(_mass(m, m.id, r, f, m.base_m, ftf, tag))
            notes.append(f"{m.id}: turned {float(p['angle']):g} degrees")
        elif verb == "notch":
            corner = str(p["corner"])
            if corner not in ("NE", "NW", "SE", "SW"):
                raise VerbError("corner must be NE, NW, SE or SW")
            x0, y0, x1, y1 = poly.bounds
            w, d = float(p["width"]), float(p["depth"])
            x = (x1 - w, x1 + 1) if "E" in corner else (x0 - 1, x0 + w)
            y = (y1 - d, y1 + 1) if "N" in corner else (y0 - 1, y0 + d)
            cutter = box(x[0], y[0], x[1], y[1])
            k = int(p["storeys"])
            out += _split_vertical(m, poly, poly.difference(cutter), k, ftf, tag)
            notes.append(f"{m.id}: notched {w:g} x {d:g} m at the {corner} corner")
            # A corner of the building is usually shared: Court's wings meet on a diagonal, so
            # cutting one wing alone leaves the other wing's half of the corner standing. With
            # cut=building the bite goes through every mass there, from the same level up.
            # Placements saved before this option have no "cut": they cut the selected mass only.
            if params.get("cut", "mass") == "building":
                z_cut = m.base_m + (m.floors - (k if 0 < k < m.floors else m.floors)) * ftf
                keep, cut_notes = _cut_neighbours(keep, cutter, z_cut, ftf, tag)
                notes += cut_notes
        elif verb == "carve":
            k = int(p["storeys"])
            band = _band(poly, p["side"], float(p["depth"]))
            out += _split_vertical(m, poly, poly.difference(band), max(1, k), ftf, tag)
            notes.append(
                f"{m.id}: top {k} storeys cut back {float(p['depth']):g} m on the {p['side']} side"
            )
        elif verb == "puncture":
            c = poly.centroid
            w, d = float(p["width"]), float(p["depth"])
            hole = box(c.x - w / 2, c.y - d / 2, c.x + w / 2, c.y + d / 2)
            turn = _alignment(poly, str(p["align"]), float(p["cplane_deg"])) + float(p["angle"])
            if turn % 360:  # a puncture placed before v1.0.1 has no turn, so it stays as it was
                hole = affinity.rotate(hole, turn, origin=(c.x, c.y))
            if not poly.buffer(-1.0).contains(hole):
                raise VerbError("the light well does not fit inside this mass with 1 m to spare")
            out.append(_mass(m, m.id, poly.difference(hole), f, m.base_m, ftf, tag))
            turned = f", turned {turn % 360:.4g} degrees" if turn % 360 else ""
            notes.append(f"{m.id}: light well {w:g} x {d:g} m through all storeys{turned}")
        elif verb == "taper":
            step, start = float(p["step"]), max(1, int(p["from_storey"]))
            current = poly
            k0 = 0
            levels = []
            for k in range(f):
                if k >= start:
                    current = current.difference(_band(poly, p["side"], step * (k - start + 1)))
                levels.append(current)
            # Group consecutive storeys with the same plan into one mass.
            i = 0
            while i < f:
                j = i
                while j + 1 < f and levels[j + 1].equals(levels[i]):
                    j += 1
                for q in _pieces(levels[i]):
                    out.append(
                        _mass(m, f"{m.id}.t{k0}", q, j - i + 1, m.base_m + i * ftf, ftf, tag)
                    )
                    k0 += 1
                i = j + 1
            notes.append(
                f"{m.id}: stepped back {step:g} m per storey from storey {start + 1} on "
                f"the {p['side']} side"
            )
        elif verb == "array":
            n = max(1, int(p["count"]))
            dx, dy = _rect_dir(poly, p["direction"])
            x0, y0, x1, y1 = poly.bounds
            pitch = (x1 - x0 if dx else y1 - y0) + float(p["gap"])
            out.append(m)
            for i in range(1, n):
                q = affinity.translate(poly, dx * pitch * i, dy * pitch * i)
                out.append(_mass(m, f"{m.id}.r{i}", q, f, m.base_m, ftf, tag))
            notes.append(
                f"{m.id}: {n} in a row to the {p['direction']}, {float(p['gap']):g} m apart"
            )
    return _unique_ids(keep, out), "; ".join(notes) + "."


def _cut_neighbours(
    keep: list[Mass], cutter: Polygon, z_cut: float, ftf: float, tag: str
) -> tuple[list[Mass], list[str]]:
    """Take `cutter` out of every other mass it reaches, from height z_cut up."""
    out, notes = [], []
    for n in keep:
        poly = to_polygon(n.footprint)
        top = n.base_m + n.height_m
        if n.solid is not None or top <= z_cut + 1e-6 or poly.intersection(cutter).area < 0.01:
            out.append(n)
            continue
        if n.locked:
            out.append(n)
            notes.append(f"{n.id} is locked, so its part of the corner stays")
            continue
        below = max(0, round((z_cut - n.base_m) / ftf))
        out += _split_vertical(n, poly, poly.difference(cutter), n.floors - below, ftf, tag)
        notes.append(f"{n.id}: its part of the corner cut too")
    return out, notes


def _unique_ids(keep: list[Mass], new: list[Mass]) -> list[Mass]:
    """New masses get ids that no other mass uses (a verb applied twice must not collide)."""
    used = {m.id for m in keep}
    out = list(keep)
    for m in new:
        mid, n = m.id, 1
        while mid in used:
            n += 1
            mid = f"{m.id}~{n}"
        used.add(mid)
        out.append(m if mid == m.id else m.model_copy(update={"id": mid}))
    return out


def _split_vertical(
    m: Mass, poly: Polygon, cut: Polygon, storeys: int, ftf: float, tag: str
) -> list[Mass]:
    """Keep the full plan for the lower storeys and the cut plan for the top `storeys`
    (0 or all storeys means the cut runs the full height)."""
    f = m.floors
    k = f if storeys <= 0 or storeys >= f else storeys
    out = []
    if f - k > 0:
        out.append(_mass(m, m.id, poly, f - k, m.base_m, ftf, m.created_by))
    for i, q in enumerate(_pieces(cut)):
        out.append(_mass(m, f"{m.id}.{tag[0]}{i}", q, k, m.base_m + (f - k) * ftf, ftf, tag))
    if not out:
        raise VerbError("the cut removes the whole mass")
    return out


def catalogue() -> list[dict]:
    return [
        {
            "name": v.name,
            "group": v.group,
            "multi": v.multi,
            "summary": v.summary,
            "params": {k: {"default": d, "help": h} for k, (d, h) in v.params.items()},
        }
        for v in CATALOGUE
    ]
