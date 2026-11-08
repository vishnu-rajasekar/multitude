"""HTTP API. Thin: validates input, calls service commands, shapes responses for clients.

Run: uv run uvicorn multitude.api:app --reload --port 8000
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import service
from .contracts import SCHEMA_VERSION, Brief, DesignParams, Edit, Mass
from .sheet import sheet_payload
from .sites import candidates, study_area

app = FastAPI(title="Multitude API", version="0.1.0")
# The API has no login, so only this machine's pages may use it: a web page from anywhere else must
# not be able to read or change saved work, nor reach it by renaming itself (DNS rebinding). The
# Rhino panel loads the app from the same address. MULTITUDE_ALLOWED_HOSTS adds others (commas).
_HOSTS = ["127.0.0.1", "localhost", "testserver"] + [
    h.strip() for h in os.environ.get("MULTITUDE_ALLOWED_HOSTS", "").split(",") if h.strip()
]
_ORIGIN = re.compile(rf"^https?://({'|'.join(re.escape(h) for h in _HOSTS)})(:\d+)?$")


@app.middleware("http")
async def only_local_pages(request: Request, call_next):
    origin = request.headers.get("origin")
    if origin is not None and not _ORIGIN.match(origin):
        return JSONResponse({"detail": "This address may not use the Multitude API."}, 403)
    return await call_next(request)


app.add_middleware(
    CORSMiddleware, allow_origin_regex=_ORIGIN.pattern, allow_methods=["*"], allow_headers=["*"]
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=_HOSTS)


class NewProject(BaseModel):
    name: str = "Untitled study"
    site_bbl: str
    brief: Brief | None = None


class NewOption(BaseModel):
    params: DesignParams
    locks: list[str] = []
    parent_id: str | None = None
    edits: list[Edit] = []  # played on whatever the recipe makes
    defer: bool = False  # answer after the quick studies; the rest follow on request


class NewEdit(BaseModel):
    edit: Edit
    locks: list[str] | None = None  # the panel's lock list; None keeps stored locks
    defer: bool = False


class Deferred(BaseModel):
    defer: bool = False


class Explore(BaseModel):
    budget: int = 40
    seed: int = 1


class Compare(BaseModel):
    option_ids: list[str]


def _project(pid: str):
    try:
        return service.get(pid)
    except KeyError:
        raise HTTPException(404, f"No project {pid}") from None


def _option_view(p, oid: str) -> dict:
    opt = p.options[oid]
    runs = p.runs.get(oid, {})
    fresh = service.freshness_of(p, oid)
    # Pending means anything not current: missing, or stale after a brief change (review round 9).
    view = {"option": opt.model_dump(), "geojson": service.option_geojson(opt),
            "runs": {k: r.model_dump(exclude={"data"}) for k, r in runs.items()},
            "freshness": fresh,
            "pending": [s for s in service.graph.STUDIES if fresh.get(s) != "current"]}
    if "solar" in runs:
        view["solar_points"] = service.solar_points_geojson(runs["solar"])
    if "performance" in runs:
        view["rooms"] = runs["performance"].data.get("rooms", [])
    return view


@app.get("/api/health")
def health():
    return {"ok": True, "schema": SCHEMA_VERSION}


@app.get("/api/study-area")
def get_study_area():
    sa = study_area()
    return {"study_area": sa["study_area"], "crs": sa["crs"], "local_origin": sa["local_origin"],
            "sources": sa["sources"], "notes": sa["notes"],
            "candidates": [c.model_dump() for c in candidates()],
            "candidates_geojson": {
                "type": "FeatureCollection",
                "features": [{"type": "Feature", "geometry": service.local_to_wgs84(
                    service.site_polygon(c.bbl)), "properties": {"bbl": c.bbl,
                                                                 "address": c.address}}
                    for c in candidates()]},
            "context": service.context_geojson()}


@app.post("/api/sites/appraisal")
def appraisal(brief: Brief | None = None):
    return [a.model_dump() for a in service.appraise_sites(brief)]


@app.get("/api/city/candidates")
def city_candidates():
    """Vacant R6 and R7 lots across NYC (PLUTO), for the site map."""
    from .data.city import candidates as city
    from .sites import is_multipart

    fc = city()
    out = []
    for f in fc["features"]:
        if is_multipart(f["geometry"]):
            continue  # several separate pieces: not supported, so not offered
        f["properties"]["bbl"] = str(f["properties"]["BBL"])
        out.append(f)
    return {"type": "FeatureCollection", "features": out}


@app.post("/api/sites/{bbl}/prepare")
def prepare_site(bbl: str):
    """Make a lot ready for a study: fetch its surroundings the first time, then summarise."""
    from .data.city import fetch_pack
    from .sites import summary

    try:
        try:
            s = summary(bbl)
        except KeyError:
            fetch_pack(bbl)
            s = summary(bbl)
    except KeyError:
        raise HTTPException(404, f"Unknown lot {bbl}") from None
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    return {"site": s.model_dump(), "context": service.context_geojson(bbl),
            "zoning": service.zoning_view(bbl, "standard")}


@app.get("/api/sites/{bbl}/local")
def site_local(bbl: str):
    try:
        return service.local_context(bbl)
    except KeyError:
        raise HTTPException(404, f"Unknown lot {bbl}") from None


@app.get("/api/sites/{bbl}/zoning")
def site_zoning(bbl: str, track: str = "standard"):
    if track not in ("standard", "qualifying_affordable"):
        raise HTTPException(422, "track must be standard or qualifying_affordable")
    try:
        return service.zoning_view(bbl, track)
    except KeyError:
        raise HTTPException(404, f"Unknown lot {bbl}") from None


@app.get("/api/projects")
def projects():
    return service.list_saved()


@app.post("/api/projects")
def create(body: NewProject):
    try:
        return service.create_project(body.name, body.site_bbl, body.brief).model_dump()
    except KeyError:
        raise HTTPException(404, f"Unknown lot {body.site_bbl}") from None


@app.get("/api/projects/{pid}")
def project(pid: str):
    _project(pid)
    # A copy: reading the options while one was being added failed with a server error.
    p = service.project_snapshot(pid)
    return {"project": p.model_dump(exclude={"runs", "history"}),
            "history": [r.model_dump(exclude={"data"}) for r in p.history],
            "freshness": service.freshness(pid)}


@app.post("/api/projects/{pid}/options")
def new_option(pid: str, body: NewOption):
    p = _project(pid)
    try:
        opt, info = service.generate_option(pid, body.params, body.locks, body.parent_id,
                                            body.edits, body.defer)
    except KeyError as e:
        raise HTTPException(404, f"Unknown option {e}") from None
    return {**_option_view(p, opt.id), "refresh": info.model_dump()}


@app.post("/api/projects/{pid}/preview")
def preview(pid: str, body: NewOption, metrics: bool = True):
    """What an option would be, saving nothing. Called while a slider or a verb is being set."""
    _project(pid)
    return service.preview_option(pid, body.params, body.locks, body.parent_id, body.edits, metrics)


@app.post("/api/projects/{pid}/edits")
def add_edit(pid: str, body: NewEdit, oid: str | None = None):
    """One new edit on an option, or on the empty lot when no option is given."""
    p = _project(pid)
    if oid is not None and oid not in p.options:
        raise HTTPException(404, f"Unknown option {oid}")
    try:
        opt, info = service.add_edit(pid, oid, body.edit, body.locks, body.defer)
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    return {**_option_view(p, opt.id), "refresh": info.model_dump()}


@app.post("/api/projects/{pid}/options/{oid}/rebuild")
def rebuild(pid: str, oid: str, body: Deferred):
    """The same recipe and edits under the current brief."""
    p = _project(pid)
    if oid not in p.options:
        raise HTTPException(404, f"Unknown option {oid}")
    opt, info = service.rebuild_option(pid, oid, body.defer)
    return {**_option_view(p, opt.id), "refresh": info.model_dump()}


@app.post("/api/projects/{pid}/options/{oid}/studies")
def studies(pid: str, oid: str):
    """Run the studies an edit left for later."""
    p = _project(pid)
    if oid not in p.options:
        raise HTTPException(404, f"Unknown option {oid}")
    info = service.ensure_studies(pid, oid)
    return {**_option_view(p, oid), "refresh": info.model_dump()}


class VerbCall(BaseModel):
    verb: str
    targets: list[str]
    params: dict = {}
    locks: list[str] | None = None  # the panel's lock list; None keeps stored flags
    defer: bool = False


@app.get("/api/climate")
def climate():
    from .climate import summary

    return summary()


@app.get("/api/climate/charts")
def climate_charts(bbl: str):
    from .climate import charts

    lat, lon = service.site_latlon(bbl)
    return charts(round(lat, 3), round(lon, 3))


@app.get("/api/envelope")
def envelope(system: str = "rainscreen", frame: str = "aluminium", glass: str = "double_solar",
             layout: str = "punched", wwr: float = 0.4):
    """The facade's build-up, U-values and surface checks (envelope.py), for the Facade tab."""
    from .climate import summary
    from .envelope import FRAMES, GLASSES, SYSTEMS, describe
    from .windows import MAX_WWR, MIN_WWR

    known = system in SYSTEMS and frame in FRAMES and glass in GLASSES and layout in MAX_WWR
    if not known:
        raise HTTPException(422, "unknown facade system, frame, glass or window layout")
    w = min(MAX_WWR[layout], max(MIN_WWR, wwr))
    coldest = min(m["mean_c"] for m in summary()["monthly"])
    return describe(system, frame, glass, layout, w, coldest)


