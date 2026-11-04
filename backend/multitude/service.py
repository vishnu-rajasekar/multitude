"""Application commands. The HTTP API, the Rhino client and any future agent use these only.

Projects are kept in memory and written to data/projects/<id>.json after every change.
"""

from __future__ import annotations

import json
import os
import random
import threading
import time
import uuid
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

from shapely.geometry import LineString, Point

from . import edits as edits_mod
from . import graph
from . import verbs as verbs_mod
from . import zoning as zoning_mod
from .contracts import (
    Brief,
    Check,
    Curve,
    Declared,
    DesignOption,
    DesignParams,
    Edit,
    Mass,
    Metric,
    OperationRecord,
    Project,
    RefreshInfo,
    SiteAppraisal,
    ZoningAnalysis,
)
from .data.nyc import ROOT
from .edits import geometry_hash
from .geometry import from_geojson, to_polygon, to_rings
from .grammar import generate
from .metrics import run_metrics, volume_difference
from .sites import (
    candidates,
    context_buildings,
    local_to_wgs84,
    lot_record,
    neighbour_lots,
    site_polygon,
    site_sources,
    study_area,
)

PROJECTS_DIR = ROOT / "data" / "projects"
_PROJECTS: dict[str, Project] = {}
_BASELINE: dict = {}
_LOCKS: dict[str, threading.RLock] = {}
_LOCKS_GUARD = threading.Lock()
# The sun study takes about 90% of the time of a small edit, and the strategies read it. These
# run after the edit has answered, so modelling never waits for them.
DEFERRED = ("solar", "strategies", "performance")
HISTORY_LIMIT = 200


def _lock(pid: str) -> threading.RLock:
    """Requests run on several threads, and the deferred studies finish while the designer edits."""
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(pid, threading.RLock())


# ------------------------------------------------------------------ helpers


@lru_cache(maxsize=8)
def _context(bbl: str):
    ctx = context_buildings(bbl)
    return ctx, graph.h([(p.wkb_hex, hgt) for p, hgt in ctx])


@lru_cache(maxsize=8)
def _latlon(bbl: str) -> tuple[float, float]:
    lon, lat = local_to_wgs84(site_polygon(bbl).centroid)["coordinates"]
    return lat, lon


@lru_cache(maxsize=32)
def site_latlon(bbl: str) -> tuple[float, float]:
    return _latlon(bbl)


def zoning_for(bbl: str, track: str = "standard") -> ZoningAnalysis:
    return zoning_mod.analyse(bbl, lot_record(bbl)["zone_dist1"], site_polygon(bbl),
                              neighbour_lots(bbl), track)


def apply_zoning(brief: Brief, za: ZoningAnalysis) -> Brief:
    """Set the brief's FAR cap and height limit from the zoning analysis."""
    if not za.supported or za.max_floor_area_m2 is None:
        return brief
    rows = ", ".join(sorted({x["rules"] for x in za.portions}))
    track = "standard residences" if za.track == "standard" else "qualifying affordable housing"
    hmax = max(t.top_m for t in za.envelope) if za.envelope else None
    src = "read from the text, not checked by a zoning professional"
    return brief.model_copy(update={
        "planning_far_cap": Declared(value=round(za.max_floor_area_m2 / za.lot_area_m2, 3),
                                     unit="ratio", source=f"ZR 23-22, {rows}, {track} ({src})"),
        "max_height_m": Declared(value=None if hmax is None else round(hmax, 2), unit="m",
                                 source=f"ZR 23-432, {rows}, {track} ({src})"),
    })


def zoning_view(bbl: str, track: str = "standard") -> dict:
    """Zoning analysis plus map layers: envelope tiers and street edges in WGS84."""
    za = zoning_for(bbl, track)
    tiers = [{"type": "Feature", "geometry": local_to_wgs84(from_geojson(
        {"type": "Polygon", "coordinates": t.footprint})),
        "properties": {"base_m": t.base_m, "top_m": t.top_m, "rules": t.rules}}
        for t in za.envelope]
    streets = [{"type": "Feature", "geometry": local_to_wgs84(LineString([s.a, s.b])),
                "properties": {"width_m": s.width_m, "wide": s.wide, "length_m": s.length_m}}
               for s in za.streets]
    return {"analysis": za.model_dump(),
            "envelope_geojson": {"type": "FeatureCollection", "features": tiers},
            "streets_geojson": {"type": "FeatureCollection", "features": streets}}


def study_ctx(p: Project, parent: DesignOption | None = None) -> graph.StudyContext:
    ctx, ch = _context(p.site_bbl)
    lat, lon = _latlon(p.site_bbl)
    return graph.StudyContext(site_bbl=p.site_bbl, site=site_polygon(p.site_bbl), brief=p.brief,
                              context=ctx, context_hash=ch, lat=lat, lon=lon, parent=parent,
                              zoning=p.zoning,
                              baseline_cache=_BASELINE)


