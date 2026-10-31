"""Decision sheet payload: complete, in metres, and honest about unknowns."""

from multitude import service
from multitude.contracts import DesignParams
from multitude.sheet import sheet_payload


def test_sheet_has_plan_geometry_alternatives_and_unknowns(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "PROJECTS_DIR", tmp_path)
    p = service.create_project("t", "3044480001")
    a, _ = service.generate_option(p.id, DesignParams(family="court", floors=4, depth_m=10))
    b, _ = service.generate_option(p.id, DesignParams(family="bars", floors=4))
    service.set_compare(p.id, [a.id])
    s = sheet_payload(p.id, b.id)
    assert [x["id"] for x in s["alternatives"]] == [a.id, b.id]  # considered + selected
    assert s["geometry"]["masses"] and s["geometry"]["site"] and s["geometry"]["sun_mar21"]
    assert all(len(pt) == 3 for pt in s["geometry"]["sun_mar21"])  # x, y, hours in metres
    assert set(s["runs"]) == {"metrics", "solar", "strategies", "structure", "performance"}
    assert s["freshness"]["geometry"] == "current"
    assert any("Zoning" in u for u in s["unknowns"])
    assert s["sources"] and all(len(x["sha256"]) == 12 for x in s["sources"])