@app.get("/api/verbs")
def verbs():
    from .verbs import catalogue

    return catalogue()


@app.post("/api/projects/{pid}/options/{oid}/verb")
def apply_verb(pid: str, oid: str, body: VerbCall):
    from .verbs import VerbError

    p = _project(pid)
    if oid not in p.options:
        raise HTTPException(404, f"Unknown option {oid}")
    try:
        opt, info = service.apply_verb(pid, oid, body.verb, body.targets, body.params, body.locks,
                                       body.defer)
    except (VerbError, ValueError) as e:
        raise HTTPException(422, str(e)) from None
    return {**_option_view(p, opt.id), "refresh": info.model_dump()}


@app.post("/api/projects/{pid}/options/fill")
def fill_envelope(pid: str, body: Deferred | None = None):
    p = _project(pid)
    try:
        opt, info = service.fill_option(pid, bool(body and body.defer))
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    return {**_option_view(p, opt.id), "refresh": info.model_dump()}


class ManualOption(BaseModel):
    masses: list[Mass]
    parent_id: str | None = None
    note: str = ""


@app.post("/api/projects/{pid}/options/manual")
def new_manual_option(pid: str, body: ManualOption):
    p = _project(pid)
    try:
        opt, info = service.manual_option(pid, body.masses, body.parent_id, body.note)
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    return {**_option_view(p, opt.id), "refresh": info.model_dump()}