def _path(pid: str) -> Path:
    return PROJECTS_DIR / f"{pid}.json"


def save(p: Project) -> None:
    """Write to the side, then swap: a crash or a second thread never leaves half a file."""
    with _lock(p.id):
        PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
        path = _path(p.id)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(p.model_dump_json())
        os.replace(tmp, path)


def get(pid: str) -> Project:
    if pid not in _PROJECTS:
        if not _path(pid).exists():
            raise KeyError(pid)
        p = Project.model_validate_json(_path(pid).read_text())
        _refresh_zoning(p)
        _PROJECTS[pid] = p
    return _PROJECTS[pid]


def _refresh_zoning(p: Project) -> None:
    """Re-run zoning saved by an older version of the rules (review round 5: old projects kept
    permissive limits and looked complete). Brief limits taken from zoning follow it."""
    if p.zoning is not None and p.zoning.adapter_version == zoning_mod.ADAPTER_VERSION:
        return
    old = p.zoning.adapter_version if p.zoning else "none"
    p.zoning = zoning_for(p.site_bbl, p.brief.housing_track)
    if p.brief.planning_far_cap.source.startswith("ZR"):
        p.brief = apply_zoning(p.brief, p.zoning)
    p.log.append(f"Zoning re-run: saved with {old}, now {zoning_mod.ADAPTER_VERSION}")


def list_saved() -> list[dict]:
    if not PROJECTS_DIR.exists():
        return []
    out = []
    for f in sorted(PROJECTS_DIR.glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True):
        d = json.loads(f.read_text())
        out.append({"id": d["id"], "name": d["name"], "site_bbl": d["site_bbl"],
                    "options": len(d.get("options", {})), "created_utc": d["created_utc"]})
    return out


# ------------------------------------------------------------------ commands


def create_project(name: str, site_bbl: str, brief: Brief | None = None) -> Project:
    site_polygon(site_bbl)  # raises KeyError for an unknown lot
    b = brief or Brief()
    za = zoning_for(site_bbl, b.housing_track)
    if brief is None:  # a new study takes its limits from zoning; a given brief is kept as is
        b = apply_zoning(b, za)
    p = Project(id="prj-" + uuid.uuid4().hex[:8], name=name,
                created_utc=datetime.now(UTC).isoformat(timespec="seconds"),
                site_bbl=site_bbl, brief=b, zoning=za,
                data_sources=site_sources(site_bbl))
    p.log.append(f"Created for lot {site_bbl}")
    _PROJECTS[p.id] = p
    save(p)
    return p


def _base_of(parent: DesignOption | None) -> list[Mass]:
    """What a hand-made option's edits start from. Options saved before edits existed have only
    their result, so that result is their starting point."""
    if parent is None or parent.family != "manual":
        return []
    return parent.base_masses or ([] if parent.edits else parent.masses)


def _base_curves_of(parent: DesignOption | None) -> list[Curve]:
    """The curves a hand-made option's edits start from (v1.0.1), found as _base_of finds masses."""
    if parent is None or parent.family != "manual":
        return []
    return parent.base_curves or ([] if parent.edits else parent.curves)


def project_snapshot(pid: str) -> Project:
    """A project to read while edits may be saving. Saved options are replaced, never changed, so
    copying the lists around them is enough. Only the copying holds the lock, so a long read does
    not hold up an edit (review round 14)."""
    with _lock(pid):
        p = get(pid)
        return p.model_copy(update={"options": dict(p.options), "runs": dict(p.runs),
                                    "run_hashes": dict(p.run_hashes), "history": list(p.history),
                                    "log": list(p.log), "compare": list(p.compare)})


def _start_of(p: Project, params: DesignParams, parent: DesignOption | None,
              edits: list[Edit] | None, locks: list[str] | None
              ) -> tuple[list[Mass], list[Curve], list[Edit] | None]:
    """What a new option starts from, and the edits to play on it.

    Setting a recipe aside (Draw) keeps the massing on show: what the edits played on, locks
    included, becomes the base and the edits stay in the history, so what was drawn outlasts this
    step (review round 12). An option out of date with the brief follows the brief here, as it
    would on any rebuild (review round 13). If a current option's edits still would not land on
    the same result, the result itself becomes the base, so the massing never changes here; that
    needs an option whose own start can no longer be rebuilt, and is the one case where generating
    again would not keep a drawing."""
    if params.family != "manual" or parent is None or parent.family == "manual":
        return _base_of(parent), _base_curves_of(parent), edits
    site = site_polygon(p.site_bbl)
    above = p.options.get(parent.parent_id) if parent.parent_id else None
    made = edits_mod.recipe_base(p.site_bbl, site, p.brief, p.zoning, parent.params, parent.edits,
                                 parent.locks, above, [])[0]
    trial = edits_mod.compose(p.site_bbl, site, p.brief, p.zoning, params, edits, locks, parent,
                              made)
    if (trial.geometry_hash == parent.geometry_hash or (edits or []) != parent.edits
            or not geometry_current(p, parent)):
        return made, [], edits
    return list(parent.masses), list(parent.curves), []


