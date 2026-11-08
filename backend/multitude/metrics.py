"""Authoritative geometric metrics and screening checks for a design option.

Definitions (frozen for the pilot, see docs/CONTRACTS.md):
- site area: area of the lot polygon in EPSG:32118.
- GFA (geometric): for each storey level, area of the union of masses present at that level,
  summed over levels. Overlaps are never counted twice. Every storey counts its full footprint;
  no zoning exclusions are applied.
- geometric FAR: GFA / site area. Not a statutory zoning floor area calculation.
- coverage: union of all footprints / site area.
- open ground: site minus the footprint union. Not automatically usable or accessible space.
- facade area by facing: exterior boundary length of each storey's union, binned by the compass
  facing of its outward normal, times floor-to-floor height. Walls on the lot line are included and
  flagged; party walls with neighbours are not deducted.
"""

from __future__ import annotations

import math
import time

import shapely
from shapely.geometry import LineString, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from .contracts import Brief, Check, DesignOption, Metric, StudyRun, ZoningAnalysis
from .geometry import facing_of, mass_depth, polygons, same_footprint, to_polygon, union_touching

ADAPTER_VERSION = "metrics/0.17.0"  # 0.17: storey plates of sloped masses simplified to 1 cm
PLATE_TOL = 0.01  # metres


def storey_option(option: DesignOption) -> DesignOption:
    """The option with every sloped, twisted or bent mass replaced by its storeys, each a plan
    pushed straight up: the slice at mid-storey (solid.py's declared convention). Areas, facades,
    depths and overlaps are then measured as for any other option. Options without solids come
    back unchanged. The lot and envelope checks use the exact solids instead."""
    if not any(m.solid is not None for m in option.masses):
        return option
    from .geometry import to_rings
    from .solid import storey_plates
    out = []
    for m in option.masses:
        if m.solid is None:
            out.append(m)
            continue
        for k, (plate, z0, z1) in enumerate(storey_plates(m)):
            # A slice of a curved mesh has a point every few centimetres; within 1 cm the same
            # plate needs a handful, and the checks that walk its edges run many times faster.
            plate = plate.simplify(PLATE_TOL)
            for i, p in enumerate(polygons(plate)):
                out.append(m.model_copy(update={
                    "id": f"{m.id}#{k}.{i}", "footprint": to_rings(p), "base_m": z0, "floors": 1,
                    "height_m": z1 - z0, "solid": None}))
    return option.model_copy(update={"masses": out})


def level_unions(option: DesignOption) -> list[Polygon]:
    """Union of the floor plates at each floor elevation, from the lowest upward.

    Each mass has a slab at its base and at every storey above it (storey height = mass height
    / storeys). Plates at the same elevation are unioned, so a mass lifted or stacked on another
    counts at its real level. (Version 0.4 grouped by storey index from the ground and so counted
    a lifted mass as if it started at ground level.)
    """
    slabs: dict[float, list[Polygon]] = {}
    for m in option.masses:
        h = m.height_m / m.floors if m.floors else 0.0
        poly = to_polygon(m.footprint)
        for k in range(m.floors):
            slabs.setdefault(round(m.base_m + k * h, 3), []).append(poly)
    return [unary_union(slabs[z]) for z in sorted(slabs)]


def overlap_area(option: DesignOption) -> float:
    """Largest plan area shared by masses at the same elevation, over every elevation band.

    Compared band by band, so a mass standing on another (same plan, different heights) is not
    an overlap. (Version 0.4 compared plans only and failed every stacked arrangement.)
    """
    spans = [(to_polygon(m.footprint), m.base_m, m.base_m + m.height_m) for m in option.masses]
    zs = sorted({z for _, b, t in spans for z in (b, t)})
    worst = 0.0
    for z0, z1 in zip(zs[:-1], zs[1:], strict=True):
        present = [p for p, b, t in spans if b <= z0 + 1e-9 and t >= z1 - 1e-9]
        if len(present) > 1:
            worst = max(worst, sum(p.area for p in present) - unary_union(present).area)
    return worst


