"""Masses drawn or edited by hand (the 3D viewport) become ordinary options with every study."""

import pytest

from multitude import service
from multitude.contracts import Mass
from multitude.geometry import to_rings
from multitude.sites import site_polygon

BBL = "3044480001"  # 1070 Elton Street, a plain rectangle


@pytest.fixture
def pid(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "PROJECTS_DIR", tmp_path)
    return service.create_project("manual", BBL).id


def _box(mid, floors, inset=4.0, locked=False, height=None):
    fp = site_polygon(BBL).buffer(-inset, join_style="mitre")
    return Mass(id=mid, role="manual", footprint=to_rings(fp), floors=floors,
                height_m=height if height is not None else 0.0, locked=locked, created_by="")


def test_manual_option_runs_every_study_and_heights_follow_storeys(pid):
    opt, info = service.manual_option(pid, [_box("m1", 4)], note="box")
    p = service.get(pid)
    assert opt.family == "manual" and opt.generated
    assert opt.masses[0].height_m == pytest.approx(4 * p.brief.floor_to_floor_m)
    runs = p.runs[opt.id]
    assert {k: r.exec_state for k, r in runs.items()} == {"metrics": "ok", "solar": "ok",
                                                         "strategies": "ok", "structure": "ok",
                                                         "performance": "ok"}
    keys = {c.key for c in runs["metrics"].checks}
    assert {"inside_lot", "no_overlap", "envelope"} <= keys
    # Same masses give the same option: editing back to a shape you had finds it again.
    again, _ = service.manual_option(pid, [_box("m1", 4)])
    assert again.id == opt.id
    assert service.freshness(pid)[opt.id]["geometry"] == "current"


def test_locked_manual_mass_keeps_its_height(pid):
    opt, _ = service.manual_option(pid, [_box("m1", 4, locked=True, height=13.7)])
    assert opt.masses[0].height_m == pytest.approx(13.7)
    assert opt.locks == ["m1"]


def test_bad_footprint_is_refused_not_fixed(pid):
    bad = Mass(id="x", role="manual", footprint=[[(0, 0), (1, 0), (0, 0.5), (1, 0.5)]], floors=2,
               height_m=6, created_by="")
    with pytest.raises(ValueError):
        service.manual_option(pid, [bad])


def test_repair_explains_it_does_not_apply_to_hand_edits(pid):
    opt, _ = service.manual_option(pid, [_box("m1", 9)])
    r = service.repair(pid, opt.id)
    assert r["results"] == [] and "none to search" in r["statement"]


def test_saving_untouched_locked_masses_keeps_the_lock_check_passing(pid):
    """Regression (review round 4): manual saving re-ringed locked footprints, so the lock check
    failed although nothing had moved."""
    from multitude.contracts import DesignParams

    gen, _ = service.generate_option(pid, DesignParams(family="bars", floors=4, depth_m=10))
    masses = [m.model_copy(update={"locked": True}) for m in gen.masses]
    opt, _ = service.manual_option(pid, masses, gen.id, "lock all")
    checks = {c.key: c.assessment for c in service.get(pid).runs[opt.id]["metrics"].checks}
    assert checks["locks"] == "pass"


def test_verbs_refuse_masses_locked_in_the_panel(pid):
    """Regression (review round 4): panel locks were a separate list the verbs never saw."""
    opt, _ = service.manual_option(pid, [_box("m1", 4)])
    with pytest.raises(ValueError, match="locked"):
        service.apply_verb(pid, opt.id, "notch", ["m1"], {}, locks=["m1"])


def test_saving_the_same_shape_twice_gives_the_same_option(pid):
    """Regression: ring start points moved on every save, so undo and redo produced new
    option ids for unchanged geometry."""
    opt, _ = service.manual_option(pid, [_box("m1", 4)])
    again, _ = service.manual_option(pid, opt.masses)
    third, _ = service.manual_option(pid, again.masses)
    assert opt.id == again.id == third.id


def test_old_projects_get_their_zoning_rerun(pid):
    """Regression (review round 5): zoning saved by an older rules version stayed in use."""
    p = service.get(pid)
    p.zoning = p.zoning.model_copy(update={"adapter_version": "zoning/0.1.0", "complete": True})
    service.save(p)
    service._PROJECTS.clear()
    again = service.get(pid)
    from multitude import zoning

    assert again.zoning.adapter_version == zoning.ADAPTER_VERSION
    assert any("re-run" in line for line in again.log)


def test_unlocking_in_the_panel_unlocks_for_verbs(pid):
    opt, _ = service.manual_option(pid, [_box("m1", 4, locked=True, height=12.0)])
    new, _ = service.apply_verb(pid, opt.id, "rotate", ["m1"], {"angle": 10}, locks=[])
    assert not new.masses[0].locked


def test_lock_check_ignores_ring_start_point():
    from multitude.geometry import same_footprint

    a = [[(0, 0), (10, 0), (10, 5), (0, 5), (0, 0)]]
    b = [[(10, 5), (0, 5), (0, 0), (10, 0), (10, 5)]]
    smaller = [[(0, 0), (9, 0), (9, 5), (0, 5), (0, 0)]]
    assert same_footprint(a, b) and not same_footprint(a, smaller)


def test_rules_change_makes_saved_verdicts_stale_and_refresh_recomputes_them(pid):
    """Regression (review round 7): the setback and coverage logic changed without a version
    bump, so saved projects kept old zoning and reused old verdicts as current."""
    from multitude import zoning

    opt, _ = service.manual_option(pid, [_box("m1", 4)])
    p = service.get(pid)
    # An old project: zoning from an older rules version, and results computed under it.
    p.zoning = p.zoning.model_copy(update={"adapter_version": "zoning/0.2.0"})
    service.update_brief(pid, p.brief)
    assert service.freshness(pid)[opt.id]["metrics"] == "current"
    service.save(p)
    service._PROJECTS.clear()
    again = service.get(pid)  # migration re-runs zoning
    assert again.zoning.adapter_version == zoning.ADAPTER_VERSION
    assert service.freshness(pid)[opt.id]["metrics"] == "stale"
    info = {i.option_id: i for i in service.update_brief(pid, again.brief)}
    assert "zoning" in info[opt.id].rerun["metrics"]
    assert service.freshness(pid)[opt.id]["metrics"] == "current"