def _store(p: Project, opt: DesignOption, parent: DesignOption | None, note: str,
           defer: bool) -> RefreshInfo:
    """Record an option and bring its studies up to date (the slow ones later, if deferred)."""
    p.options[opt.id] = opt
    known = p.runs.get(opt.id, {})
    # Start from the parent's results so the report can say what changed and reuse what did not.
    seed_runs = known or (p.runs.get(parent.id, {}) if parent else {})
    seed_hashes = p.run_hashes.get(opt.id) or (p.run_hashes.get(parent.id, {}) if parent else {})
    skip = DEFERRED if defer else ()
    runs, hashes, rep = graph.refresh(opt, study_ctx(p, parent), seed_runs, seed_hashes,
                                      p.history if known else [], skip)
    for study in skip:  # coming back to an option keeps what it already had
        if study in known:
            runs[study] = known[study]
            hashes[study] = p.run_hashes.get(opt.id, {}).get(study, {})
    p.runs[opt.id], p.run_hashes[opt.id] = runs, hashes
    p.selected = opt.id
    del p.history[:-HISTORY_LIMIT]
    p.log.append(note)
    save(p)
    return RefreshInfo(option_id=opt.id, rerun=rep.rerun, reused=rep.reused)


def generate_option(pid: str, params: DesignParams, locks: list[str] | None = None,
                    parent_id: str | None = None, edits: list[Edit] | None = None,
                    defer: bool = False) -> tuple[DesignOption, RefreshInfo]:
    """An option from a recipe and any edits. The edits play again on whatever the recipe makes."""
    with _lock(pid):
        p = get(pid)
        parent = p.options.get(parent_id) if parent_id else None
        if parent_id and parent is None:
            raise KeyError(parent_id)
        base, base_curves, edits = _start_of(p, params, parent, edits, locks)
        opt = edits_mod.compose(p.site_bbl, site_polygon(p.site_bbl), p.brief, p.zoning, params,
                                edits, locks, parent, base, base_curves)
        info = _store(p, opt, parent, f"Built {opt.id} ({params.family}) from "
                      f"{parent_id or 'scratch'} with {len(opt.edits)} edit(s)", defer)
        return opt, info


def preview_option(pid: str, params: DesignParams, locks: list[str] | None = None,
                   parent_id: str | None = None, edits: list[Edit] | None = None,
                   with_metrics: bool = True) -> dict:
    """What an option would be, saving nothing: masses and quick numbers, while a slider moves."""
    p = get(pid)
    parent = p.options.get(parent_id) if parent_id else None
    site = site_polygon(p.site_bbl)
    base, base_curves, edits = _start_of(p, params, parent, edits, locks)
    opt = edits_mod.compose(p.site_bbl, site, p.brief, p.zoning, params, edits, locks, parent, base,
                            base_curves)
    out: dict = {"masses": [m.model_dump() for m in opt.masses],
                 "curves": [c.model_dump() for c in opt.curves],
                 "generated": opt.generated,
                 "trace": [t.model_dump() for t in opt.trace]}
    if with_metrics:
        m = run_metrics(opt, site, p.brief, "preview", parent, p.zoning)
        out["metrics"] = [x.model_dump() for x in m.metrics]
        out["checks"] = [x.model_dump() for x in m.checks]
    return out


def add_edit(pid: str, oid: str | None, edit: Edit, locks: list[str] | None = None,
             defer: bool = False) -> tuple[DesignOption, RefreshInfo]:
    """One new edit on an option (or on an empty lot). Unlike a replay, a new edit that cannot
    apply is refused: the designer is looking at it and needs to know why, now."""
    with _lock(pid):
        p = get(pid)
        base = p.options[oid] if oid else None
        held = list(base.locks if base and locks is None else locks or [])
        cutters = edit.params.get("cutters", []) if edit.kind == "difference" else []
        stuck = [t for t in [*edit.targets, *cutters] if t in held]
        if stuck:
            raise edits_mod.EditError(f"locked masses cannot change: {', '.join(stuck)}")
        params = base.params if base else DesignParams(family="manual")
        all_edits = [*(base.edits if base else []), edit]
        opt = edits_mod.compose(p.site_bbl, site_polygon(p.site_bbl), p.brief, p.zoning, params,
                                all_edits, held, base, _base_of(base), _base_curves_of(base))
        last = next((t for t in reversed(opt.trace) if t.params.get("edit") == edit.id), None)
        if last is None or not last.applied:
            raise edits_mod.EditError((last.reason if last else "The edit did not run.")
                                      .removeprefix("Skipped: "))
        info = _store(p, opt, base, f"{edit.kind} on {oid or 'an empty lot'}: {last.reason}", defer)
        return opt, info


