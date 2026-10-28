"""Bounded sun and shadow study.

What it computes:
  - Sun position with the NOAA General Solar Position equations (public domain, NOAA ESRL
    solar calculator). Geometric altitude, no atmospheric refraction.
  - Ground shadows of extruded masses on flat ground: union of each footprint swept along the
    shadow vector.
  - Direct sun hours on a grid of points over the site's open ground for selected days, with
    context buildings and the option's own masses as obstructions.

What it does not compute: radiation, daylight factor, glare, energy or comfort. Clear sky is
assumed (every daylight step counts as sunny); no weather file is used.

Time: local civil time America/New_York, sampled every STEP_MIN minutes.
North: EPSG:32118 grid north (about 0.08 degrees from true north at the site; ignored).
"""

from __future__ import annotations

import math
import time
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import Polygon
from shapely.ops import unary_union

from .contracts import Check, DesignOption, Metric, StudyRun
from .geometry import to_polygon

ADAPTER_VERSION = "solar/0.5.0"
TZ = ZoneInfo("America/New_York")
STEP_MIN = 15
GRID_M = 2.0
MIN_ALT_DEG = 0.0

DAYS = {
    "mar21": date(2026, 3, 21),
    "jun21": date(2026, 6, 21),
    "dec21": date(2026, 12, 21),
}


def _julian_day(dt_utc: datetime) -> float:
    return dt_utc.timestamp() / 86400.0 + 2440587.5


def sun_position(dt: datetime, lat: float, lon: float) -> tuple[float, float]:
    """(azimuth from north clockwise, altitude) in degrees. dt must be timezone aware."""
    dt_utc = dt.astimezone(UTC)
    T = (_julian_day(dt_utc) - 2451545.0) / 36525.0
    L0 = (280.46646 + T * (36000.76983 + T * 0.0003032)) % 360
    M = 357.52911 + T * (35999.05029 - 0.0001537 * T)
    e = 0.016708634 - T * (0.000042037 + 0.0000001267 * T)
    Mr = math.radians(M)
    C = (math.sin(Mr) * (1.914602 - T * (0.004817 + 0.000014 * T))
         + math.sin(2 * Mr) * (0.019993 - 0.000101 * T) + math.sin(3 * Mr) * 0.000289)
    omega = math.radians(125.04 - 1934.136 * T)
    app_long = math.radians(L0 + C - 0.00569 - 0.00478 * math.sin(omega))
    eps0 = 23 + (26 + (21.448 - T * (46.815 + T * (0.00059 - T * 0.001813))) / 60) / 60
    eps = math.radians(eps0 + 0.00256 * math.cos(omega))
    decl = math.asin(math.sin(eps) * math.sin(app_long))
    y = math.tan(eps / 2) ** 2
    L0r = math.radians(L0)
    eot = 4 * math.degrees(
        y * math.sin(2 * L0r) - 2 * e * math.sin(Mr) + 4 * e * y * math.sin(Mr) * math.cos(2 * L0r)
        - 0.5 * y * y * math.sin(4 * L0r) - 1.25 * e * e * math.sin(2 * Mr))
    minutes = dt_utc.hour * 60 + dt_utc.minute + dt_utc.second / 60
    tst = (minutes + eot + 4 * lon) % 1440
    ha = math.radians(tst / 4 - 180)
    latr = math.radians(lat)
    cz = math.sin(latr) * math.sin(decl) + math.cos(latr) * math.cos(decl) * math.cos(ha)
    zen = math.acos(max(-1.0, min(1.0, cz)))
    alt = 90 - math.degrees(zen)
    denom = math.cos(latr) * math.sin(zen)
    if abs(denom) < 1e-12:
        az = 180.0
    else:
        ca = (math.sin(latr) * math.cos(zen) - math.sin(decl)) / denom
        az = math.degrees(math.acos(max(-1.0, min(1.0, ca))))
        az = (az + 180) % 360 if ha > 0 else (540 - az) % 360
    return az, alt


