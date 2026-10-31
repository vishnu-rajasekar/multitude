"""Small planar geometry helpers in local metres. Shapely does the heavy lifting."""

from __future__ import annotations

import math

import shapely
from shapely import affinity
from shapely.geometry import MultiPolygon, Polygon, shape
from shapely.geometry.polygon import orient

from .contracts import Facing, PolygonRings

TOL = 0.01  # metres. Geometry tolerance for comparisons and cleanup.


def to_polygon(rings: PolygonRings) -> Polygon:
    return Polygon(rings[0], rings[1:])


PRECISION = 1e-4  # metres. Coordinates are snapped to this grid when stored.


def snap(poly: Polygon) -> Polygon:
    """Snap to the storage grid. set_precision always returns valid geometry."""
    parts = polygons(shapely.set_precision(poly, PRECISION))
    return max(parts, key=lambda p: p.area) if parts else Polygon()


def _canonical(ring) -> list:
    """Start a closed ring at its lowest-left point, keeping its direction. Snapping alone moved
    the start point by one vertex on every pass, so the same shape gave different rings (and
    different option ids) each time it was saved (found in review round 4 follow-up)."""
    pts = list(ring.coords)[:-1]
    if not pts:
        return []
    k = min(range(len(pts)), key=lambda i: (pts[i][0], pts[i][1]))
    pts = pts[k:] + pts[:k]
    return pts + [pts[0]]


def same_footprint(a: PolygonRings, b: PolygonRings, tol: float = 1e-6) -> bool:
    """Same plan, whatever ring start point or direction (review round 5: saved projects from
    before the canonical ring start must still pass their lock checks)."""
    pa, pb = to_polygon(a), to_polygon(b)
    return pa.normalize().equals_exact(pb.normalize(), tol)


def to_rings(poly: Polygon) -> PolygonRings:
    poly = snap(poly)
    return [_canonical(poly.exterior)] + [_canonical(i) for i in poly.interiors]


def union_touching(polys):
    """Union of footprints where walls closer than TOL count as touching.

    Coordinates are stored on a 0.1 mm grid, so two wings that meet in theory can end up a hair
    apart. A TOL closing (grow, then shrink, square corners) joins them without changing areas
    measurably, so courts stay enclosed and no false walls appear between touching masses.
    """
    from shapely.ops import unary_union

    u = unary_union(list(polys))
    if u.is_empty:
        return u
    return u.buffer(TOL, join_style="mitre").buffer(-TOL, join_style="mitre")


def from_geojson(geom: dict) -> Polygon:
    g = shape(geom)
    if isinstance(g, MultiPolygon):
        g = max(g.geoms, key=lambda p: p.area)
    return g


def polygons(geom) -> list[Polygon]:
    """Flatten any shapely result into a list of non-empty polygons."""
    if geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom]
    if hasattr(geom, "geoms"):
        return [p for g in geom.geoms for p in polygons(g)]
    return []


def clean_outline(poly: Polygon, min_turn_deg: float = 3.0) -> Polygon:
    """Counter-clockwise exterior, no holes, near-collinear vertices removed.

    Used for the buildable outline only. Never applied to the legal site boundary itself.
    """
    p = orient(Polygon(poly.exterior), 1.0).simplify(0.2)
    pts = list(p.exterior.coords)[:-1]
    changed = True
    while changed and len(pts) > 3:
        changed = False
        for i in range(len(pts)):
            a, b, c = pts[i - 1], pts[i], pts[(i + 1) % len(pts)]
            v1 = (b[0] - a[0], b[1] - a[1])
            v2 = (c[0] - b[0], c[1] - b[1])
            ang = abs(math.degrees(math.atan2(v1[0] * v2[1] - v1[1] * v2[0],
                                              v1[0] * v2[0] + v1[1] * v2[1])))
            if ang < min_turn_deg or math.hypot(*v1) < 0.5:
                pts.pop(i)
                changed = True
                break
    return orient(Polygon(pts), 1.0)