def rebuild_option(pid: str, oid: str, defer: bool = False) -> tuple[DesignOption, RefreshInfo]:
    """The same recipe and edits under the current brief (a new floor height, say)."""
    p = get(pid)
    base = p.options[oid]
    return generate_option(pid, base.params, base.locks, oid, base.edits, defer)


def ensure_studies(pid: str, oid: str) -> RefreshInfo:
    """Run whatever this option's studies still need. The long part runs outside the lock, so
    edits made meanwhile do not wait for it. If the brief or zoning changed while it ran, the
    answer is out of date and is thrown away, not stored (review round 9: it overwrote newer
    results); the work is done again against the current brief."""
    for _ in range(4):
        with _lock(pid):
            p = get(pid)
            opt = p.options[oid]
            parent = p.options.get(opt.parent_id) if opt.parent_id else None
            own = dict(p.runs.get(oid, {}))
            hashes = dict(p.run_hashes.get(oid, {}))
            seed = dict(own)
            for study in graph.STUDIES:  # reusable from the parent if its inputs match
                if study not in seed and parent and study in p.runs.get(parent.id, {}):
                    seed[study] = p.runs[parent.id][study]
                    hashes.setdefault(study, p.run_hashes.get(parent.id, {}).get(study, {}))
            ctx = study_ctx(p, parent)
            brief, zoning = p.brief, p.zoning
        stale: list = []
        runs, new_hashes, rep = graph.refresh(opt, ctx, seed, hashes, stale)
        with _lock(pid):
            if p.brief is not brief or p.zoning is not zoning:
                continue
            changed = bool(rep.rerun) or set(runs) != set(own)
            p.runs[oid], p.run_hashes[oid] = runs, new_hashes
            if changed:
                p.history.extend(r for r in stale if r.option_id == oid)
                del p.history[:-HISTORY_LIMIT]
                save(p)
            return RefreshInfo(option_id=oid, rerun=rep.rerun, reused=rep.reused)
    raise RuntimeError("the brief kept changing while the studies ran")


MANUAL_VERSION = edits_mod.MANUAL_VERSION


def manual_option(pid: str, masses: list[Mass], parent_id: str | None = None,
                  note: str = "", op: OperationRecord | None = None
                  ) -> tuple[DesignOption, RefreshInfo]:
    """Save masses drawn or edited by hand (the viewport) as an option and run every study.

    Heights follow storeys: each mass is floors x the brief's floor-to-floor height, except a
    mass marked locked, which keeps its own height (it was carried from a parent). Nothing is
    clipped or corrected; the checks say what is wrong.
    """
    p = get(pid)
    parent = p.options.get(parent_id) if parent_id else None
    ftf = p.brief.floor_to_floor_m
    clean = []
    for m in masses:
        poly = to_polygon(m.footprint)
        if not poly.is_valid or poly.area < 1.0 or m.floors < 1:
            raise ValueError(f"mass {m.id}: footprint must be a valid polygon of 1 m2 or more "
                             "and at least one storey")
        clean.append(m.model_copy(update={
            "role": "manual" if m.role not in ("wing", "bar", "connector") else m.role,
            # Locked masses are kept exactly as they came, ring order included, so the lock
            # check (which compares coordinates) sees them unchanged.
            "footprint": m.footprint if m.locked else to_rings(poly),
            "height_m": m.height_m if m.locked else round(m.floors * ftf, 6),
            "created_by": m.created_by or "manual"}))
    gh = geometry_hash(clean)
    oid = "opt-" + gh[:10]
    locks = [m.id for m in clean if m.locked]
    opt = DesignOption(id=oid, site_bbl=p.site_bbl, parent_id=parent.id if parent else None,
                       family="manual", params=DesignParams(family="manual"), locks=locks,
                       method_version=MANUAL_VERSION, masses=clean, geometry_hash=gh,
                       generated=bool(clean), base_masses=clean,
                       curves=list(parent.curves) if parent else [],
                       base_curves=list(parent.curves) if parent else [],
                       trace=[op or OperationRecord(op="manual_edit", params={"masses": len(clean)},
                                                    applied=bool(clean),
                                                    reason=note or "Edited by hand in the viewport",
                                                    masses_out=[m.id for m in clean])])
    p.options[oid] = opt
    seed_runs = p.runs.get(oid) or (p.runs.get(parent.id, {}) if parent else {})
    seed_hashes = p.run_hashes.get(oid) or (p.run_hashes.get(parent.id, {}) if parent else {})
    runs, hashes, rep = graph.refresh(opt, study_ctx(p, parent if locks else None), seed_runs,
                                      seed_hashes, p.history if oid in p.runs else [])
    p.runs[oid], p.run_hashes[oid] = runs, hashes
    p.selected = oid
    p.log.append(f"Manual edit {oid} from {parent_id or 'scratch'}: {note}")
    save(p)
    return opt, RefreshInfo(option_id=oid, rerun=rep.rerun, reused=rep.reused)


