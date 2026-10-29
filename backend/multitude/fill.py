"""Fill the zoning envelope to a target floor area: a recipe that starts from the rules.

Steps, each recorded in the option's trace:
  1. Plan: the envelope's ground plan (the lot minus any rear yard).
  2. Depth: if the plan is deeper than the brief's maximum plan depth, cut a court out of its
     middle (an inset of that depth), so every wing can be lit and ventilated from two sides.
     The depth is reduced in 0.5 m steps while lot coverage is over its zoning limit.
  3. Base: as many storeys as fit under the maximum base height.
  4. Upper: storeys above the base on the envelope's set-back plan, up to the maximum height.
  5. Trim: remove storeys from the top (upper first, then base) until the floor area is at or
     under the brief's target. Without a target, nothing is trimmed: the result is the most the
     envelope holds at this depth.

The result is an ordinary option (family "manual", made by this recipe) that every study and
check runs on. It is a starting point to edit with the verbs or by hand, not an optimum.
"""

from __future__ import annotations

import math

from shapely.geometry import Polygon, box

from .contracts import Brief, Mass, OperationRecord, ZoningAnalysis
from .geometry import mass_depth, polygons, to_polygon, to_rings
from .zoning import envelope_at

FILL_VERSION = "fill/0.1.0"
MIN_DEPTH_M = 8.0
MIN_PIECE_M2 = 20.0


def _limit(za: ZoningAnalysis, key: str) -> float | None:
    vals = [x.value for x in za.limits if x.key == key and x.value is not None]
    return min(vals) if vals else None


