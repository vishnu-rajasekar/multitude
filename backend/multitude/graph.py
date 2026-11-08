"""Study dependency graph: which result depends on which input, and what is stale.

    site, brief, params, locks ──► option geometry ──► metrics ─┐   (metrics also read zoning)
    site, context, solar days ───────────┴───────────► solar ───┼──► strategies
    climate, rules version ─────────────────────────────────────┘
    brief (system, floor height, services, clear height) ───────────► structure
    site, context ───────────────────────────────────► performance (daylight, energy, overheating)

Each study's identity is a hash of exactly the inputs it reads plus its adapter version.
On refresh, a study is reused when that hash is unchanged and recomputed otherwise. The old
result is kept in history, labelled stale. The refresh report says *why* each study reran,
naming the inputs whose hash changed.

Strategies read only a few metric and solar values (strategies.METRIC_KEYS etc.), so their
hash covers only those values. Changing the average home size changes the metrics but leaves
strategies current.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

from shapely.geometry import Polygon

from . import codeprint
from . import metrics as metrics_mod
from . import performance as perf_mod
from . import solar as solar_mod
from . import strategies as strat_mod
from . import structure as struct_mod
from .contracts import Brief, DesignOption, StudyRun, ZoningAnalysis

STUDIES = ("metrics", "solar", "strategies", "structure", "performance")
DEPENDS_ON = {
    "metrics": ("geometry", "site", "brief", "locks", "zoning", "passages"),
    "solar": ("geometry", "site", "context", "solar_days"),
    "strategies": ("geometry", "climate", "metrics_used", "solar_used"),
    "structure": ("geometry", "structure_inputs"),
    "performance": ("geometry", "context", "climate_files", "glazing"),
}


def h(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:16]


@dataclass
class StudyContext:
    site_bbl: str
    site: Polygon
    brief: Brief
    context: list
    context_hash: str
    lat: float
    lon: float
    solar_days: tuple[str, ...] = ("mar21", "dec21")
    parent: DesignOption | None = None
    zoning: ZoningAnalysis | None = None
    baseline_cache: dict = field(default_factory=dict)


@dataclass
class RefreshReport:
    option_id: str
    rerun: dict[str, list[str]] = field(default_factory=dict)  # study -> changed inputs
    reused: list[str] = field(default_factory=list)


def measured_passages(option: DesignOption) -> list:
    """What the court measure reads from the trace, beyond the geometry (review round 14)."""
    return [[t.params.get("gap"), t.params.get("pieces_m2"), t.masses_out] for t in option.trace
            if t.op == "open_passage" and t.applied]


def _input_hashes(study: str, option: DesignOption, ctx: StudyContext,
                  runs: dict[str, StudyRun]) -> dict[str, str]:
    parts = {
        "geometry": option.geometry_hash,
        "site": h(ctx.site.wkb_hex),
        "passages": h(measured_passages(option)),
        # Metrics read the brief, but not the fields only the structure screen uses.
        "brief": h(ctx.brief.model_dump(exclude={"structural_system", "services_zone_m",
                                                 "min_clear_height_m", "glazing",
                                                 "envelope"})),
        "glazing": h([ctx.brief.glazing.model_dump(), ctx.brief.envelope.model_dump()]),
        "context": ctx.context_hash,
        "zoning": h(ctx.zoning.model_dump() if ctx.zoning else None),
        "solar_days": h(ctx.solar_days),
        # The structure screen reads only these brief values.
        "structure_inputs": h([ctx.brief.structural_system, ctx.brief.floor_to_floor_m,
                               ctx.brief.services_zone_m.model_dump(),
                               ctx.brief.min_clear_height_m.model_dump(),
                               ctx.brief.net_to_gross.model_dump()]),
        "climate_files": h(perf_mod.room_and_sky()),
        "climate": h([{k: v.model_dump() for k, v in strat_mod.CLIMATE.items()},
                      strat_mod.weather_used()]),
        # The lock check compares against the parent, so the lock list and the locked parent
        # masses are inputs to metrics.
        "locks": h([sorted(option.locks),
                    [(m.id, m.footprint, m.floors, m.height_m, m.base_m)
                     for m in (ctx.parent.masses if ctx.parent else []) if m.id in option.locks]]),
    }
    if study == "strategies":
        m = runs["metrics"]
        mv = {x.key: x.value for x in m.metrics if x.key in strat_mod.METRIC_KEYS}
        cv = {x.key: x.assessment for x in m.checks if x.key in strat_mod.CHECK_KEYS}
        sv = {x.key: x.value for x in runs["solar"].metrics if x.key in strat_mod.SOLAR_KEYS}
        parts["metrics_used"] = h([mv, cv])
        parts["solar_used"] = h(sv)
    version = {"metrics": metrics_mod.ADAPTER_VERSION, "solar": solar_mod.ADAPTER_VERSION,
               "strategies": strat_mod.ADAPTER_VERSION + strat_mod.RULES_VERSION,
               "structure": struct_mod.ADAPTER_VERSION,
               "performance": perf_mod.ADAPTER_VERSION}[study]
    out = {k: parts[k] for k in DEPENDS_ON[study]}
    out["adapter_version"] = h(version)
    # The code itself (codeprint.py): a real change to any module the study runs makes its
    # cached result stale, even if nobody bumped a version.
    out["code"] = codeprint.of_study(study)
    return out


def study_key(hashes: dict[str, str]) -> str:
    return h(hashes)


def _compute(study: str, option: DesignOption, ctx: StudyContext, key: str,
             runs: dict[str, StudyRun]) -> StudyRun:
    try:
        if study == "metrics":
            return metrics_mod.run_metrics(option, ctx.site, ctx.brief, key, ctx.parent, ctx.zoning)
        if any(m.solid is not None for m in option.masses):
            return _not_for_solids(study, option, key)
        if study == "solar":
            return solar_mod.run_solar(option, ctx.site, ctx.context, ctx.lat, ctx.lon, key,
                                       ctx.solar_days, ctx.baseline_cache)
        if study == "structure":
            return struct_mod.run_structure(option, ctx.brief, key)
        if study == "performance":
            return perf_mod.run_performance(option, ctx.context, key, ctx.brief.glazing,
                                            ctx.brief.envelope)
        m = runs["metrics"]
        return strat_mod.run_strategies(
            option, {x.key: x.value for x in m.metrics},
            {x.key: x.assessment for x in m.checks},
            {x.key: x.value for x in runs["solar"].metrics}, ctx.lat, ctx.lon, key)
    except Exception as e:  # execution error is reported, never hidden as a result
        return StudyRun(study=study, adapter_version="?", option_id=option.id, input_hash=key,
                        exec_state="error", runtime_ms=0, error=f"{type(e).__name__}: {e}")


def _not_for_solids(study: str, option: DesignOption, key: str) -> StudyRun:
    """Sun, climate strategies, structure and room performance read masses as plans pushed
    straight up. On an option with sloped or twisted masses they would measure the wrong shape, so
    they do not run and say so (v1.0.1; the user parked these studies on 3 Nov 2026)."""
    from .contracts import Check
    names = {"solar": "Sun study", "strategies": "Climate strategies", "structure":
             "Structure screen", "performance": "Daylight and energy"}
    return StudyRun(
        study=study, adapter_version=f"{study}: not for sloped masses", option_id=option.id,
        input_hash=key, exec_state="ok", runtime_ms=0,
        checks=[Check(key=f"{study}_scope", label=f"{names[study]} not run",
                      assessment="unassessed", kind="geometric", basis="Sloped masses (v1.0.1)",
                      explanation="This option has sloped, twisted or bent masses. This study "
                                  "reads straight masses only, so it was not run.")],
        assumptions=["Not run: the option has masses that are not straight extrusions."])


def refresh(option: DesignOption, ctx: StudyContext, current: dict[str, StudyRun],
            hashes_of: dict[str, dict[str, str]], history: list[StudyRun],
            skip: tuple[str, ...] = ()
            ) -> tuple[dict[str, StudyRun], dict[str, dict[str, str]], RefreshReport]:
    """Bring every study for this option up to date. Returns new runs, their input hashes and
    a report of what reran and why.

    Studies named in `skip` are left out (the sun study takes most of the time of a small edit,
    so it can run afterwards). Anything that reads a skipped study must be skipped too.
    """
    runs: dict[str, StudyRun] = {}
    hashes: dict[str, dict[str, str]] = {}
    report = RefreshReport(option_id=option.id)
    for study in STUDIES:  # already in dependency order
        if study in skip:
            continue
        hs = _input_hashes(study, option, ctx, runs)
        key = study_key(hs)
        old = current.get(study)
        if old is not None and old.input_hash == key and old.exec_state == "ok":
            runs[study] = old.model_copy(update={"option_id": option.id})
            report.reused.append(study)
        else:
            if old is not None:
                # Only the record that it went stale: its bulky data is not needed again.
                history.append(old.model_copy(update={"freshness": "stale", "data": {}}))
                before = hashes_of.get(study, {})
                report.rerun[study] = sorted(k for k in hs if before.get(k) != hs[k])
            else:
                report.rerun[study] = ["first run"]
            runs[study] = _compute(study, option, ctx, key, runs)
        hashes[study] = hs
    return runs, hashes, report


def check_freshness(option: DesignOption, ctx: StudyContext, runs: dict[str, StudyRun]
                    ) -> dict[str, str]:
    """Without recomputing anything, label each stored run current or stale."""
    out, tmp = {}, {}
    for study in STUDIES:
        if study not in runs:
            out[study] = "missing"
            continue
        # Strategies read metrics and solar: if those are out of date, so are they, whatever their
        # own hash says (review round 9: they read as current over stale metrics).
        if study == "strategies" and (out.get("metrics") != "current"
                                      or out.get("solar") != "current"):
            out[study] = "stale"
            continue
        key = study_key(_input_hashes(study, option, ctx, runs))
        out[study] = "current" if runs[study].input_hash == key else "stale"
        tmp[study] = runs[study]
    return out