def apply_verb(pid: str, oid: str, verb: str, targets: list[str], params: dict,
               locks: list[str] | None = None, defer: bool = False
               ) -> tuple[DesignOption, RefreshInfo]:
    """A spatial verb on some masses of an option, as an edit that later changes will replay.

    Masses named in `locks` (locked in the panel) count as locked: the verb refuses to change
    them and they stay locked in the result.
    """
    if verb not in verbs_mod.BY_NAME:
        raise verbs_mod.VerbError(f"unknown verb {verb!r}")
    edit = Edit(id="e-" + uuid.uuid4().hex[:8], kind="verb", targets=targets,
                params={"verb": verb, **params})
    return add_edit(pid, oid, edit, locks, defer)


def fill_option(pid: str, defer: bool = False) -> tuple[DesignOption, RefreshInfo]:
    """The envelope filled to the brief's target floor area (fill.py), saved as an option."""
    with _lock(pid):
        p = get(pid)
        opt = edits_mod.compose(p.site_bbl, site_polygon(p.site_bbl), p.brief, p.zoning,
                                DesignParams(family="fill"))
        if not opt.masses:
            raise ValueError(opt.trace[-1].reason if opt.trace else "nothing to fill")
        return opt, _store(p, opt, None, "Filled the envelope to the target", defer)


def local_context(bbl: str, radius: float = 200.0) -> dict:
    """Site and surrounding buildings in local metres, for the 3D viewport."""
    site = site_polygon(bbl)
    near = site.buffer(radius)
    ctx, _ = _context(bbl)
    sa = study_area()
    return {"crs": sa["crs"], "local_origin": sa["local_origin"], "site": _rings(site),
            "unknown_height_m": graph.perf_mod.UNKNOWN_HEIGHT_M,
            "context": [{"height_m": h, "footprint": _rings(poly)} for poly, h in ctx
                        if poly.intersects(near)]}


def update_brief(pid: str, brief: Brief) -> list[RefreshInfo]:
    """Change the brief and bring the options in view up to date, reporting what reran. Other
    options catch up when they are opened; until then their freshness says they are stale."""
    with _lock(pid):
        p = get(pid)
        if p.zoning is None or brief.housing_track != p.zoning.track:
            p.zoning = zoning_for(p.site_bbl, brief.housing_track)
            if p.brief.housing_track != brief.housing_track:
                brief = apply_zoning(brief, p.zoning)  # the track changes which limits apply
        p.brief = brief
        out = []
        for oid in dict.fromkeys([p.selected, *p.compare]):
            opt = p.options.get(oid) if oid else None
            if opt is None:
                continue
            parent = p.options.get(opt.parent_id) if opt.parent_id else None
            runs, hashes, rep = graph.refresh(opt, study_ctx(p, parent), p.runs.get(oid, {}),
                                              p.run_hashes.get(oid, {}), p.history)
            p.runs[oid], p.run_hashes[oid] = runs, hashes
            out.append(RefreshInfo(option_id=oid, rerun=rep.rerun, reused=rep.reused))
        del p.history[:-HISTORY_LIMIT]
        p.log.append("Brief updated")
        save(p)
        return out


def geometry_current(p: Project, opt: DesignOption) -> bool:
    """Would the recipe and edits still build this? They read the brief (floor height, target)
    and zoning. Masses saved by hand have no recipe, but their heights still follow storeys."""
    if opt.family == "manual" and not opt.edits:
        ftf = p.brief.floor_to_floor_m
        return all(m.locked or abs(m.height_m - m.floors * ftf) < 1e-3 for m in opt.masses)
    parent = p.options.get(opt.parent_id) if opt.parent_id else None
    return opt.id == edits_mod.option_key(p.site_bbl, opt.params, p.brief, p.zoning, opt.edits,
                                          opt.locks, parent, opt.base_masses, None,
                                          opt.base_curves)


def freshness_of(p: Project, oid: str) -> dict[str, str]:
    opt = p.options[oid]
    parent = p.options.get(opt.parent_id) if opt.parent_id else None
    f = graph.check_freshness(opt, study_ctx(p, parent), p.runs.get(oid, {}))
    return {"geometry": "current" if geometry_current(p, opt) else "stale", **f}


def freshness(pid: str) -> dict[str, dict[str, str]]:
    p = project_snapshot(pid)
    return {oid: freshness_of(p, oid) for oid in p.options}


def set_compare(pid: str, option_ids: list[str]) -> Project:
    p = get(pid)
    p.compare = [o for o in option_ids if o in p.options][:4]
    save(p)
    return p