def fill(za: ZoningAnalysis, brief: Brief) -> tuple[list[Mass], list[OperationRecord]]:
    ftf = brief.floor_to_floor_m
    max_depth = brief.max_floorplate_depth_m.value or 14.0
    depth = max_depth
    # Never more than the zoning maximum floor area, whatever the brief asks for.
    target = brief.target_floor_area_m2.value
    if za.max_floor_area_m2 is not None:
        cap = za.max_floor_area_m2 - 0.5  # margin: snapping to 0.1 mm can add a few cm2
        target = min(target, cap) if target is not None else cap
    cov_limit = _limit(za, "coverage")
    max_base = _limit(za, "max_base")
    trace: list[OperationRecord] = []
    if not za.supported or max_base is None:
        return [], [
            OperationRecord(
                op="fill", params={}, applied=False, reason="No zoning envelope for this lot."
            )
        ]

    ground = envelope_at(0.01, za)
    trace.append(
        OperationRecord(
            op="fill:plan",
            params={},
            applied=True,
            reason=f"Envelope ground plan {ground.area:.0f} m2",
        )
    )

    def cut(d: float):
        inner = ground.buffer(-d, join_style="mitre")
        return ground.difference(inner) if not inner.is_empty and inner.area > 4 * d else ground

    # Heights first: the storeys the envelope allows (used to see whether a thinner plan at full
    # height already meets the target, which keeps more of the lot open).
    k_base0 = max(1, math.floor(max_base / ftf + 1e-9))
    top0 = max(t.top_m for t in za.envelope)
    k_up0 = max(0, math.floor((top0 - k_base0 * ftf) / ftf + 1e-9))
    upper_env0 = envelope_at(min(top0, max_base + 0.01), za)

    def too_much(pl) -> bool:
        if _over_coverage(pl, za):
            return True
        if max((mass_depth(q) for q in polygons(pl)), default=0) > max_depth + 1e-6:
            return True
        full_h = pl.area * k_base0 + pl.intersection(upper_env0).area * k_up0
        return target is not None and full_h > target + 1e-6

    # Thin the wings (a bigger court) in 0.5 m steps until the plan is within the coverage limit
    # and the depth rule, and, at full height, no bigger than the target.
    min_depth = min(MIN_DEPTH_M, max_depth)  # never thicker than the brief allows
    plan = cut(depth)
    while too_much(plan) and depth > min_depth + 1e-9:
        depth = max(min_depth, depth - 0.5)
        plan = cut(depth)
    # Still over the coverage limit at the thinnest wings (a small lot): shorten the plan.
    cov_cut = False
    if _over_coverage(plan, za):
        plan = _fit_coverage(plan, za)
        cov_cut = True
    trace.append(
        OperationRecord(
            op="fill:depth",
            params={"depth_m": depth},
            applied=True,
            reason=(
                f"Court cut with wings {depth:g} m deep (thinner wings leave more open ground)"
                if plan is not ground
                else "Plan already shallow enough; no court"
            )
            + ("; plan shortened to meet the coverage limit" if cov_cut else "")
            + (
                f"; coverage {plan.area / za.lot_area_m2:.0%} of the lot (limit {cov_limit:.0%})"
                if cov_limit
                else ""
            ),
        )
    )

    k_base = max(1, math.floor(max_base / ftf + 1e-9))
    top = max(t.top_m for t in za.envelope)
    k_up = max(0, math.floor((top - k_base * ftf) / ftf + 1e-9))
    # The upper storeys must fit the envelope at every height they span (the setback starts at
    # the base height, and the rear yard deepens above 75 ft), so intersect the plans there.
    upper = Polygon()
    if k_up:
        z0, z1 = k_base * ftf, k_base * ftf + k_up * ftf
        upper = plan
        for z in sorted(
            {z0 + 0.01, *[t.base_m + 0.01 for t in za.envelope if z0 < t.base_m < z1], z1 - 0.01}
        ):
            upper = upper.intersection(envelope_at(z, za))
    trace.append(
        OperationRecord(
            op="fill:stack",
            params={"base_storeys": k_base, "upper_storeys": k_up},
            applied=True,
            reason=f"{k_base} storeys under the {max_base:.1f} m base height, "
            f"{k_up} set back above",
        )
    )

    def area(kb: int, ku: int) -> float:
        return plan.area * kb + (upper.area * ku if ku else 0.0)

    def fit(pl, z0: float, z1: float):
        """The part of a plan inside the envelope at every height from z0 to z1."""
        for z in sorted(
            {z0 + 0.01, z1 - 0.01, *[t.base_m + 0.01 for t in za.envelope if z0 < t.base_m < z1]}
        ):
            pl = pl.intersection(envelope_at(z, za))
        return pl

    partial = Polygon()
    if target is not None:
        while k_up > 0 and area(k_base, k_up) > target + 1e-6:
            k_up -= 1
        while k_base > 1 and k_up == 0 and area(k_base, 0) > target + 1e-6:
            k_base -= 1
        if k_up == 0 and plan.area * k_base > target + 1e-6:
            plan = _part(plan, target - 0.5)  # one storey is already too much: shorten it
        # Whole storeys overshoot by up to a storey; add part of one more storey, inside the
        # envelope over its whole height and never above the maximum height (review round 5).
        short = target - area(k_base, k_up)
        z = k_base * ftf + k_up * ftf
        if short >= MIN_PIECE_M2 and z + ftf <= top + 1e-6:
            top_plan = fit(upper if k_up else plan, z, z + ftf)
            if top_plan.area >= MIN_PIECE_M2:
                partial = _part(top_plan, min(short - 0.5, top_plan.area * 0.999))

    masses: list[Mass] = []
    for i, p in enumerate(q for q in polygons(plan) if q.area >= MIN_PIECE_M2):
        masses.append(
            Mass(
                id=f"fill.base{i}",
                role="manual",
                footprint=to_rings(p),
                floors=k_base,
                height_m=k_base * ftf,
                created_by="fill:stack",
            )
        )
    if k_up:
        for i, p in enumerate(q for q in polygons(upper) if q.area >= MIN_PIECE_M2):
            masses.append(
                Mass(
                    id=f"fill.upper{i}",
                    role="manual",
                    footprint=to_rings(p),
                    floors=k_up,
                    height_m=k_up * ftf,
                    base_m=k_base * ftf,
                    created_by="fill:stack",
                )
            )
    if not partial.is_empty:
        z = k_base * ftf + k_up * ftf
        for i, p in enumerate(q for q in polygons(partial) if q.area >= MIN_PIECE_M2):
            masses.append(
                Mass(
                    id=f"fill.top{i}",
                    role="manual",
                    footprint=to_rings(p),
                    floors=1,
                    height_m=ftf,
                    base_m=z,
                    created_by="fill:trim",
                )
            )
    trace.append(_result(masses, za, brief, target, max_depth))
    return masses, trace


