"""Structure screen: spans, structural depth, clear height, cores and cantilevers.

Rules of thumb for early design, labelled as such. Passing a screen is not proof of structural
adequacy; failing one is a prompt to look closer. Wind, seismic and foundations are not assessed.

Systems and their declared rules of thumb (span is the distance between supports across the
plan depth; structural depth includes slab and any beams):
  concrete_flat_slab  economic span 5 to 9 m; depth = max(0.20 m, span / 28)
  clt                 cross-laminated timber floor panels, economic span 4 to 7 m;
                      depth = span / 30 + 0.08 m for screed and acoustic layers
  steel_composite     steel beams with a composite slab, economic span 6 to 12 m;
                      depth = span / 22
Sources: span-to-depth ratios of the kind given in IStructE and The Concrete Centre guidance
for economic frames, and published CLT span tables; values are declared starting points.
"""

from __future__ import annotations

import math
import time

import shapely
from shapely.geometry import Polygon

from .contracts import Brief, Check, DesignOption, Finding, Metric, StudyRun
from .geometry import mass_depth, to_polygon

ADAPTER_VERSION = "structure/0.3.0"  # 0.3: plan depth as thickness
SYSTEMS = {
    "concrete_flat_slab": {
        "label": "Concrete flat slab",
        "min": 5.0,
        "max": 9.0,
        "depth": lambda s: max(0.20, s / 28),
    },
    "clt": {
        "label": "Cross-laminated timber (CLT)",
        "min": 4.0,
        "max": 7.0,
        "depth": lambda s: s / 30 + 0.08,
    },
    "steel_composite": {
        "label": "Steel and composite slab",
        "min": 6.0,
        "max": 12.0,
        "depth": lambda s: s / 22,
    },
}
CORE_PER_M2 = 600.0  # one stair and lift core per 600 m2 of floor plate (rule of thumb)
CORE_AREA_M2 = 35.0  # two stairs and a lift (rule of thumb)
MAX_CANTILEVER_M = 3.0  # beyond this, a residential cantilever needs special structure


def _spans(length: float, max_span: float) -> tuple[int, float]:
    n = max(1, math.ceil(length / max_span - 1e-9))
    return n, length / n


def _long_side(poly: Polygon) -> float:
    rect = list(poly.minimum_rotated_rectangle.exterior.coords)
    return max(math.dist(rect[0], rect[1]), math.dist(rect[1], rect[2]))