def select(pid: str, oid: str | None) -> Project:
    """Record which option the designer is looking at, so a reload restores it. None means none:
    the empty lot, after undoing the first drawing."""
    p = get(pid)
    if oid is not None and oid not in p.options:
        raise KeyError(oid)
    p.selected = oid
    save(p)
    return p


def explore(pid: str, budget: int = 40, seed: int = 1) -> dict:
    """Simple reproducible random search: the baseline any smarter method must beat.

    Samples parameters across both families with a fixed seed and budget, evaluates metrics
    only (fast), and returns every candidate with its outcome plus a small shortlist.
    """
    p = get(pid)
    rng = random.Random(seed)
    site = site_polygon(p.site_bbl)
    t0 = time.perf_counter()
    rows = []
    for _ in range(budget):
        fam = rng.choice(["court", "bars"])
        prm = DesignParams(
            family=fam, floors=rng.randint(3, 8), depth_m=rng.choice([9.0, 10.0, 11.0, 12.0, 14.0]),
            passage_sides=rng.choice([[], [], ["N"], ["E"], ["S"], ["W"]]) if fam == "court"
            else [],
            step_sides=rng.choice([[], [], ["S"], ["N"]]) if fam == "court" else [],
            step_floors=rng.randint(1, 3),
            bar_axis=rng.choice(["east_west", "north_south", "site_long"]),
            connector=rng.random() < 0.3 if fam == "bars" else False)
        opt = generate(p.site_bbl, site, p.brief, prm)
        m = run_metrics(opt, site, p.brief, "explore", zoning=p.zoning)
        mv = {x.key: x.value for x in m.metrics}
        fails = [c.key for c in m.checks if c.assessment == "fail"]
        rows.append({"params": prm.model_dump(), "option_id": opt.id, "generated": opt.generated,
                     "far": mv.get("far"), "coverage": mv.get("coverage"),
                     "units_est": mv.get("units_est"), "fails": fails,
                     "signature": _signature(opt)})
    ok = [r for r in rows if r["generated"] and not r["fails"]]
    shortlist, seen = [], set()
    for r in sorted(ok, key=lambda r: -(r["far"] or 0)):
        if r["signature"] in seen:
            continue
        seen.add(r["signature"])
        shortlist.append(r)
        if len(shortlist) == 6:
            break
    return {
        "method": "seeded random sample, metrics only", "seed": seed, "budget": budget,
        "runtime_ms": (time.perf_counter() - t0) * 1000,
        "counts": {"sampled": len(rows), "not_generated": sum(not r["generated"] for r in rows),
                   "failed_checks": sum(r["generated"] and bool(r["fails"]) for r in rows),
                   "acceptable": len(ok)},
        "note": "No acceptable option within this budget does not mean none exists.",
        "shortlist": shortlist, "candidates": rows,
    }


def _signature(opt: DesignOption) -> str:
    """Coarse spatial organisation, used to keep the shortlist diverse."""
    pr = opt.params
    if opt.family == "court":
        return f"court|passage={pr.passage_sides}|step={pr.step_sides}|n={len(opt.masses)}"
    return f"bars|axis={pr.bar_axis}|link={pr.connector}|n={len(opt.masses)}"


def appraise_sites(brief: Brief | None = None) -> list[SiteAppraisal]:
    """Compare the three candidate lots. Permitted capacity is from declared inputs only."""
    brief = brief or Brief()
    out = []
    for s in candidates():
        site = site_polygon(s.bbl)
        cap = brief.planning_far_cap.value
        court = generate(s.bbl, site, brief, DesignParams(family="court", depth_m=10.0))
        bars = generate(s.bbl, site, brief, DesignParams(family="bars", depth_m=12.0))
        ctx, _ = _context(s.bbl)
        near = [(p, hgt) for p, hgt in ctx if p.distance(site) < 30]
        tallest = max((hgt for _, hgt in near if hgt is not None), default=None)
        nbars = sum(1 for m in bars.masses if m.role == "bar")
        mets = [
            Metric(key="site_area", label="Site area", value=s.site_area_m2, unit="m2",
                   kind="geometric"),
            Metric(key="pluto_area", label="PLUTO lot area", value=s.pluto_lot_area_m2, unit="m2",
                   kind="source", note="Department of Finance record, not the polygon"),
            Metric(key="capacity_gfa", label="Permitted GFA at declared FAR cap",
                   value=None if cap is None else cap * s.site_area_m2, unit="m2",
                   kind="declared", note=brief.planning_far_cap.source),
            Metric(key="neighbours_30m", label="Buildings within 30 m", value=len(near),
                   unit="count", kind="geometric"),
            Metric(key="tallest_neighbour", label="Tallest within 30 m", value=tallest, unit="m",
                   kind="source"),
            Metric(key="bars_fit", label="12 m bars that fit", value=nbars, unit="count",
                   kind="geometric"),
        ]
        chks = [Check(key="court_fits", label="10 m perimeter court fits",
                      assessment="pass" if court.generated else "fail", kind="geometric",
                      basis=court.method_version,
                      explanation=next((t.reason for t in court.trace
                                        if t.op == "perimeter_court"), ""))]
        out.append(SiteAppraisal(bbl=s.bbl, metrics=mets, checks=chks, unknowns=[
            "Availability and any existing HPD project: not checked",
            "Current R6 zoning rules after City of Yes: not encoded",
            "Ground conditions, utilities and flood risk: not assessed",
        ]))
    return out