def _result(masses, za, brief, target, max_depth) -> OperationRecord:
    """Measure what was actually built (after filtering and snapping) and say what, if
    anything, is not met (review round 5: the recipe used to report its plan, not its result)."""
    from shapely.ops import unary_union

    from .contracts import DesignOption
    from .metrics import envelope_check, gfa

    opt = DesignOption(
        id="fill",
        site_bbl=za.bbl,
        family="manual",
        params={"family": "manual"},
        masses=masses,
        trace=[],
        generated=bool(masses),
        geometry_hash="",
        method_version=FILL_VERSION,
    )
    built = gfa(opt) if masses else 0.0
    cov = (
        unary_union([to_polygon(m.footprint) for m in masses]).area / za.lot_area_m2
        if masses
        else 0.0
    )
    deep = max((mass_depth(to_polygon(m.footprint)) for m in masses), default=0.0)
    unmet = []
    if target is not None and built > target + 1e-6:
        unmet.append(f"floor area {built:.0f} m2 is over the target {target:.0f} m2")
    if deep > max_depth + 0.05:
        unmet.append(f"deepest plan {deep:.1f} m is over {max_depth:g} m")
    from .metrics import coverage_issues

    unmet += [f"coverage, {line}" for line in coverage_issues(opt, za)[1]]
    ok, why = envelope_check(opt, za) if masses else (False, ["nothing built"])
    if not ok:
        unmet.append("outside the envelope: " + "; ".join(why[:2]))
    return OperationRecord(
        op="fill:result",
        params={"floor_area_m2": round(built, 1), "coverage": round(cov, 4)},
        applied=not unmet,
        reason=(
            f"Built {built:.0f} m2"
            + (f" for a target of {target:.0f} m2" if target is not None else "")
            + f", coverage {cov:.0%}, deepest plan {deep:.1f} m. "
            + (
                "All the recipe's limits are met."
                if not unmet
                else "Not met: " + "; ".join(unmet) + "."
            )
        ),
    )


def _portions(za: ZoningAnalysis):
    from shapely.ops import unary_union

    for cp in za.coverage_portions:
        yield unary_union([Polygon(r[0], r[1:]) for r in cp["parts"]]), cp["limit"]


def _over_coverage(plan, za: ZoningAnalysis) -> bool:
    """Coverage is checked portion by portion, as the zoning check does (review round 6)."""
    return any(
        part.area > 0 and plan.intersection(part).area > limit * part.area + 1e-6
        for part, limit in _portions(za)
    )


def _fit_coverage(plan, za: ZoningAnalysis):
    """Shorten the plan inside each portion that is over its own coverage limit."""
    for part, limit in _portions(za):
        inside = plan.intersection(part)
        if part.area > 0 and inside.area > limit * part.area:
            plan = plan.difference(part).union(_part(inside, limit * part.area - 0.5))
    return plan


def _part(plan: Polygon, want: float) -> Polygon:
    """The part of a plan from its west (or south) end with about `want` m2, by bisection."""
    x0, y0, x1, y1 = plan.bounds
    along_x = (x1 - x0) >= (y1 - y0)
    lo, hi = 0.0, 1.0
    for _ in range(40):
        t = (lo + hi) / 2
        cut = (
            box(x0 - 1, y0 - 1, x0 + (x1 - x0) * t, y1 + 1)
            if along_x
            else box(x0 - 1, y0 - 1, x1 + 1, y0 + (y1 - y0) * t)
        )
        if plan.intersection(cut).area > want:
            hi = t
        else:
            lo = t
    t = lo
    cut = (
        box(x0 - 1, y0 - 1, x0 + (x1 - x0) * t, y1 + 1)
        if along_x
        else box(x0 - 1, y0 - 1, x1 + 1, y0 + (y1 - y0) * t)
    )
    return plan.intersection(cut)