def run_structure(option: DesignOption, brief: Brief, input_hash: str) -> StudyRun:
    t0 = time.perf_counter()
    sysk = brief.structural_system
    sy = SYSTEMS[sysk]
    metrics: list[Metric] = []
    checks: list[Check] = []
    findings: list[Finding] = []
    if not option.generated or not option.masses:
        return StudyRun(
            study="structure",
            adapter_version=ADAPTER_VERSION,
            option_id=option.id,
            input_hash=input_hash,
            exec_state="ok",
            runtime_ms=(time.perf_counter() - t0) * 1000,
            assumptions=["No option geometry, so nothing to screen."],
        )

    services = brief.services_zone_m.value  # None stays unknown, never 0
    worst_span, worst_depth, lines, bays, plate, core_area = 0.0, 0.0, 0, 0, 0.0, 0.0
    clear, clear_at = math.inf, ""
    cores_at: dict[float, int] = {}
    rows = []
    for m in option.masses:
        poly = to_polygon(m.footprint)
        d = mass_depth(poly)
        # Across the depth, as few spans as the economic maximum allows (fewer internal columns).
        # Along the length, bays aim at the middle of the economic range: the bay is a free choice.
        n, span = _spans(d, sy["max"])
        nb, bay = _spans(_long_side(poly), (sy["min"] + sy["max"]) / 2)
        depth = sy["depth"](max(span, bay))
        c = max(1, math.ceil(poly.area / CORE_PER_M2))
        worst_span = max(worst_span, span, bay)
        worst_depth = max(worst_depth, depth)
        lines += n - 1
        bays += nb
        plate += poly.area * m.floors
        core_area += c * CORE_AREA_M2 * m.floors  # each mass's cores rise only through its storeys
        storey = m.height_m / m.floors  # the building's own storey height, not the brief's
        if services is not None and storey - depth - services < clear:
            clear, clear_at = storey - depth - services, f"{m.id} ({storey:.2f} m storeys)"
        for k in range(m.floors):
            z = round(m.base_m + k * storey, 2)
            cores_at[z] = cores_at.get(z, 0) + c
        rows.append(
            f"{m.id}: {d:.1f} m deep in {n} span(s) of {span:.1f} m, {nb} bay(s) of "
            f"{bay:.1f} m, {depth:.2f} m structure, {c} core(s)"
        )

    need = brief.min_clear_height_m.value
    clear_v = None if services is None else clear
    cores = max(cores_at.values()) if cores_at else 0
    n2g = brief.net_to_gross.value

    def M(key, label, value, unit, note=""):
        metrics.append(
            Metric(key=key, label=label, value=value, unit=unit, kind="rule_of_thumb", note=note)
        )

    M(
        "longest_span",
        "Longest span",
        worst_span,
        "m",
        f"{sy['label']}, economic up to {sy['max']:g} m",
    )
    M("structure_depth", "Structural depth", worst_depth, "m", "slab and any beams, from span")
    M(
        "clear_height",
        "Clear height under structure and services",
        clear_v,
        "m",
        "unknown: services zone not set"
        if services is None
        else f"lowest is {clear_at}: storey height - structure - {services:.2f} m services",
    )
    M("internal_column_lines", "Internal column lines across the depth", lines, "count")
    M(
        "cores",
        "Stair and lift cores, about",
        cores,
        "count",
        f"most on any one level; one per {CORE_PER_M2:.0f} m2 plate",
    )
    M(
        "core_area_share",
        "Core area share of floor area",
        core_area / plate if plate else None,
        "ratio",
        f"{CORE_AREA_M2:.0f} m2 per core per storey",
    )

    checks.append(
        Check(
            key="clear_height",
            label="Clear height fits the floor to floor",
            assessment="unassessed"
            if need is None or clear_v is None
            else ("pass" if clear_v >= need - 1e-6 else "fail"),
            value=clear_v,
            threshold=need,
            unit="m",
            kind="rule_of_thumb",
            basis=brief.min_clear_height_m.source,
            explanation="Services zone not set, so clear height is unknown."
            if clear_v is None
            else f"Lowest clear height is in {clear_at}: storey height minus structure "
            f"({sy['label']}) minus {services:.2f} m services zone.",
        )
    )
    checks.append(
        Check(
            key="span",
            label=f"Spans within the economic range for {sy['label']}",
            assessment="pass" if worst_span <= sy["max"] + 1e-6 else "fail",
            value=worst_span,
            threshold=sy["max"],
            unit="m",
            kind="rule_of_thumb",
            basis=f"{ADAPTER_VERSION} rule of thumb",
            explanation="Spans are split into equal bays no longer than the economic span, so this "
            "fails only if a single span cannot be avoided.",
        )
    )

    # Cantilevers and transfers: any part of a raised mass with nothing directly below it.
    worst_cant, transfer, floating = 0.0, [], []
    for m in option.masses:
        if m.base_m <= 1e-6:
            continue
        below = [
            to_polygon(o.footprint)
            for o in option.masses
            if o.id != m.id and abs(o.base_m + o.height_m - m.base_m) < 0.05
        ]
        poly = to_polygon(m.footprint)
        support = shapely.union_all(below) if below else Polygon()
        over = poly.difference(support)
        if over.area > 1.0:
            # Reach: the furthest point of the unsupported part from any support below.
            pts = shapely.get_coordinates(shapely.segmentize(over.boundary, 0.5))
            if support.is_empty:
                floating.append(m.id)
                transfer.append(f"{m.id}: raised {m.base_m:.1f} m with nothing at all below it")
                continue
            reach = max(support.distance(shapely.Point(x, y)) for x, y in pts)
            worst_cant = max(worst_cant, reach)
            transfer.append(
                f"{m.id}: {over.area:.0f} m2 with nothing below, reaching {reach:.1f} m"
            )
    if transfer:
        checks.append(
            Check(
                key="cantilever",
                label="Cantilevers within a few metres",
                assessment="pass" if worst_cant <= MAX_CANTILEVER_M and not floating else "fail",
                # A mass with nothing below has no cantilever length: the value is left unknown.
                value=None if floating else worst_cant,
                threshold=MAX_CANTILEVER_M,
                unit="m",
                kind="rule_of_thumb",
                basis="Rule of thumb for residential cantilevers without special structure",
                explanation="; ".join(transfer) + ". Columns must transfer or the floor must "
                "cantilever.",
            )
        )
    if n2g is not None and plate:
        checks.append(
            Check(
                key="core_share",
                label="Cores fit inside the non-net allowance",
                assessment="pass" if core_area / plate <= 1 - n2g + 1e-6 else "fail",
                value=core_area / plate,
                threshold=1 - n2g,
                unit="ratio",
                kind="rule_of_thumb",
                basis=brief.net_to_gross.source,
                explanation="Core area must fit in the part of the floor that is not homes (with "
                "corridors).",
            )
        )

    findings.append(
        Finding(
            rule_id="S1-system",
            rule_version=ADAPTER_VERSION,
            title=f"{sy['label']} frame",
            applies="pass" if all(c.assessment != "fail" for c in checks) else "fail",
            target="whole option",
            conditions=rows,
            missing_inputs=[
                "Loads and vibration",
                "Fire resistance",
                "Foundations and soil",
                "Wind and seismic (NYC Building Code chapter 16)",
            ],
            action=f"Column lines across the depth: {lines}. Keep spans about {sy['min']:g} to "
            f"{sy['max']:g} m and align columns between storeys; where masses step or lift, "
            "plan transfer beams or move columns to the edges of the lower volume.",
            mechanism="Span sets structural depth, which sets clear height for a given floor to "
            "floor height.",
            calculated="Spans from plan depth and length; depth from declared span-to-depth "
            "ratios; clear height; cores from plate area; overhangs of raised masses.",
            next_check="Structural engineer's scheme design: loads, grid, transfers and stability.",
            source="Span-to-depth rules of thumb (IStructE, The Concrete Centre, CLT span tables)",
        )
    )
    return StudyRun(
        study="structure",
        adapter_version=ADAPTER_VERSION,
        option_id=option.id,
        input_hash=input_hash,
        exec_state="ok",
        runtime_ms=(time.perf_counter() - t0) * 1000,
        metrics=metrics,
        checks=checks,
        findings=findings,
        assumptions=[
            f"System: {sy['label']}",
            f"Services zone {services} m",
            "Rules of thumb only; not a structural design",
        ],
    )