# ------------------------------------------------------------------ geometry for clients


def option_geojson(opt: DesignOption) -> dict:
    feats = []
    for m in opt.masses:
        feats.append({"type": "Feature", "geometry": local_to_wgs84(to_polygon(m.footprint)),
                      "properties": {"id": m.id, "role": m.role, "floors": m.floors,
                                     "height_m": m.height_m, "base_m": m.base_m,
                                     "locked": m.locked}})
    return {"type": "FeatureCollection", "features": feats}


def solar_points_geojson(run) -> dict:
    """Sun-hour grid points as WGS84 GeoJSON for display. Values stay in local metres in runs."""
    out = {}
    for day, d in run.data.get("days", {}).items():
        feats = []
        for x, y, hrs in d["points"]:
            g = local_to_wgs84(Point(x, y))
            feats.append({"type": "Feature", "geometry": g, "properties": {"h": hrs}})
        out[day] = {"type": "FeatureCollection", "features": feats}
    return out


def rhino_payload(pid: str, oid: str) -> dict:
    """Geometry for Rhino in local metres, plus everything needed to place it in the world."""
    p = get(pid)
    opt = p.options[oid]
    sloped = [m.id for m in opt.masses if m.solid is not None]
    if sloped:  # the plug-in bakes plans pushed up; it would bake the wrong shape (v1.0.1)
        raise ValueError(f"The Rhino bake takes straight masses only; {', '.join(sloped[:3])} "
                         "are sloped. Export a .3dm from Decide instead.")
    sa = study_area()
    site = site_polygon(p.site_bbl)
    ctx, _ = _context(p.site_bbl)
    near = site.buffer(120)
    return {
        "units": "m", "crs": sa["crs"], "local_origin": sa["local_origin"],
        "option": {"id": opt.id, "family": opt.family, "site_bbl": opt.site_bbl},
        "site": [list(map(list, r)) for r in _rings(site)],
        "masses": [{"id": m.id, "role": m.role, "floors": m.floors, "height_m": m.height_m,
                    "base_m": m.base_m, "locked": m.locked,
                    "footprint": [list(map(list, r)) for r in m.footprint]}
                   for m in opt.masses],
        "floor_to_floor_m": p.brief.floor_to_floor_m,
        "unknown_height_m": graph.perf_mod.UNKNOWN_HEIGHT_M,
        "context": [{"height_m": hgt, "footprint": [list(map(list, r)) for r in _rings(poly)]}
                    for poly, hgt in ctx if poly.intersects(near)],
    }


def _rings(poly):
    return [list(poly.exterior.coords)] + [list(i.coords) for i in poly.interiors]


def context_geojson(bbl: str | None = None) -> dict:
    """Buildings and lots around a site (or the original study area) for the map."""
    from .sites import _source

    sa = _source(bbl) if bbl else study_area()
    feats = []
    for b in sa["buildings"]:
        feats.append({"type": "Feature", "geometry": local_to_wgs84(from_geojson(b["geometry"])),
                      "properties": {"height_m": b["height_m"], "kind": "building"}})
    lots = []
    for lot in sa["lots"]:
        lots.append({"type": "Feature", "geometry": local_to_wgs84(from_geojson(lot["geometry"])),
                     "properties": {"bbl": lot["bbl"], "candidate": lot["bbl"] == bbl
                                    if bbl else lot["is_candidate"],
                                    "zone": lot["zone_dist1"], "land_use": lot["land_use"]}})
    return {"buildings": {"type": "FeatureCollection", "features": feats},
            "lots": {"type": "FeatureCollection", "features": lots}}


_LABEL = {"floors": "storeys", "depth_m": "depth", "step_sides": "roof step",
          "step_floors": "step by", "passage_sides": "passage", "connector": "link",
          "bar_axis": "axis", "edge_offset_m": "offset"}


def _show(v) -> str:
    if v is None or v == []:
        return "none"
    if isinstance(v, list):
        return "+".join(v)
    if isinstance(v, float):
        return f"{v:g}"
    return str(v)


