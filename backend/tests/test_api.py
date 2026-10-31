"""End-to-end through HTTP: create, generate, develop with a lock, change brief, reload."""

from fastapi.testclient import TestClient

from multitude import service
from multitude.api import app

c = TestClient(app)
ELTON = "3044480001"


def test_workflow_and_staleness(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "PROJECTS_DIR", tmp_path)
    pid = c.post("/api/projects", json={"name": "t", "site_bbl": ELTON}).json()["id"]

    a = c.post(f"/api/projects/{pid}/options",
               json={"params": {"family": "court", "floors": 4, "depth_m": 10}}).json()
    assert a["refresh"]["rerun"] == {s: ["first run"] for s in ("metrics", "solar", "strategies",
                                                                "structure", "performance")}
    oid = a["option"]["id"]
    assert all(v == "current" for v in a["freshness"].values())

    # Develop: lock a wing, raise the floors. Geometry changes, so everything reruns.
    b = c.post(f"/api/projects/{pid}/options", json={
        "params": {"family": "court", "floors": 6, "depth_m": 10},
        "locks": ["court.wing.N1"], "parent_id": oid}).json()
    assert set(b["refresh"]["rerun"]) == {"metrics", "solar", "strategies", "structure",
                                          "performance"}
    assert "geometry" in b["refresh"]["rerun"]["solar"]
    checks = {x["key"]: x["assessment"] for x in b["runs"]["metrics"]["checks"]}
    assert checks["locks"] == "pass"

    # Change only the average home size: metrics rerun; solar and strategies stay current.
    brief = c.get(f"/api/projects/{pid}").json()["project"]["brief"]
    brief["avg_unit_gia_m2"]["value"] = 85.0
    shown = b["option"]["id"]
    info = {i["option_id"]: i for i in c.put(f"/api/projects/{pid}/brief", json=brief).json()}
    assert info[shown]["rerun"] == {"metrics": ["brief"]}
    assert set(info[shown]["reused"]) == {"solar", "strategies", "structure", "performance"}
    # An option out of view is not recomputed yet, and says so; opening it brings it up to date.
    assert oid not in info
    assert c.get(f"/api/projects/{pid}").json()["freshness"][oid]["metrics"] == "stale"
    assert c.get(f"/api/projects/{pid}/options/{oid}").json()["freshness"]["metrics"] == "current"

    # Reload from disk in a fresh process state: same results and all still current.
    service._PROJECTS.clear()
    p = c.get(f"/api/projects/{pid}").json()
    assert p["freshness"][oid] == {"geometry": "current", "metrics": "current",
                                   "solar": "current", "strategies": "current",
                                   "structure": "current", "performance": "current"}
    assert len(p["history"]) >= 1 and all(r["freshness"] == "stale" for r in p["history"])

    r = c.get(f"/api/projects/{pid}/options/{oid}/rhino").json()
    assert r["units"] == "m" and r["masses"] and r["local_origin"]["x"] == 310516


def test_explore_is_reproducible(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "PROJECTS_DIR", tmp_path)
    pid = c.post("/api/projects", json={"site_bbl": ELTON}).json()["id"]
    a = c.post(f"/api/projects/{pid}/explore", json={"budget": 20, "seed": 7}).json()
    b = c.post(f"/api/projects/{pid}/explore", json={"budget": 20, "seed": 7}).json()
    assert [r["option_id"] for r in a["candidates"]] == [r["option_id"] for r in b["candidates"]]
    assert a["counts"]["sampled"] == 20


def test_study_keys_include_the_code_they_run():
    """Review round 8: a change to shared code (geometry.py) must make every study that uses it
    stale, without anyone bumping a version."""
    from multitude import codeprint

    a = codeprint.fingerprint("def f(x):\n    '''doc'''\n    return x + 1\n")
    assert a == codeprint.fingerprint("def f(x):\n    # comment\n    return x + 1\n")
    assert a != codeprint.fingerprint("def f(x):\n    return x + 2\n")
    for study in ("metrics", "solar", "structure"):
        assert "geometry.py" in codeprint.STUDY_CODE[study]
    assert all("graph.py" in files for files in codeprint.STUDY_CODE.values())
