"""Repair: least disruptive passing variant, locks kept, honest when nothing exists."""

from multitude import service
from multitude.contracts import Brief, Declared, DesignParams
from multitude.metrics import run_metrics
from multitude.sites import site_polygon

ASHFORD = "3044460100"


def test_repair_finds_passing_variants_and_keeps_locks(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "PROJECTS_DIR", tmp_path)
    p = service.create_project("t", ASHFORD)
    a, _ = service.generate_option(p.id, DesignParams(family="court", floors=5, depth_m=10))
    b, _ = service.generate_option(p.id, DesignParams(family="court", floors=5, depth_m=10),
                                   ["court.wing.N1"], a.id)
    r = service.repair(p.id, b.id)
    assert r["exhaustive"] and r["passing"] > 0
    best = r["results"][0]
    assert best["far"] <= 2.43
    assert all(x["disruption"] >= best["disruption"] for x in r["results"])
    # Rebuild the best variant and check it independently.
    opt, _ = service.generate_option(p.id, DesignParams(**best["params"]), ["court.wing.N1"], b.id)
    checks = {c.key: c.assessment for c in run_metrics(
        opt, site_polygon(ASHFORD), Brief(), "h", b).checks}
    assert checks["locks"] == "pass" and checks["far_cap"] == "pass"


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