@app.get("/api/projects/{pid}/options/{oid}")
def option(pid: str, oid: str, lazy: bool = False):
    """An option with its studies complete, unless `lazy` asks for what is there now."""
    p = _project(pid)
    if oid not in p.options:
        raise HTTPException(404, f"No option {oid}")
    if not lazy:
        service.ensure_studies(pid, oid)
    return _option_view(p, oid)


@app.put("/api/projects/{pid}/brief")
def brief(pid: str, body: Brief):
    _project(pid)
    return [i.model_dump() for i in service.update_brief(pid, body)]


@app.put("/api/projects/{pid}/compare")
def compare(pid: str, body: Compare):
    _project(pid)
    return service.set_compare(pid, body.option_ids).compare


class Select(BaseModel):
    option_id: str | None = None


@app.put("/api/projects/{pid}/selected")
def select(pid: str, body: Select):
    _project(pid)
    try:
        return service.select(pid, body.option_id).selected
    except KeyError:
        raise HTTPException(404, f"No option {body.option_id}") from None


@app.post("/api/projects/{pid}/explore")
def explore(pid: str, body: Explore):
    _project(pid)
    return service.explore(pid, body.budget, body.seed)


class Repair(BaseModel):
    locks: list[str] | None = None
    max_evals: int = 800


@app.post("/api/projects/{pid}/options/{oid}/repair")
def repair(pid: str, oid: str, body: Repair):
    p = _project(pid)
    if oid not in p.options:
        raise HTTPException(404, f"No option {oid}")
    return service.repair(pid, oid, body.locks, body.max_evals)


@app.get("/api/projects/{pid}/options/{oid}/sheet")
def sheet(pid: str, oid: str):
    p = _project(pid)
    if oid not in p.options:
        raise HTTPException(404, f"No option {oid}")
    service.ensure_studies(pid, oid)
    return sheet_payload(pid, oid)


@app.get("/api/projects/{pid}/options/{oid}/rhino")
def rhino(pid: str, oid: str):
    p = _project(pid)
    if oid not in p.options:
        raise HTTPException(404, f"No option {oid}")
    try:
        return service.rhino_payload(pid, oid)
    except ValueError as err:
        raise HTTPException(409, str(err)) from None


# Serve the built web app from the same origin (browser and Rhino panel use one URL).
_DIST = Path(__file__).resolve().parents[2] / "web" / "dist"
if _DIST.exists():
    app.mount("/", StaticFiles(directory=_DIST, html=True), name="web")
