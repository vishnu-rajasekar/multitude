"""NYC zoning limits and the 3D zoning envelope for one lot (R6 and R7 districts).

Source: NYC Zoning Resolution as amended by City of Yes for Housing Opportunity, sections last
amended 5 Dec 2024, read from zr.planning.nyc.gov on 28 Oct 2026:
  23-22   maximum floor area ratio, R6 to R12
  23-322  front yards, R6 to R12 (none required)
  23-335  side yards, R6 to R12 (none required for multi-family)
  23-342  rear yards (interior lots)
  23-362  maximum lot coverage, R6 to R12
  23-432  base heights and maximum building heights, R6 to R12
  23-433  setbacks above the base height
Every limit carries its section. Values are read from the text by Claude and have not been checked
by a zoning professional; the app labels them that way.

What is deliberately not encoded (listed in every result): street wall location (23-431), eligible
site and large site rules (23-434), towers, rear yard equivalents on through lots (23-343),
shallow lot reductions, permitted obstructions, special districts, overlays, Mandatory Inclusionary
Housing areas, and the dwelling unit factor.

Street lines and street widths are not in the city lot data. They are measured from the lot
polygons: a lot edge with no lot behind it faces a street, and the street width is the distance
across to the next lot. That is the right-of-way between lot lines, which is what the Zoning
Resolution means by street width, but it is a measurement from our data, not the official map.
"""

from __future__ import annotations

import math

import numpy as np
import shapely
from shapely.geometry import LineString, MultiPoint, Point, Polygon

from .contracts import EnvelopeTier, StreetEdge, ZoningAnalysis, ZoningLimit
from .geometry import polygons, to_rings

ADAPTER_VERSION = "zoning/0.5.0"  # 0.5: yards and setbacks offset a gently bent lot line as one
ZR_AS_OF = "Zoning Resolution, sections last amended 5 Dec 2024 (City of Yes), read 28 Oct 2026"
FT = 0.3048
WIDE_STREET_FT = 75.0  # ZR 12-10: a wide street is 75 feet or more wide
NEAR_WIDE_FT = 100.0  # "within 100 feet of a wide street"
SETBACK_WIDE_FT = 10.0  # 23-433
SETBACK_NARROW_FT = 15.0
PROBE_M = 1.5  # how far outside an edge we look for a neighbouring lot
MAX_STREET_M = 60.0  # longest street width we search for

# 23-22 maximum residential FAR: (standard residences, qualifying affordable or senior housing)
FAR = {
    "R6A": (3.00, 3.90),
    "R6-wide": (3.00, 3.90),
    "R7B": (3.00, 3.90),
    "R6-narrow": (2.20, 3.90),
    "R6B": (2.00, 2.40),
    "R6D": (2.50, 3.00),
    "R7A": (4.00, 5.01),
    "R7-wide": (4.00, 5.01),
    "R7-narrow": (3.44, 5.01),
    "R7D": (4.66, 5.60),
    "R7X": (5.00, 6.00),
}
# 23-432 heights in feet: (min base, standard max base, standard max height,
#                          affordable max base, affordable max height)
HEIGHTS = {
    "R6A": (40, 65, 75, 65, 95),
    "R6-wide": (40, 65, 75, 65, 95),
    "R6-narrow": (30, 45, 55, 65, 85),
    "R6B": (30, 45, 55, 45, 65),
    "R6D": (30, 45, 65, 55, 75),
    "R7A": (40, 75, 85, 85, 115),
    "R7-wide": (40, 75, 85, 85, 115),
    "R7-narrow": (40, 65, 75, 85, 105),
    "R7B": (40, 65, 75, 65, 95),
    "R7D": (60, 85, 105, 95, 125),
    "R7X": (60, 95, 125, 105, 145),
}
# District names as they appear in PLUTO, to the row keys above. R6 and R7-1/R7-2 depend on
# whether the lot portion is within 100 ft of a wide street (23-22 and 23-432 footnotes).
SPLIT_BY_STREET = {"R6": "R6", "R7-1": "R7", "R7-2": "R7"}
FIXED = {
    "R6A": "R6A",
    "R6-1": "R6-wide",
    "R6B": "R6B",
    "R6D": "R6D",
    "R6-2": "R6D",
    "R7A": "R7A",
    "R7B": "R7B",
    "R7D": "R7D",
    "R7X": "R7X",
    "R7-3": "R7X",
}