def shadow(footprint: Polygon, height: float, az: float, alt: float) -> Polygon:
    """Ground shadow of a vertical prism (flat ground), including the footprint itself.

    For a convex footprint the exact shadow is the convex hull of the footprint and its
    translated copy. Otherwise it is the union of the footprint, the copy and every edge's swept
    quad.
    """
    if alt <= 0 or height <= 0:
        return footprint
    L = height / math.tan(math.radians(alt))
    dx, dy = -L * math.sin(math.radians(az)), -L * math.cos(math.radians(az))
    moved = affinity.translate(footprint, dx, dy)
    hull = footprint.convex_hull
    if hull.area - footprint.area < 1e-6 * max(footprint.area, 1.0):
        return shapely.convex_hull(shapely.union(hull, moved))
    quads = []
    for ring in (footprint.exterior, *footprint.interiors):
        c = list(ring.coords)
        quads += [Polygon([a, b, (b[0] + dx, b[1] + dy), (a[0] + dx, a[1] + dy)])
                  for a, b in zip(c[:-1], c[1:], strict=True)]
    return unary_union([footprint, moved, *[q.buffer(0) for q in quads]])


def day_steps(day: date, lat: float, lon: float) -> list[tuple[datetime, float, float]]:
    """Daylight time steps as (local time, azimuth, altitude)."""
    out = []
    t = datetime(day.year, day.month, day.day, 0, 0, tzinfo=TZ)
    end = t + timedelta(days=1)
    while t < end:
        mid = t + timedelta(minutes=STEP_MIN / 2)
        az, alt = sun_position(mid, lat, lon)
        if alt > MIN_ALT_DEG:
            out.append((mid, az, alt))
        t += timedelta(minutes=STEP_MIN)
    return out


def grid_points(region: Polygon, spacing: float = GRID_M) -> np.ndarray:
    minx, miny, maxx, maxy = region.bounds
    xs = np.arange(minx + spacing / 2, maxx, spacing)
    ys = np.arange(miny + spacing / 2, maxy, spacing)
    gx, gy = np.meshgrid(xs, ys)
    gx, gy = gx.ravel(), gy.ravel()
    inside = shapely.contains_xy(region, gx, gy)
    return np.column_stack([gx[inside], gy[inside]])


def sun_hours_masked(points: np.ndarray, normals: np.ndarray,
                     blockers: list[tuple[Polygon, float]],
                     steps: list[tuple[datetime, float, float]]) -> np.ndarray:
    """Sun hours for points on walls: lit only when the sun is in front of the wall."""
    return sun_hours(points, blockers, steps, normals)