def height_bands(option: DesignOption) -> list[tuple[Polygon, float, float]]:
    """(union of masses present, band bottom, band top) for each elevation band.

    Bands run between every distinct base and top height, so masses of different physical
    heights (for example a locked wing built at an older floor height) are measured exactly.
    """
    ms = [(to_polygon(m.footprint), m.base_m, m.base_m + m.height_m) for m in option.masses]
    zs = sorted({z for _, b, t in ms for z in (b, t)})
    out = []
    for z0, z1 in zip(zs[:-1], zs[1:], strict=True):
        present = [p for p, b, t in ms if b <= z0 + 1e-9 and t >= z1 - 1e-9]
        if present and z1 - z0 > 1e-9:
            out.append((union_touching(present), z0, z1))
    return out


def volume_difference(a: DesignOption, b: DesignOption) -> tuple[float, float]:
    """(volume that differs between a and b, volume of a), both in m3, from physical heights.

    Uses elevation bands from both options, so a mass that is taller or shorter counts even when
    its storey count is the same.
    """
    def solids(o):
        return [(to_polygon(m.footprint), m.base_m, m.base_m + m.height_m) for m in o.masses]

    sa, sb = solids(a), solids(b)
    zs = sorted({z for _, lo, hi in sa + sb for z in (lo, hi)})
    diff = vol_a = 0.0
    for z0, z1 in zip(zs[:-1], zs[1:], strict=True):
        ua = unary_union([p for p, lo, hi in sa if lo <= z0 + 1e-9 and hi >= z1 - 1e-9])
        ub = unary_union([p for p, lo, hi in sb if lo <= z0 + 1e-9 and hi >= z1 - 1e-9])
        diff += ua.symmetric_difference(ub).area * (z1 - z0)
        vol_a += ua.area * (z1 - z0)
    return diff, vol_a


def gfa(option: DesignOption) -> float:
    return sum(u.area for u in level_unions(option))


def facade_by_facing(option: DesignOption, site: Polygon) -> tuple[dict, float]:
    """Facade area (m2) per facing, and the part of it that lies on the lot line.

    Wall length of each elevation band's outline times the band's physical height.
    """
    areas = {"N": 0.0, "E": 0.0, "S": 0.0, "W": 0.0}
    on_lot_line = 0.0
    edge = site.exterior.buffer(0.05)
    for u, z0, z1 in height_bands(option):
        dz = z1 - z0
        for poly in polygons(u):
            # orient() makes the exterior CCW and holes CW, so for every ring the right-hand
            # normal points away from the building: outward, or into the court for holes.
            p = orient(poly, 1.0)
            for ring in [p.exterior, *p.interiors]:
                c = list(ring.coords)
                for a, b in zip(c[:-1], c[1:], strict=True):
                    L = math.dist(a, b)
                    if L < 1e-6:
                        continue
                    areas[facing_of(b[0] - a[0], b[1] - a[1])] += L * dz
                    # Only the part of the wall that actually runs along the lot line counts.
                    # A wall meeting the lot line at an angle touches the tolerance band for a
                    # few centimetres; ignore overlaps shorter than 0.2 m.
                    along = LineString([a, b]).intersection(edge).length
                    if along >= 0.2:
                        on_lot_line += along * dz
    return areas, on_lot_line


_ENVELOPES: dict[str, object] = {}


def _envelope_solid(za: ZoningAnalysis):
    """The envelope as one solid, 5 cm wider as the plan check allows; kept per envelope."""
    import hashlib
    import json

    from .solid import region
    key = hashlib.sha256(json.dumps([t.model_dump() for t in za.envelope]).encode()).hexdigest()
    if key not in _ENVELOPES:
        if len(_ENVELOPES) > 32:
            _ENVELOPES.clear()
        _ENVELOPES[key] = region([(to_polygon(t.footprint).buffer(0.05, join_style="mitre"),
                                   t.base_m, t.top_m) for t in za.envelope])
    return _ENVELOPES[key]