def trim_corners(poly: Polygon, max_cut_m2: float = 1.5) -> Polygon:
    """Take out small jogs and corners of an outer wall, only ever cutting inward, so the result
    stays inside whatever limit the plan was already inside. A courtyard ring is left as it is."""
    ring = list(orient(Polygon(poly.exterior), 1.0).exterior.coords)[:-1]
    holes = [list(r.coords) for r in poly.interiors]
    best = Polygon(ring, holes)
    while len(ring) > 4:
        cuts = []
        for i, b in enumerate(ring):
            a, c = ring[i - 1], ring[(i + 1) % len(ring)]
            cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
            chord = math.dist(a, c)
            # Corners that stick out cut inward. A corner that turns in would move the wall outward,
            # so it goes only when that is under a millimetre, which is coordinate noise.
            if (cross > 0 and cross / 2 <= max_cut_m2) or (chord and abs(cross) / chord < 0.001):
                cuts.append((abs(cross), i))
        for _, i in sorted(cuts):
            trial = Polygon(ring[:i] + ring[i + 1:], holes)
            if trial.is_valid:
                ring = ring[:i] + ring[i + 1:]
                best = trial
                break
        else:
            break
    return best


def facing_of(dx: float, dy: float) -> Facing:
    """Compass facing of the outward normal of a counter-clockwise edge (dx, dy).

    Local y is EPSG:32118 grid north. Grid convergence at the site is about 0.08 degrees,
    which we ignore.
    """
    nx, ny = dy, -dx  # right-hand normal points outward for a CCW ring
    ang = math.degrees(math.atan2(nx, ny)) % 360  # 0 = north, clockwise
    return ("N", "E", "S", "W")[int(((ang + 45) % 360) // 90)]


def mitre_inset(poly: Polygon, d: float) -> list[tuple[float, float]] | None:
    """Inset a CCW polygon by d with mitred corners, keeping one inner vertex per outer vertex.

    Returns None when the inset is not a valid simple polygon (site too small for this depth).
    """
    pts = list(poly.exterior.coords)[:-1]
    n = len(pts)
    lines = []
    for i in range(n):
        (x1, y1), (x2, y2) = pts[i], pts[(i + 1) % n]
        L = math.hypot(x2 - x1, y2 - y1)
        nx, ny = -(y2 - y1) / L, (x2 - x1) / L  # inward (left) normal
        lines.append(((x1 + nx * d, y1 + ny * d), (x2 - x1, y2 - y1)))
    inner = []
    for i in range(n):
        (p, r), (q, s) = lines[i - 1], lines[i]
        cross = r[0] * s[1] - r[1] * s[0]
        if abs(cross) < 1e-9:
            return None
        t = ((q[0] - p[0]) * s[1] - (q[1] - p[1]) * s[0]) / cross
        inner.append((p[0] + t * r[0], p[1] + t * r[1]))
    ip = Polygon(inner)
    flipped = orient(ip, 1.0).exterior.coords[:] != ip.exterior.coords[:]
    if not ip.is_valid or ip.area <= TOL or flipped:
        return None
    if not poly.contains(ip):
        return None
    return inner


def long_axis_deg(poly: Polygon) -> float:
    """Angle (degrees from +x) of the long side of the minimum rotated rectangle."""
    rect = list(poly.minimum_rotated_rectangle.exterior.coords)
    edges = [(rect[i + 1][0] - rect[i][0], rect[i + 1][1] - rect[i][1]) for i in range(2)]
    dx, dy = max(edges, key=lambda e: math.hypot(*e))
    return math.degrees(math.atan2(dy, dx))


def rotate(geom, deg: float):
    return affinity.rotate(geom, deg, origin=(0, 0))


def mass_depth(poly: Polygon) -> float:
    """Floorplate depth: the plan's thickness, twice the radius of the largest circle inside it.

    Same as the short side for a rectangle; for an L, a ring around a court or any wing shape it
    is close to the wing's own depth, a little more at inside corners (a 10 m ring reads about
    11.7 m), which is where plans really are deepest. (Until 29 Oct this was the short side of
    the smallest rotated rectangle, which for a ring is the whole building's width.)
    """
    import shapely

    line = shapely.maximum_inscribed_circle(poly, tolerance=0.05)  # 5 cm: enough for a screen
    return 2 * line.length
