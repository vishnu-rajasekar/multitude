"""Fill the envelope to a target: legal by construction, at or under the target."""

from shapely.geometry import box

from multitude import service, zoning
from multitude.contracts import Brief, Declared, DesignOption
from multitude.fill import fill
from multitude.metrics import envelope_check, gfa

FT = 0.3048


def opt(masses):
    return DesignOption(id="o", site_bbl="x", family="manual", params={"family": "manual"},
                        masses=masses, trace=[], generated=True, geometry_hash="h",
                        method_version="t")


def interior_lot():
    lot = box(0, 0, 40, 50)
    nbrs = [box(-30, 0, 0, 50), box(40, 0, 70, 50), box(0, 50, 40, 80),
            box(-30, -48, 70, -18)]
    return zoning.analyse("x", "R6", lot, nbrs)


def test_fill_without_target_fits_the_envelope_and_the_depth():
    za = interior_lot()
    masses, trace = fill(za, Brief())
    # No target: filled up to the zoning maximum floor area, never over it.
    assert gfa(opt(masses)) <= za.max_floor_area_m2 + 1e-6
    assert masses and envelope_check(opt(masses), za)[0]
    assert {t.op for t in trace} >= {"fill:plan", "fill:depth", "fill:stack"}


def test_fill_trims_to_the_target():
    za = interior_lot()
    full = gfa(opt(fill(za, Brief())[0]))
    target = full * 0.6  # not a whole number of storeys
    b = Brief(target_floor_area_m2=Declared(value=target, unit="m2", source="test"))
    masses, trace = fill(za, b)
    got = gfa(opt(masses))
    assert target * 0.97 < got <= target + 1e-6
    assert trace[-1].op == "fill:trim"


def test_fill_option_runs_every_study(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "PROJECTS_DIR", tmp_path)
    p = service.create_project("f", "3044460100")
    o, _ = service.fill_option(p.id)
    runs = service.get(p.id).runs[o.id]
    checks = {c.key: c.assessment for c in runs["metrics"].checks}
    assert checks["envelope"] != "fail" and checks["far_cap"] == "pass"
    assert checks["lot_coverage"] == "pass"
    assert o.trace[0].op == "recipe:fill_envelope"