NOT_ENCODED = [
    "Street wall location (23-431)",
    "Eligible and large site modifications (23-434) and towers (23-435)",
    "Rear yard equivalents on through lots (23-343) and shallow lot reductions",
    "Rear yards on corner-lot portions beyond 100 ft of a street (23-344): they depend on whether "
    "each neighbour's shared line is its rear or side lot line",
    "Permitted obstructions in yards and setbacks (23-311, 23-41)",
    "Special districts, commercial overlays and Mandatory Inclusionary Housing areas",
    "Dwelling unit factor (23-52) and recreation space (23-63)",
]


def supported(district: str | None) -> bool:
    return district in SPLIT_BY_STREET or district in FIXED


def _edges(poly: Polygon) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    ring = shapely.geometry.polygon.orient(poly, 1.0).exterior.coords
    return [(a, b) for a, b in zip(ring[:-1], ring[1:], strict=True) if math.dist(a, b) > 0.3]


def _outward(a, b) -> tuple[float, float]:
    L = math.dist(a, b)
    return ((b[1] - a[1]) / L, -(b[0] - a[0]) / L)  # right-hand normal of a CCW ring


WIDE_MARGIN_M = 1.0  # measurements this close to 75 ft are too uncertain to grant wide limits


def _wide(width: float | None) -> bool | None:
    """True only when clearly 75 ft or more; None when unknown or within the margin of it."""
    if width is None:
        return None
    w = WIDE_STREET_FT * FT
    if width >= w + WIDE_MARGIN_M:
        return True
    if width <= w - WIDE_MARGIN_M:
        return False
    return None


def street_edges(lot: Polygon, neighbours: list[Polygon]) -> list[StreetEdge]:
    """Lot edges with no lot directly behind them, with the measured distance across the street."""
    tree = shapely.STRtree(neighbours) if neighbours else None
    out = []
    for a, b in _edges(lot):
        nx, ny = _outward(a, b)
        L = math.dist(a, b)
        # Probe at several points so a short shared stretch does not hide a street frontage.
        probes = [
            (a[0] + (b[0] - a[0]) * t + nx * PROBE_M, a[1] + (b[1] - a[1]) * t + ny * PROBE_M)
            for t in (0.25, 0.5, 0.75)
        ]
        hits = 0
        if tree is not None:
            for p in probes:
                if len(tree.query(Point(p), predicate="intersects")):
                    hits += 1
        if hits >= 2:
            continue  # another lot is directly behind this edge: side or rear lot line
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        ray = LineString(
            [(mx + nx * 0.2, my + ny * 0.2), (mx + nx * MAX_STREET_M, my + ny * MAX_STREET_M)]
        )
        width = None
        if tree is not None:
            ds = [
                ray.intersection(neighbours[i]).distance(Point(mx, my))
                for i in tree.query(ray, predicate="intersects")
            ]
            ds = [d for d in ds if d > 0.3]
            width = min(ds) if ds else None
        out.append(
            StreetEdge(
                a=a,
                b=b,
                length_m=L,
                normal=(nx, ny),
                width_m=width,
                wide=_wide(width),
            )
        )
    return out


def _group_fronts(streets: list[StreetEdge]) -> list[list[StreetEdge]]:
    """Group street edges into frontages that face roughly the same way."""
    groups: list[list[StreetEdge]] = []
    for s in sorted(streets, key=lambda s: -s.length_m):
        for g in groups:
            n = g[0].normal
            if n[0] * s.normal[0] + n[1] * s.normal[1] > math.cos(math.radians(35)):
                g.append(s)
                break
        else:
            groups.append([s])
    return [g for g in groups if sum(s.length_m for s in g) >= 3.0]


def lot_kind(fronts: list[list[StreetEdge]]) -> str:
    if not fronts:
        return "unknown"
    if len(fronts) == 1:
        return "interior"
    n1, n2 = fronts[0][0].normal, fronts[1][0].normal
    dot = n1[0] * n2[0] + n1[1] * n2[1]
    return "through" if dot < -0.8 and len(fronts) == 2 else "corner"