def envelope_check(option: DesignOption, za: ZoningAnalysis) -> tuple[bool, list[str]]:
    """Every elevation band of the option must lie inside the envelope plan at that height, and
    upper storeys must step back from the base wall below them (zoning.setback_issues)."""
    from .zoning import envelope_at, setback_issues

    bad = []
    exact = option
    option = storey_option(option)
    solids = [m for m in exact.masses if m.solid is not None]
    if solids:
        # Sloped masses: exactly, by subtracting the envelope solid from each mass.
        from .solid import volume_outside
        env = _envelope_solid(za)
        for m in solids:
            out = volume_outside(m, env)
            if out > 0.5:
                bad.append(f"{m.id}: {out:.0f} m3 outside the envelope")
    for plan, z0, z1 in height_bands(option):
        for z in (z0 + 1e-3, (z0 + z1) / 2, z1 - 1e-3):
            env = envelope_at(z, za)
            outside = plan.difference(env.buffer(0.05, join_style="mitre")).area
            if outside > 0.5:
                bad.append(f"{outside:.0f} m2 outside at {z:.1f} m")
                break
    solids = [(to_polygon(m.footprint), m.base_m, m.base_m + m.height_m) for m in option.masses]
    bad += setback_issues(solids, za)
    return not bad, bad


def coverage_issues(option: DesignOption, za: ZoningAnalysis) -> tuple[float, list[str]]:
    """Ground coverage checked portion by portion (corner portion 100%, the rest 80%): unused
    corner coverage may not be spent elsewhere (review round 5). Returns the worst ratio of
    coverage to its limit, and a line per portion over its limit."""
    plan = unary_union([to_polygon(m.footprint) for m in option.masses]) if option.masses \
        else Polygon()
    worst, bad = 0.0, []
    for cp in za.coverage_portions:
        part = unary_union([Polygon(r[0], r[1:]) for r in cp["parts"]])
        if part.area <= 0:
            continue
        ratio = plan.intersection(part).area / part.area
        worst = max(worst, ratio / cp["limit"])
        if ratio > cp["limit"] + 1e-6:
            bad.append(f"{cp['label']}: {ratio:.0%} covered, limit {cp['limit']:.0%}")
    return worst, bad


def zoning_checks(option: DesignOption, za: ZoningAnalysis) -> list[Check]:
    """Envelope and coverage checks, with a three-way verdict.

    pass: inside every rule, and the analysis is complete.
    fail: outside the rules even on the most permissive reading of the uncertain data.
    unassessed: inside as far as is known, or outside only on the strict reading.
    """
    out = []
    loose = za.permissive
    ok, bad = envelope_check(option, za)
    ok_loose = envelope_check(option, loose)[0] if (loose and not ok) else ok
    verdict = ("pass" if za.complete else "unassessed") if ok else (
        "unassessed" if ok_loose else "fail")
    out.append(Check(
        key="envelope", label="Inside the zoning envelope", assessment=verdict,
        kind="declared", basis=f"ZR 23-342, 23-432, 23-433 ({za.as_of}); not checked by a "
                               "zoning professional",
        explanation=(
            "Every part of every storey is inside the envelope (yards, base height, setback "
            "from the base wall, maximum height)." if ok and za.complete else
            "Inside the envelope as far as it is known, but some rules could not be applied on "
            "this lot: " + " ".join(za.notes[:2]) if ok else
            "Outside only on the strict reading of uncertain data: " + "; ".join(bad[:2])
            if ok_loose else "; ".join(bad[:3]))))
    worst, cbad = coverage_issues(option, za)
    loose_bad = coverage_issues(option, loose)[1] if (loose and cbad) else cbad
    # A pass on the strict reading is safe; a failure is definite only on the permissive one too.
    cverdict = "pass" if not cbad else ("unassessed" if not loose_bad else "fail")
    out.append(Check(
        key="lot_coverage", label="Lot coverage within zoning limit", assessment=cverdict,
        value=worst, threshold=1.0, unit="ratio", kind="declared", basis="ZR 23-362, 12-10",
        explanation=(f"{za.lot_kind.capitalize()} lot; each portion within its own limit. "
                     "Value is the worst portion's coverage as a share of its limit."
                     if not cbad else "; ".join(cbad))))
    return out