def repair(pid: str, oid: str, locks: list[str] | None = None, max_evals: int = 800) -> dict:
    """Find the least disruptive passing variant of an option, keeping its family and locks.

    Searches a declared finite neighbourhood of the option's parameters (fewer or equal storeys,
    depth within 2 m, roof step and passage choices). If every point is evaluated, "nothing
    found" is a true statement about that neighbourhood. Disruption is the built volume that
    differs between the two options (compared in physical elevation bands, so height changes
    count), divided by the original volume. Removing the top storey of a 5-storey block is
    about 0.2; changing nothing is 0.
    """
    p = get(pid)
    base = p.options[oid]
    if base.family in ("manual", "fill"):
        return {"method": "none", "exhaustive": False, "size": 0, "evaluated": 0, "passing": 0,
                "statement": "Repair searches a court or bar recipe's settings, and this option "
                             "has none to search. Change it in the viewport, or lower the target.",
                "results": []}
    if not base.generated:
        return {"method": "none", "exhaustive": False, "size": 0, "evaluated": 0, "passing": 0,
                "statement": "Nothing to repair: this option was not generated. See its trace.",
                "results": []}
    locks = list(base.locks if locks is None else locks)
    site = site_polygon(p.site_bbl)
    t0 = time.perf_counter()
    bp = base.params
    floors = range(max(1, bp.floors - 4), bp.floors + 1)
    depths = sorted({max(6.0, bp.depth_m + d) for d in (-2.0, -1.0, 0.0, 1.0, 2.0)})
    if base.family == "court":
        extra = [{"step_sides": s, "step_floors": k, "passage_sides": ps}
                 for s in (bp.step_sides, [], ["S"], ["N"]) for k in (1, 2, 3)
                 for ps in (bp.passage_sides, [], ["S"])]
    else:
        extra = [{"connector": c} for c in dict.fromkeys([bp.connector, False])]
    space = [(f, d, e) for f in floors for d in depths for e in extra]
    # Remove duplicates that produce identical parameter sets.
    seen, grid = set(), []
    for f, d, e in space:
        prm = bp.model_copy(update={"floors": f, "depth_m": d, **e})
        key = json.dumps(prm.model_dump(), sort_keys=True)
        if key not in seen:
            seen.add(key)
            grid.append(prm)
    base_gfa = run_metrics(base, site, p.brief, "repair", zoning=p.zoning)
    base_gfa = next(m.value for m in base_gfa.metrics if m.key == "gfa")
    evaluated, rows, seen_geom = 0, [], set()
    for prm in grid[:max_evals]:
        evaluated += 1
        # The designer's edits come along: repair changes the recipe underneath them.
        opt = edits_mod.compose(p.site_bbl, site, p.brief, p.zoning, prm, base.edits, locks,
                                base if locks else None)
        if not opt.generated or opt.geometry_hash in seen_geom:
            continue
        seen_geom.add(opt.geometry_hash)
        m = run_metrics(opt, site, p.brief, "repair", base if locks else None, p.zoning)
        fails = [c.key for c in m.checks if c.assessment == "fail"]
        if fails:
            continue
        diff, base_vol = volume_difference(base, opt)
        disruption = diff / base_vol if base_vol else None
        gfa = next(x.value for x in m.metrics if x.key == "gfa")
        changes = [f"{_LABEL.get(k, k)} {_show(getattr(bp, k))}→{_show(getattr(prm, k))}"
                   for k in DesignParams.model_fields
                   if getattr(prm, k) != getattr(bp, k)
                   and not (k == "step_floors" and not prm.step_sides)]
        rows.append({"params": prm.model_dump(), "option_id": opt.id,
                     "disruption": disruption, "gfa": gfa,
                     "gfa_change": (gfa - base_gfa) / base_gfa if base_gfa else None,
                     "far": next(x.value for x in m.metrics if x.key == "far"),
                     "changes": changes})
    rows.sort(key=lambda r: (round(r["disruption"], 3), -r["gfa"]))
    exhaustive = evaluated == len(grid)
    return {
        "method": "exhaustive search of a declared neighbourhood" if exhaustive
        else f"first {evaluated} of {len(grid)} neighbourhood points",
        "neighbourhood": f"storeys {floors.start}-{floors.stop - 1}, depth "
                         f"{depths[0]}-{depths[-1]} m, {len(extra)} roof/passage/link variants; "
                         f"family '{base.family}' and {len(locks)} lock(s) kept",
        "size": len(grid), "evaluated": evaluated, "exhaustive": exhaustive,
        "passing": len(rows), "runtime_ms": (time.perf_counter() - t0) * 1000,
        "disruption": "built volume that differs (by physical height) as a share of the "
                      "original volume",
        "checks_used": "metrics checks (FAR cap, height, depth, inside lot, overlap, spacing, "
                       "locks). The sun study is not rerun for each candidate.",
        "statement": ("No passing variant exists in this neighbourhood." if exhaustive
                      else "No passing variant found within the evaluation budget; "
                           "this does not mean none exists.") if not rows else
                     f"{len(rows)} passing variants; the least disruptive are listed.",
        "results": rows[:6],
    }