def _band(edges: list[StreetEdge], depth: float, lot: Polygon | None = None) -> Polygon:
    """Area within `depth` of the given edges, on the lot side, as a rectangle for each edge.

    Given the lot, for a yard or setback, connected edges are also offset as one line. Alone, the
    rectangles splay apart where the lot line bends a little, leaving thin slivers of buildable
    land inside the yard. Where the line ends at a slightly skewed lot line, the band runs straight
    on to meet it. Both can reach slightly past the true distance, which is the stricter reading
    for what may be built. So they are for limits only: a band that grants something, such as the
    wide-street portions, passes no lot and stays exact (review round 18: joins there added floor
    area). Sharp corners are never joined, as the mitre would run far past the distance.
    """
    parts = []
    if lot is not None:
        ring = list(shapely.geometry.polygon.orient(lot, 1.0).exterior.coords)[:-1]
        at = {tuple(p): i for i, p in enumerate(ring)}
        starts = {tuple(e.a): e for e in edges}
        ends = {tuple(e.b) for e in edges}

        def neighbour(v, step: int):
            """The next lot corner along the ring, and the corner after it if this one is so close
            that `_edges` leaves out the edge between them."""
            i = at.get(tuple(v))
            if i is None:
                return None, None
            w = ring[(i + step) % len(ring)]
            return w, ring[(i + 2 * step) % len(ring)] if math.dist(v, w) <= 0.3 else None

        def reach_side(v, n, step: int) -> None:
            w, _ = neighbour(v, step)
            side = math.dist(v, w) if w else 0.0
            if side < 1e-6:
                return
            ux, uy = (w[0] - v[0]) / side, (w[1] - v[1]) / side
            inward = -(ux * n[0] + uy * n[1])
            if inward < 0.85 or depth / inward > side:  # too skewed, or not a plain end of a band
                return
            tip = (v[0] + ux * depth / inward, v[1] + uy * depth / inward)
            parts.append(Polygon([v, (v[0] - n[0] * depth, v[1] - n[1] * depth), tip]).buffer(0))

        for e in edges:
            w, beyond = neighbour(e.a, -1)
            before = w is not None and (tuple(e.a) in ends or (beyond and tuple(w) in ends))
            if not before:
                reach_side(e.a, e.normal, -1)
            w, beyond = neighbour(e.b, 1)
            after = starts.get(tuple(e.b)) or (starts.get(tuple(w)) if beyond else None)
            if after is None:
                reach_side(e.b, e.normal, 1)
                continue
            n1, n2 = e.normal, after.normal
            if n1[0] * n2[0] + n1[1] * n2[1] < 0.7:  # more than a 45 degree turn: a real corner
                continue
            turn = 1 + n1[0] * n2[0] + n1[1] * n2[1]
            u, v = e.b, after.a
            tip = (u[0] - (n1[0] + n2[0]) / turn * depth, u[1] - (n1[1] + n2[1]) / turn * depth)
            parts.append(MultiPoint([u, v, (u[0] - n1[0] * depth, u[1] - n1[1] * depth), tip,
                                     (v[0] - n2[0] * depth, v[1] - n2[1] * depth)]).convex_hull)
    for e in edges:
        nx, ny = e.normal
        a, b = e.a, e.b
        parts.append(
            Polygon(
                [
                    a,
                    b,
                    (b[0] - nx * depth, b[1] - ny * depth),
                    (a[0] - nx * depth, a[1] - ny * depth),
                ]
            )
        )
    return shapely.union_all(parts) if parts else Polygon()


def _rear_edges(lot: Polygon, fronts: list[list[StreetEdge]]) -> list[StreetEdge]:
    """Lot lines opposite the single frontage of an interior lot."""
    n = fronts[0][0].normal
    out = []
    for a, b in _edges(lot):
        o = _outward(a, b)
        if o[0] * n[0] + o[1] * n[1] < -0.7:
            out.append(
                StreetEdge(a=a, b=b, length_m=math.dist(a, b), normal=o, width_m=None, wide=None)
            )
    return out