def run_metrics(option: DesignOption, site: Polygon, brief: Brief, input_hash: str,
                parent: DesignOption | None = None,
                zoning: ZoningAnalysis | None = None) -> StudyRun:
    t0 = time.perf_counter()
    ftf = brief.floor_to_floor_m
    site_area = site.area
    metrics: list[Metric] = []
    checks: list[Check] = []

    def M(key, label, value, unit, kind, note=""):
        metrics.append(Metric(key=key, label=label, value=value, unit=unit, kind=kind, note=note))

    M("site_area", "Site area", site_area, "m2", "geometric", "Lot polygon, EPSG:32118")
    if not option.generated:
        checks.append(Check(key="generated", label="Option generated", assessment="fail",
                            kind="geometric", basis=option.method_version,
                            explanation="The grammar could not produce this option. See trace."))
        return StudyRun(study="metrics", adapter_version=ADAPTER_VERSION, option_id=option.id,
                        input_hash=input_hash, exec_state="ok",
                        runtime_ms=(time.perf_counter() - t0) * 1000, metrics=metrics,
                        checks=checks)

    # Sloped masses are measured storey by storey; their outline seen from above (the footprint
    # stored with them) is exact, so coverage and the lot check use that.
    exact = option
    polys = [to_polygon(m.footprint) for m in exact.masses]
    option = storey_option(exact)
    footprint = union_touching(polys)
    total_gfa = gfa(option)
    far = total_gfa / site_area
    cover = footprint.area / site_area
    open_ground = site.difference(footprint).area
    top_h = max(m.base_m + m.height_m for m in option.masses)  # top above ground, not storey sum

    M("gfa", "Gross floor area (geometric)", total_gfa, "m2", "geometric",
      "Every storey counts its full footprint. No zoning exclusions.")
    M("far", "FAR (geometric)", far, "ratio", "geometric",
      "GFA / site area. Not a zoning calculation.")
    M("coverage", "Ground coverage", cover, "ratio", "geometric")
    M("open_ground", "Open ground", open_ground, "m2", "geometric",
      "Geometric remainder. Not automatically usable or accessible.")
    M("max_height", "Tallest mass", top_h, "m", "geometric")
    M("storeys", "Storeys (max)", max(m.floors for m in exact.masses), "count", "geometric")

    a_unit, n2g = brief.avg_unit_gia_m2.value, brief.net_to_gross.value
    units = None if (a_unit is None or n2g is None) else total_gfa * n2g / a_unit
    M("units_est", "Homes (estimate)", units, "count", "rule_of_thumb",
      f"GFA x {n2g} net-to-gross / {a_unit} m2 average home. Not a unit layout.")

    facades, lot_line = facade_by_facing(option, site)
    for f in ("N", "E", "S", "W"):
        M(f"facade_{f}", f"Facade area facing {f}", facades[f], "m2", "geometric",
          "Includes court walls. Openings not deducted.")
    M("facade_lot_line", "Facade on the lot line", lot_line, "m2", "geometric",
      "May be a party wall or need fire-rated construction. Not assessed.")
    # Exposed roof: each mass's top, minus any part with another mass standing on it.
    roof = 0.0
    for m in option.masses:
        top = m.base_m + m.height_m
        above = [to_polygon(o.footprint) for o in option.masses
                 if o is not m and abs(o.base_m - top) < 0.05]
        p = to_polygon(m.footprint)
        roof += (p.difference(unary_union(above)) if above else p).area
    M("roof_area", "Roof area", roof, "m2", "geometric")

    # Checks ---------------------------------------------------------------
    cap = brief.planning_far_cap.value
    if cap is None:
        checks.append(Check(key="far_cap", label="FAR within declared cap", assessment="unassessed",
                            value=far, kind="declared", basis=brief.planning_far_cap.source,
                            explanation="No FAR cap declared."))
    else:
        checks.append(Check(
            key="far_cap", label="FAR within declared cap",
            assessment="pass" if far <= cap + 1e-9 else "fail", value=far, threshold=cap,
            unit="ratio", kind="declared", basis=brief.planning_far_cap.source,
            explanation=f"Geometric FAR {far:.2f} vs declared cap {cap:.2f}. "
                        f"Statutory zoning floor area is not calculated."))
    hmax = brief.max_height_m.value
    checks.append(Check(
        key="height_cap", label="Height within declared limit",
        assessment="unassessed" if hmax is None else ("pass" if top_h <= hmax else "fail"),
        value=top_h, threshold=hmax, unit="m", kind="declared", basis=brief.max_height_m.source,
        explanation="No height limit declared; zoning height rules are not encoded."
        if hmax is None else f"Tallest mass {top_h:.1f} m vs declared {hmax:.1f} m."))
    dmax = brief.max_floorplate_depth_m.value
    depths = {m.id: mass_depth(to_polygon(m.footprint)) for m in option.masses}
    worst = max(depths, key=depths.get)
    checks.append(Check(
        key="depth", label="Floorplate depth screen",
        assessment="unassessed" if dmax is None
        else ("pass" if depths[worst] <= dmax + 1e-6 else "fail"),
        value=depths[worst], threshold=dmax, unit="m", kind="rule_of_thumb",
        basis=brief.max_floorplate_depth_m.source,
        explanation=f"Deepest mass {worst} is {depths[worst]:.1f} m. A pass does not prove good "
                    f"daylight or ventilation; a fail is a prompt to investigate."))
    checks.append(Check(
        key="inside_lot", label="All geometry inside the lot",
        assessment="pass" if footprint.difference(site).area < 0.01 else "fail",
        value=footprint.difference(site).area, threshold=0.01, unit="m2", kind="geometric",
        basis="Hard rule", explanation="Generated masses must not cross the lot line."))
    overlap = overlap_area(option)
    checks.append(Check(
        key="no_overlap", label="Masses do not overlap",
        assessment="pass" if overlap < 0.05 else "fail", value=overlap, threshold=0.05, unit="m2",
        kind="geometric", basis="Hard rule",
        explanation="Largest plan area shared by two masses at the same height. Overlapping "
                    "masses would double count. Masses stacked on each other do not overlap."))

    if option.family == "court":
        # Use the enclosed court if there is one. Only when a passage was opened, close a gap
        # of the passage width (no wider), so narrow courts are never filled in.
        court = [h for p in polygons(footprint) for h in p.interiors]
        cuts = [t for t in option.trace if t.op == "open_passage" and t.applied]
        if not court and cuts:
            # Fill only each passage itself. The rest of the footprint is untouched, so a court is
            # never filled in, however wide the passage. Two ways to find a passage, because each
            # can miss: the gap the grammar recorded stays behind if the court is later moved, and
            # the two pieces of the cut wing (convex hull less the pieces) can be renamed by a lock.
            # Pieces pulled apart would span far more than the passage and invent a court, so what
            # lies between them must keep the share of the pieces that the gap had when it was cut
            # (review round 15). A share, not an area, so moving, turning or scaling the whole
            # court does not change the answer (review round 16).
            recorded = [to_polygon(t.params["gap"]) for t in cuts if t.params.get("gap")]
            between = []
            for cut in cuts:
                pieces = [to_polygon(m.footprint) for m in option.masses if m.id in cut.masses_out]
                if len(pieces) == 2:
                    both = unary_union(pieces)
                    fill = both.convex_hull.difference(both)
                    gap, made = cut.params.get("gap"), cut.params.get("pieces_m2")
                    if not gap:
                        between.append(fill)
                    elif made:
                        if fill.area / both.area <= to_polygon(gap).area / made * 1.05:
                            between.append(fill)
                    elif fill.area <= to_polygon(gap).area * 1.05:  # saved with the gap alone
                        between.append(fill)
            for fills in (recorded, between):
                court = [h for p in polygons(unary_union([footprint, *fills])) for h in p.interiors]
                if court:
                    break
        need = brief.min_court_width_m.value
        if court:
            cpoly = Polygon(max(court, key=lambda r: Polygon(r).area))
            w = 2 * shapely.maximum_inscribed_circle(cpoly, 0.05).length
            M("court_area", "Court area", cpoly.area, "m2", "geometric",
              "Space enclosed by the wings; a passage is closed for measurement only.")
            M("court_width", "Court clear width", w, "m", "geometric",
              "Diameter of the largest circle that fits in the court.")
            M("court_hw", "Court height / width", top_h / w if w else None, "ratio", "geometric",
              "Higher means a deeper, darker court.")
            checks.append(Check(
                key="court_width", label="Court at least the declared width",
                assessment="unassessed" if need is None else ("pass" if w >= need - 1e-6
                                                              else "fail"),
                value=w, threshold=need, unit="m", kind="declared",
                basis=brief.min_court_width_m.source,
                explanation=f"Checked on the final geometry, after locks. Clear width {w:.1f} m."))
        else:
            M("court_area", "Court area", None, "m2", "geometric",
              "No enclosed court found in the final geometry.")
            checks.append(Check(
                key="court_width", label="Court at least the declared width", assessment="fail",
                threshold=need, unit="m", kind="geometric", basis="Court family",
                explanation="A court option has no court in its final geometry."))
    if option.family == "bars":
        bars = [to_polygon(m.footprint) for m in option.masses if m.role == "bar"]
        gaps = [bars[i].distance(bars[j]) for i in range(len(bars)) for j in range(i + 1, len(bars))
                if bars[i].distance(bars[j]) > 0.5]
        if gaps:
            g = min(gaps)
            ratio = g / top_h
            need = brief.min_bar_spacing_ratio.value
            M("bar_gap", "Smallest gap between bars", g, "m", "geometric")
            checks.append(Check(
                key="bar_spacing", label="Bar spacing / height",
                assessment="unassessed" if need is None
                else ("pass" if ratio >= need - 1e-6 else "fail"),
                value=ratio, threshold=need, unit="ratio", kind="rule_of_thumb",
                basis=brief.min_bar_spacing_ratio.source,
                explanation=f"Gap {g:.1f} m over tallest mass {top_h:.1f} m."))

    option = exact
    if option.locks:
        ok = parent is not None and all(
            any(pm.id == lid and same_footprint(pm.footprint, m.footprint) and pm.floors == m.floors
                and pm.height_m == m.height_m and pm.base_m == m.base_m and pm.solid == m.solid
                for pm in parent.masses)
            for lid in option.locks for m in option.masses if m.id == lid
        ) and all(any(m.id == lid for m in option.masses) for lid in option.locks)
        checks.append(Check(
            key="locks", label="Locked masses unchanged",
            assessment="pass" if ok else "fail", kind="geometric", basis="User locks",
            explanation="Every locked mass is present with identical footprint, storeys, height "
                        "and base."
            if ok else "A locked mass is missing or changed."))

    if zoning is not None and zoning.supported:
        checks += zoning_checks(option, zoning)

    return StudyRun(
        study="metrics", adapter_version=ADAPTER_VERSION, option_id=option.id,
        input_hash=input_hash, exec_state="ok", runtime_ms=(time.perf_counter() - t0) * 1000,
        metrics=metrics, checks=checks,
        assumptions=[f"Floor to floor {ftf} m", "Flat ground", "No zoning area exclusions"],
    )