def sun_hours(points: np.ndarray, blockers: list[tuple],
              steps: list[tuple[datetime, float, float]],
              normals: np.ndarray | None = None) -> np.ndarray:
    """Direct sun hours per point. A point is lit when no blocker's shadow contains it.

    A blocker is (footprint, top) for a prism standing on the ground, or (footprint, top, base)
    for one raised off it. A raised prism's shadow is its footprint swept from the offset of its
    base to the offset of its top, so the ground under and beside it can be lit.

    Convex footprints (most buildings) are handled in one vectorised call per time step: their
    exact shadow is the convex hull of the footprint and its copy moved along the shadow vector.
    Other footprints (including any with holes) contribute their footprint and one
    parallelogram per edge of every ring.
    """
    hours = np.zeros(len(points))
    if len(points) == 0 or not steps:
        return hours
    pts = shapely.points(points)
    region = shapely.envelope(shapely.multipoints(points))
    polys = [b[0] for b in blockers]
    heights = np.array([b[1] for b in blockers], dtype=float)
    bases = np.array([b[2] if len(b) > 2 else 0.0 for b in blockers], dtype=float)
    dist = shapely.distance(region, polys) if polys else np.zeros(0)
    convex = np.array([p.convex_hull.area - p.area < 1e-6 * max(p.area, 1.0) for p in polys],
                      dtype=bool)
    rings = [np.asarray(p.exterior.coords)[:-1] for p in polys]
    # Every ring, holes included: a courtyard wall casts shade into its own court.
    all_rings = [[np.asarray(r.coords)[:-1] for r in (p.exterior, *p.interiors)] for p in polys]
    for _, az, alt in steps:
        cot = 1.0 / math.tan(math.radians(alt))
        reach = heights * cot
        start = bases * cot
        hit_idx = np.nonzero(dist <= reach + 1e-6)[0]
        shades = []
        cv = [i for i in hit_idx if convex[i]]
        if cv:
            sx, sy = -math.sin(math.radians(az)), -math.cos(math.radians(az))
            coords, index = [], []
            for k, i in enumerate(cv):
                c = rings[i]
                off0, off = np.array([sx, sy]) * start[i], np.array([sx, sy]) * reach[i]
                coords += [c + off0, c + off]
                index += [k] * (2 * len(c))
            hulls = shapely.convex_hull(shapely.multipoints(np.vstack(coords), indices=index))
            shades += list(hulls)
        nc = [i for i in hit_idx if not convex[i]]
        if nc:
            # A non-convex prism's shadow is its footprint plus every edge swept along the
            # shadow vector (each sweep is a parallelogram). Any shadow point lies in one of
            # these pieces, so they go into the index as they are, without a costly union.
            sx, sy = -math.sin(math.radians(az)), -math.cos(math.radians(az))
            quads = []
            for i in nc:
                off0, off = np.array([sx, sy]) * start[i], np.array([sx, sy]) * reach[i]
                for c in all_rings[i]:
                    a0, b0 = c + off0, np.roll(c, -1, axis=0) + off0
                    d = off - off0
                    quads.append(np.stack([a0, b0, b0 + d, a0 + d, a0], axis=1))
                shades.append(affinity.translate(polys[i], off0[0], off0[1]))
            shades += list(shapely.polygons(np.concatenate(quads)))
        lit = np.ones(len(points), dtype=bool)
        if normals is not None:  # wall points: the sun must be in front of the wall
            sun_xy = np.array([math.sin(math.radians(az)), math.cos(math.radians(az))])
            lit &= normals @ sun_xy > 1e-9
        if shades:
            hit = shapely.STRtree(shades).query(pts, predicate="intersects")[0]
            lit[hit] = False
        hours += lit * (STEP_MIN / 60)
    return hours


