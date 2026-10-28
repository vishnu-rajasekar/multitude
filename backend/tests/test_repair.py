"""Repair: least disruptive passing variant, locks kept, honest when nothing exists."""

from multitude import service
from multitude.contracts import Brief, Declared, DesignParams
from multitude.metrics import run_metrics
from multitude.sites import site_polygon

ASHFORD = "3044460100"


def test_repair_finds_passing_variants_and_keeps_locks(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "PROJECTS_DIR", tmp_path)
    p = service.create_project("t", ASHFORD)
    # Lock a 4-storey wing (12 m, under the 45 ft base height): a locked 5-storey wing would
    # break the zoning setback, and then rightly nothing that keeps the lock could pass.
    a, _ = service.generate_option(p.id, DesignParams(family="court", floors=4, depth_m=10))
    b, _ = service.generate_option(p.id, DesignParams(family="court", floors=4, depth_m=10),
                                   ["court.wing.N1"], a.id)
    r = service.repair(p.id, b.id)
    assert r["exhaustive"] and r["passing"] > 0
    best = r["results"][0]
    cap = service.get(p.id).brief.planning_far_cap.value
    assert best["far"] <= cap + 1e-9
    assert all(x["disruption"] >= best["disruption"] for x in r["results"])
    # Rebuild the best variant and check it independently.
    opt, _ = service.generate_option(p.id, DesignParams(**best["params"]), ["court.wing.N1"], b.id)
    pr = service.get(p.id)
    checks = {c.key: c.assessment for c in run_metrics(
        opt, site_polygon(ASHFORD), pr.brief, "h", b, pr.zoning).checks}
    assert checks["locks"] == "pass" and checks["far_cap"] == "pass"
    assert checks["envelope"] != "fail"


def test_repair_says_none_exist_only_after_exhaustive_search(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "PROJECTS_DIR", tmp_path)
    tiny_cap = Brief(planning_far_cap=Declared(value=0.1, unit="ratio", source="test"))
    p = service.create_project("t", ASHFORD, tiny_cap)
    a, _ = service.generate_option(p.id, DesignParams(family="court", floors=3, depth_m=10))
    r = service.repair(p.id, a.id)
    assert r["exhaustive"] and r["passing"] == 0
    assert r["statement"] == "No passing variant exists in this neighbourhood."
    partial = service.repair(p.id, a.id, max_evals=5)
    assert not partial["exhaustive"] and "does not mean none exists" in partial["statement"]


def test_explore_and_repair_apply_the_zoning_checks(tmp_path, monkeypatch):
    """Regression (review round 4): search ran metrics without the zoning analysis, so it could
    shortlist options that fail the envelope when opened."""
    from multitude import service
    from multitude.contracts import DesignParams

    monkeypatch.setattr(service, "PROJECTS_DIR", tmp_path)
    p = service.create_project("z", "3044520130")
    r = service.explore(p.id, 40, 1)
    for row in r["shortlist"]:
        assert "envelope" not in row["fails"]
        params = row["params"]
        if not isinstance(params, DesignParams):
            params = DesignParams(**params)
        opt, _ = service.generate_option(p.id, params)
        checks = {c.key: c.assessment for c in service.get(p.id).runs[opt.id]["metrics"].checks}
        assert checks.get("envelope") != "fail", opt.id