def analyse(
    bbl: str,
    district: str | None,
    lot: Polygon,
    neighbours: list[Polygon],
    track: str = "standard",
    optimistic: bool = False,
) -> ZoningAnalysis:
    """Zoning limits and envelope for one lot.

    By default uncertain data takes the stricter reading. With `optimistic=True` it takes the
    most permissive plausible one (uncertain widths are wide; an edge with nothing across is a
    street for lot type and yards but gets no setback). The permissive analysis is kept beside
    the strict one, so a check can tell a definite failure from one that depends only on the
    uncertain data (review round 5).
    """
    aff = track == "qualifying_affordable"
    all_edges = street_edges(lot, neighbours)
    if optimistic:
        all_edges = [
            e.model_copy(update={"wide": True}) if e.wide is None else e for e in all_edges
        ]
        confirmed = all_edges
        streets = [e for e in all_edges if e.width_m is not None]  # setbacks
    else:
        # Only edges with a lot found across them count as confirmed streets. An edge with
        # nothing across may be a street or missing data: it still gets street setbacks (the
        # stricter reading) but it may not change the lot type or remove a yard (round 4).
        confirmed = [e for e in all_edges if e.width_m is not None]
        streets = all_edges
    fronts = _group_fronts(confirmed)
    kind = lot_kind(fronts)
    base = dict(
        bbl=bbl,
        district=district,
        track=track,
        lot_kind=kind,
        streets=streets,
        optimistic=optimistic,
        adapter_version=ADAPTER_VERSION,
        as_of=ZR_AS_OF,
        not_encoded=NOT_ENCODED,
        lot_area_m2=lot.area,
    )
    if not supported(district):
        return ZoningAnalysis(
            **base,
            supported=False,
            limits=[],
            envelope=[],
            portions=[],
            max_floor_area_m2=None,
            notes=[f"{district}: rules not encoded yet (pilot covers R6 and R7 districts)."],
        )

    notes = []
    complete = True
    # Split the lot into portions within 100 ft of a wide street and beyond, where it matters.
    wide_edges = [s for s in confirmed if s.wide]
    unconfirmed = [s for s in all_edges if s.width_m is None]
    near = [s for s in all_edges if s.width_m is not None and s.wide is None]
    if unconfirmed:
        complete = False
        notes.append(
            f"{len(unconfirmed)} edge(s) with no lot across within {MAX_STREET_M:.0f} m: maybe a "
            "street, maybe missing data. They get street setbacks but do not change the lot "
            "type or remove yards. Confirm against the City Map."
        )
    if near:
        complete = False
        notes.append(
            f"{len(near)} street(s) measured within {WIDE_MARGIN_M:g} m of the 75 ft wide-street "
            "threshold: treated as narrow (lower limits) until confirmed against the City Map."
        )
    if district in SPLIT_BY_STREET:
        stem = SPLIT_BY_STREET[district]
        near = lot.intersection(_band(wide_edges, NEAR_WIDE_FT * FT)) if wide_edges else Polygon()
        far_part = lot.difference(near)
        portions = [(f"{stem}-wide", near), (f"{stem}-narrow", far_part)]
    else:
        portions = [(FIXED[district], lot)]
    portions = [(k, p) for k, p in portions if p.area > 1.0]

    # Rear yard (23-342): interior lots only, 20 ft up to 75 ft high and 30 ft above, for lots
    # 40 ft wide or more. Narrower lots need 30 ft throughout.
    rear_low = rear_high = Polygon()
    rear_note = "Not required: " + kind + " lot (23-342 applies to interior lots)."
    if kind == "interior":
        rears = _rear_edges(lot, fronts)
        width = sum(s.length_m for s in fronts[0])
        d_low = 30 * FT if width < 40 * FT else 20 * FT
        rear_low = lot.intersection(_band(rears, d_low, lot))
        rear_high = lot.intersection(_band(rears, 30 * FT, lot))
        rear_note = (
            f"{d_low / FT:.0f} ft along {len(rears)} rear lot line(s) up to 75 ft, 30 ft above."
        )
    elif kind == "through":
        complete = False
        notes.append(
            "Through lot: rear yard equivalent (23-343) not encoded; no rear yard applied."
        )
    elif kind == "unknown":
        complete = False
        notes.append(
            "No street frontage found from the lot data, so yards and setbacks are not applied."
        )

    limits: list[ZoningLimit] = []
    tiers: list[EnvelopeTier] = []
    height_portions: list[dict] = []
    max_fa = 0.0
    portion_out = []
    for key, part in portions:
        far = FAR[key][1 if aff else 0]
        mb, sb, sh, ab, ah = HEIGHTS[key]
        max_base = (ab if aff else sb) * FT
        max_h = (ah if aff else sh) * FT
        max_fa += far * part.area
        portion_out.append({"rules": key, "area_m2": part.area, "far": far})
        height_portions.append(
            {
                "rules": key,
                "parts": [to_rings(q) for q in polygons(part) if q.area > 1.0],
                "min_base_m": mb * FT,
                "max_base_m": max_base,
            }
        )
        ft = {"min_base": mb, "max_base": ab if aff else sb, "max_height": ah if aff else sh}
        limits += [
            ZoningLimit(
                key="far",
                label="Maximum FAR",
                value=far,
                unit="ratio",
                section="23-22",
                portion=key,
            ),
            ZoningLimit(
                key="min_base",
                label="Minimum base height",
                value=mb * FT,
                unit="m",
                section="23-432",
                portion=key,
                note=f"{ft['min_base']} ft",
            ),
            ZoningLimit(
                key="max_base",
                label="Maximum base height",
                value=max_base,
                unit="m",
                section="23-432",
                portion=key,
                note=f"{ft['max_base']} ft",
            ),
            ZoningLimit(
                key="max_height",
                label="Maximum building height",
                value=max_h,
                unit="m",
                section="23-432",
                portion=key,
                note=f"{ft['max_height']} ft",
            ),
        ]
        # Envelope tiers for this portion. Breaks at the base height (setback starts) and at
        # 75 ft (deeper rear yard starts). Each tier is the portion minus what applies there.
        # The setback is measured from each street wall: 10 ft on wide streets, 15 ft on narrow.
        street_band = shapely.union_all(
            [
                _band([e for e in streets if e.wide], SETBACK_WIDE_FT * FT, lot),
                _band([e for e in streets if not e.wide], SETBACK_NARROW_FT * FT, lot),
            ]
        )
        zs = sorted({0.0, max_base, 75 * FT, max_h})
        zs = [z for z in zs if z <= max_h + 1e-9]
        for z0, z1 in zip(zs[:-1], zs[1:], strict=True):
            rear = rear_high if z0 >= 75 * FT - 1e-9 else rear_low
            band = street_band if z0 >= max_base - 1e-9 else Polygon()
            fp = part.difference(rear).difference(band)
            for poly in polygons(fp):
                if poly.area > 1.0:
                    tiers.append(
                        EnvelopeTier(footprint=to_rings(poly), base_m=z0, top_m=z1, rules=key)
                    )

    for wide, ft_ in ((True, SETBACK_WIDE_FT), (False, SETBACK_NARROW_FT)):
        n = sum(1 for e in streets if bool(e.wide) == wide)
        if n:
            limits.append(
                ZoningLimit(
                    key="setback",
                    label=f"Setback above base, {'wide' if wide else 'narrow'} street",
                    value=ft_ * FT,
                    unit="m",
                    section="23-433",
                    note=f"{ft_:.0f} ft from {n} street wall(s)",
                )
            )
    cov, cov_note = 0.8, "80% interior and through lots"
    coverage_portions = [
        {"label": f"{kind} lot", "limit": 0.8, "parts": [to_rings(q) for q in polygons(lot)]}
    ]
    if kind == "corner":
        # ZR 12-10: the corner lot portion is bounded by the two street lines and lines 100 ft
        # from them. Only that portion gets 100% coverage and no rear yard; the rest is
        # treated as interior (80%), and its rear yard rules (23-344) are not encoded.
        a, b = fronts[0], fronts[1]
        corner = lot.intersection(_band(a, NEAR_WIDE_FT * FT)).intersection(
            _band(b, NEAR_WIDE_FT * FT)
        )
        rest = lot.area - corner.area
        cov = (corner.area + 0.8 * rest) / lot.area
        # Each portion is checked on its own: unused corner coverage may not be spent elsewhere.
        coverage_portions = [
            {
                "label": "corner portion",
                "limit": 1.0,
                "parts": [to_rings(q) for q in polygons(corner) if q.area > 1.0],
            },
            {
                "label": "rest of the lot",
                "limit": 0.8,
                "parts": [to_rings(q) for q in polygons(lot.difference(corner)) if q.area > 1.0],
            },
        ]
        cov_note = (
            f"100% on the corner portion ({corner.area:.0f} m2, within 100 ft of both "
            f"streets), 80% on the rest ({rest:.0f} m2)"
        )
        if rest > 1.0:
            complete = False
            notes.append(
                f"{rest:.0f} m2 of this corner lot lies more than 100 ft from one of its streets. "
                "It is treated as interior for coverage, but its rear yard rules (23-344) are not "
                "encoded, so the envelope is only an outer bound there."
            )
    if optimistic and unconfirmed:
        # Which edges are streets decides where a corner portion lies, and any part of the lot
        # could be one. The only bound that covers every reading is 100% (review round 6).
        coverage_portions = [
            {
                "label": "any part (frontage unconfirmed)",
                "limit": 1.0,
                "parts": [to_rings(q) for q in polygons(lot)],
            }
        ]
    limits += [
        ZoningLimit(
            key="coverage",
            label=f"Maximum lot coverage ({kind} lot)",
            value=cov,
            unit="ratio",
            section="23-362, 12-10",
            note=cov_note,
        ),
        ZoningLimit(
            key="rear_yard",
            label="Rear yard",
            value=None if kind != "interior" else 20 * FT,
            unit="m",
            section="23-342",
            note=rear_note,
            applies="applied" if kind == "interior" else "not_applicable",
        ),
        ZoningLimit(
            key="front_yard",
            label="Front yard",
            value=None,
            unit="m",
            section="23-322",
            note="None required in R6 to R12",
            applies="not_applicable",
        ),
        ZoningLimit(
            key="side_yard",
            label="Side yards",
            value=None,
            unit="m",
            section="23-335",
            note="None required for multi-family; if provided, at least 5 ft wide",
            applies="not_applicable",
        ),
    ]
    vol = sum(Polygon(t.footprint[0], t.footprint[1:]).area * (t.top_m - t.base_m) for t in tiers)
    return ZoningAnalysis(
        **base,
        supported=True,
        limits=limits,
        envelope=tiers,
        portions=portion_out,
        max_floor_area_m2=max_fa,
        envelope_volume_m3=vol,
        notes=notes,
        complete=complete,
        height_portions=height_portions,
        coverage_portions=[c for c in coverage_portions if c["parts"]],
        permissive=None
        if (complete or optimistic)
        else analyse(bbl, district, lot, neighbours, track, optimistic=True),
    )