def run_solar(option: DesignOption, site: Polygon, context: list[tuple[Polygon, float | None]],
              lat: float, lon: float, input_hash: str, days: tuple[str, ...] = ("mar21",),
              baseline_cache: dict | None = None) -> StudyRun:
    t0 = time.perf_counter()
    # No fixed radius: every building in the study area is a candidate, and sun_hours keeps
    # each one whose shadow can reach the points at that sun angle (h / tan(altitude)).
    ctx = list(context)
    unknown_h = sum(1 for _, h in ctx if h is None)
    ctx_known = [(p, h) for p, h in ctx if h is not None]
    # Masses as solids with a bottom and a top: a lifted block shades the ground differently.
    own = [(to_polygon(m.footprint), m.base_m + m.height_m, m.base_m) for m in option.masses]
    footprint = unary_union([o[0] for o in own]) if own else Polygon()
    open_ground = site.difference(footprint)
    pts = grid_points(open_ground) if not open_ground.is_empty else np.zeros((0, 2))
    base_pts = grid_points(site)

    metrics, checks, data = [], [], {"grid_m": GRID_M, "days": {}}
    for key in days:
        steps = day_steps(DAYS[key], lat, lon)
        hrs = sun_hours(pts, ctx_known + own, steps)
        # The empty-site reference depends on everything below; any change gives a new key.
        cache_key = (key, ADAPTER_VERSION, STEP_MIN, GRID_M, round(lat, 6), round(lon, 6),
                     site.wkb_hex, hash(tuple((p.wkb, h) for p, h in ctx_known)))
        if baseline_cache is not None and cache_key in baseline_cache:
            base = baseline_cache[cache_key]
        else:
            base = sun_hours(base_pts, ctx_known, steps)
            if baseline_cache is not None:
                baseline_cache[cache_key] = base
        frac2 = float((hrs >= 2.0).mean()) if len(hrs) else None
        base2 = float((base >= 2.0).mean()) if len(base) else None
        label = DAYS[key].strftime("%d %b")
        metrics += [
            Metric(key=f"sun2h_{key}", label=f"Open ground with 2 h+ sun, {label}",
                   value=frac2, unit="ratio", kind="calculated",
                   note=f"{len(pts)} points at {GRID_M:.0f} m, {STEP_MIN} min steps, clear sky."),
            Metric(key=f"sun_mean_{key}", label=f"Mean direct sun on open ground, {label}",
                   value=float(hrs.mean()) if len(hrs) else None, unit="h", kind="calculated"),
            Metric(key=f"sun2h_empty_{key}", label=f"Empty site with 2 h+ sun, {label}",
                   value=base2, unit="ratio", kind="calculated",
                   note="Same method with only existing context. A reference, not a target."),
        ]
        data["days"][key] = {
            "date": DAYS[key].isoformat(), "steps": len(steps),
            "points": [[round(float(x), 2), round(float(y), 2), round(float(h), 2)]
                       for (x, y), h in zip(pts, hrs, strict=True)],
        }
        if key == "mar21":
            checks.append(Check(
                key="amenity_sun", label="Half the open ground gets 2 h of sun on 21 March",
                assessment="unassessed" if frac2 is None else ("pass" if frac2 >= 0.5 else "fail"),
                value=frac2, threshold=0.5, unit="ratio", kind="rule_of_thumb",
                basis="UK BRE 209 amenity guideline, used here only as a screen. "
                      "Not an NYC requirement.",
                explanation="Clear-sky geometric sun access. Open ground includes the court "
                            "and any yard; usability is not assessed."))
    if unknown_h:
        checks.append(Check(
            key="context_heights", label="All context heights known",
            assessment="fail", value=float(unknown_h), unit="buildings", kind="source",
            basis="NYC building footprints", explanation=f"{unknown_h} nearby buildings have no "
            "height and were left out, so shade may be underestimated."))
    if option.generated and option.masses:
        from .facade_sun import facade_sun  # imported here: facade_sun builds on this module

        fs = facade_sun(option, ctx, lat, lon, {"jun21": DAYS["jun21"], "dec21": DAYS["dec21"]})
        data["facade_sun"] = fs
        for day, d in fs["days"].items():
            label = DAYS[day].strftime("%d %b")
            for f, hrs in d["mean_h_by_facing"].items():
                metrics.append(Metric(
                    key=f"facade_sun_{f}_{day}", label=f"Sun on {f} walls, {label}", value=hrs,
                    unit="h", kind="calculated",
                    note=f"Mean direct sun on {f}-facing walls, area-weighted, with context and "
                         f"the option's own masses; {fs['points']} wall points, clear sky."))
    return StudyRun(
        study="solar", adapter_version=ADAPTER_VERSION, option_id=option.id,
        input_hash=input_hash, exec_state="ok", runtime_ms=(time.perf_counter() - t0) * 1000,
        metrics=metrics, checks=checks, data=data,
        assumptions=[
            "Shade from buildings outside the downloaded study area is not included; it only "
            "matters at very low sun angles",
            "NOAA solar position, geometric altitude, no refraction",
            "Clear sky: every daylight step counts as direct sun",
            f"{len(ctx_known)} context buildings (whole downloaded study area, about 1.3 x 0.7 km) "
            "as flat-roofed "
            "prisms; flat ground", f"Time steps of {STEP_MIN} min, local time America/New_York",
            "No trees, terrain or street furniture",
        ],
    )
