"""Decision sheet payload: everything one printed page needs, in local metres.

The sheet is the record of a decision at RIBA Stage 1-2: the selected option, the alternatives
considered, the evidence behind each number, and what is still unknown.
"""

from __future__ import annotations

import subprocess
from datetime import UTC, datetime

from . import service
from .data.nyc import ROOT
from .sites import study_area
from .sites import summary as site_summary

SHEET_VERSION = "sheet/0.1.0"


def _commit() -> str | None:
    r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                       cwd=ROOT)
    return r.stdout.strip() or None


def sheet_payload(pid: str, oid: str) -> dict:
    p = service.get(pid)
    opt = p.options[oid]
    runs = p.runs.get(oid, {})
    rh = service.rhino_payload(pid, oid)  # site, masses and nearby context in local metres
    site = site_summary(p.site_bbl)
    solar = runs.get("solar")
    sun = solar.data.get("days", {}).get("mar21", {}).get("points", []) if solar else []

    def summary(o_id: str) -> dict:
        o = p.options[o_id]
        r = p.runs.get(o_id, {})
        m = {x.key: x.value for x in r["metrics"].metrics} if "metrics" in r else {}
        s = {x.key: x.value for x in r["solar"].metrics} if "solar" in r else {}
        fails = [c.key for run in r.values() for c in run.checks if c.assessment == "fail"]
        fresh = service.freshness(pid).get(o_id, {})
        # Execution problems are reported separately from failed checks, never as "none".
        problems = [f"{k} error" for k, run in r.items() if run.exec_state == "error"]
        problems += [f"{k} {v}" for k, v in fresh.items() if v != "current"]
        return {"id": o_id, "family": o.family,
                "floors": max((m.floors for m in o.masses), default=0),
                "depth_m": o.params.depth_m, "locks": len(o.locks), "far": m.get("far"),
                "units_est": m.get("units_est"), "coverage": m.get("coverage"),
                "sun2h_mar21": s.get("sun2h_mar21"), "fails": fails, "problems": problems}

    considered = list(dict.fromkeys([*p.compare, oid]))
    return {
        "sheet_version": SHEET_VERSION,
        "generated_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "commit": _commit(),
        "project": {"id": p.id, "name": p.name, "created_utc": p.created_utc},
        "site": site.model_dump(exclude={"footprint"}),
        "study_area": study_area()["study_area"]["name"],
        "crs": rh["crs"], "local_origin": rh["local_origin"],
        "sources": [{"file": s["file"], "url": s["url"], "retrieved_utc": s["retrieved_utc"],
                     "sha256": s["sha256"][:12]} for s in p.data_sources],
        "brief": p.brief.model_dump(),
        "option": opt.model_dump(),
        "geometry": {
            "site": rh["site"],
            "masses": rh["masses"],
            "context": rh["context"],
            "sun_mar21": sun,
        },
        "runs": {k: r.model_dump(exclude={"data"}) for k, r in runs.items()},
        "exec_state": {k: {"state": r.exec_state, "error": r.error} for k, r in runs.items()},
        "freshness": service.freshness(pid).get(oid, {}),
        "alternatives": [summary(o) for o in considered if o in p.options],
        "unknowns": [
            "Zoning: FAR, heights, setbacks, rear yard and lot coverage are read from the Zoning "
            "Resolution text (R6 and R7 only) and not checked by a zoning professional. "
            + "; ".join(p.zoning.not_encoded if p.zoning else []) + " are not encoded.",
            "Site availability and any existing HPD project: not checked.",
            "Sun on the ground and walls is clear-sky geometry with no weather file. Daylight and "
            "energy come from one assumed room type, with no blinds. Wind is not modelled.",
            "Party walls are not deducted from facade areas.",
        ],
    }