def envelope_at(z: float, za: ZoningAnalysis) -> Polygon:
    """The envelope's plan at height z (union of the tiers that span it)."""
    ps = [
        Polygon(t.footprint[0], t.footprint[1:])
        for t in za.envelope
        if t.base_m - 1e-6 <= z < t.top_m - 1e-6
    ]
    return shapely.union_all(ps) if ps else Polygon()


def _plan_at(masses: list[tuple[Polygon, float, float]], z: float) -> Polygon:
    ps = [p for p, b, t in masses if b - 1e-6 <= z < t - 1e-6]
    return shapely.union_all(ps) if ps else Polygon()


def setback_issues(masses: list[tuple[Polygon, float, float]], za: ZoningAnalysis) -> list[str]:
    """Upper storeys must step back from the base wall below them (23-433), wall by wall.

    Along every street edge, at stations 1 m apart, look straight into the lot. The base wall is
    the first wall met below the minimum base height of that part of the lot; the upper wall is
    the first wall met above its maximum base height. The upper wall must stand at least
    max(setback, base-wall recess + 7 ft) from the street line: 10 ft or 15 ft, reduced one foot
    for each foot the base wall is recessed, never less than 7 ft from it. Walls more than 50 ft
    from the street line need no setback. Done per station so separate walls and separate zoning
    portions are judged on their own (review round 5).
    """
    if not masses or not za.height_portions:
        return []
    portions = [
        (Polygon(r[0], r[1:]), hp["min_base_m"], hp["max_base_m"])
        for hp in za.height_portions
        for r in hp["parts"]
    ]
    tops = max(t for _, _, t in masses)
    if tops <= min(mx for _, _, mx in portions) + 1e-6:
        return []  # nothing rises above any base height: no setback can be due
    plans: dict[float, Polygon] = {}

    def plan_at(z: float) -> Polygon:  # cached: the same few heights are asked at every station
        if z not in plans:
            plans[z] = _plan_at(masses, z)
        return plans[z]

    issues = []
    reach = 50 * FT
    for e in za.streets:
        line = LineString([e.a, e.b])
        s_req = (SETBACK_WIDE_FT if e.wide else SETBACK_NARROW_FT) * FT
        nx, ny = -e.normal[0], -e.normal[1]  # into the lot
        # Stations: every metre, plus every point where a wall corner projects onto the street
        # line (just either side of it) and halfway between those points. Between two such
        # points no wall begins or ends, so a wall narrower than a metre cannot slip between
        # stations (review round 6).
        L = line.length
        n = max(1, int(L))
        ux, uy = (e.b[0] - e.a[0]) / L, (e.b[1] - e.a[1]) / L
        corners = np.vstack(
            [np.asarray(p.exterior.coords) for p, _, _ in masses]
            + [np.asarray(r.coords) for p, _, _ in masses for r in p.interiors]
        )
        proj = ((corners[:, 0] - e.a[0]) * ux + (corners[:, 1] - e.a[1]) * uy) / L
        proj = np.unique(proj[(proj > 0) & (proj < 1)])
        eps = 0.02 / L
        t = np.unique(
            np.clip(
                np.concatenate(
                    [
                        (np.arange(n) + 0.5) / n,
                        proj - eps,
                        proj + eps,
                        (proj[:-1] + proj[1:]) / 2 if len(proj) > 1 else np.zeros(0),
                    ]
                ),
                1e-6,
                1 - 1e-6,
            )
        )
        n = len(t)
        px = e.a[0] + (e.b[0] - e.a[0]) * t
        py = e.a[1] + (e.b[1] - e.a[1]) * t
        pts = shapely.points(px, py)
        rays = shapely.linestrings(
            np.stack(
                [np.column_stack([px, py]), np.column_stack([px + nx * reach, py + ny * reach])],
                axis=1,
            )
        )
        # Which zoning portion each station looks into (its base heights).
        mn = np.full(n, np.nan)
        mx = np.full(n, np.nan)
        for poly, lo, hi in portions:
            inside = shapely.contains_xy(poly, px + nx * 0.3, py + ny * 0.3)
            mn[inside], mx[inside] = lo, hi
        worst = None
        for lo, hi in {(a, b) for a, b in zip(mn, mx, strict=True) if not np.isnan(a)}:
            sel = (mn == lo) & (mx == hi)
            if tops <= hi + 1e-6:
                continue
            base_hit = shapely.intersection(rays[sel], plan_at(lo - 0.01))
            recess = np.where(
                shapely.is_empty(base_hit), np.nan, shapely.distance(pts[sel], base_hit)
            )
            need = np.where(np.isnan(recess), s_req, np.maximum(s_req, recess + 7 * FT))
            for z in sorted({hi + 0.01, *[b + 0.01 for _, b, _ in masses if b > hi]}):
                up = plan_at(z)
                if up.is_empty:
                    continue
                hit = shapely.intersection(rays[sel], up)
                gap = np.where(shapely.is_empty(hit), np.inf, shapely.distance(pts[sel], hit))
                short = need - gap
                k = int(np.argmax(short))
                if short[k] > 0.05 and (worst is None or short[k] > worst[0]):
                    r = recess[k]
                    worst = (short[k], gap[k], need[k], None if np.isnan(r) else r, hi)
        if worst:
            _, gap, need, recess, hi = worst
            issues.append(
                f"upper wall {gap:.1f} m from a street line above {hi:.1f} m, needs {need:.1f} m"
                + (
                    ""
                    if recess is None
                    else f" (base wall {recess:.1f} m back; at least 7 ft step required)"
                )
            )
    return issues
