"""An option is its recipe plus the designer's edits, so changing the recipe keeps the edits."""

import threading

import pytest
from shapely.geometry import box

from multitude import edits as E
from multitude import service
from multitude.contracts import Brief, Declared, DesignParams, Edit, Mass
from multitude.geometry import to_polygon, to_rings

BBL = "3044480001"  # 1070 Elton Street, a plain rectangle
COURT = DesignParams(family="court", floors=5, depth_m=10)
FTF = 3.0


@pytest.fixture
def pid(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "PROJECTS_DIR", tmp_path)
    return service.create_project("edits", BBL).id


def mass(mid="m", x0=0.0, y0=0.0, x1=20.0, y1=10.0, floors=4, base=0.0):
    return Mass(id=mid, role="manual", footprint=to_rings(box(x0, y0, x1, y1)), floors=floors,
                height_m=floors * FTF, base_m=base, created_by="t")


def edit(kind, targets=("m",), **params):
    return Edit(id=f"e-{kind}", kind=kind, targets=list(targets), params=params)


def play(masses, *es):
    out, log = E.replay(masses, list(es), FTF)
    assert all(r.applied for r in log), [r.reason for r in log]
    return {m.id: m for m in out}


def area(m):
    return to_polygon(m.footprint).area


# ---- the reported bug: regenerating threw the verbs away ------------------------------------


def test_fewer_storeys_keeps_the_verbs(pid):
    a, _ = service.generate_option(pid, COURT)
    wing = a.masses[0].id
    b, _ = service.apply_verb(pid, a.id, "notch", [wing], {"corner": "NE", "storeys": 2})
    assert f"{wing}.n0" in {m.id for m in b.masses}

    fewer = COURT.model_copy(update={"floors": 4})
    c, _ = service.generate_option(pid, fewer, [], b.id, b.edits)
    by_id = {m.id: m for m in c.masses}
    assert f"{wing}.n0" in by_id, "the notch was lost"
    # Lower part 2 storeys, notched top 2 storeys: still the top two, of four now.
    assert by_id[wing].floors == 2 and by_id[f"{wing}.n0"].floors == 2
    assert by_id[f"{wing}.n0"].base_m == pytest.approx(2 * FTF)
    assert c.edits == b.edits and c.family == "court"


def test_new_floor_height_keeps_the_verbs_and_they_follow_it(pid):
    a, _ = service.generate_option(pid, COURT)
    wing = a.masses[0].id
    b, _ = service.apply_verb(pid, a.id, "notch", [wing], {"corner": "NE", "storeys": 2})
    p = service.get(pid)
    service.update_brief(pid, p.brief.model_copy(update={"floor_to_floor_m": 4.0}))
    assert service.freshness(pid)[b.id]["geometry"] == "stale"

    c, _ = service.rebuild_option(pid, b.id)
    by_id = {m.id: m for m in c.masses}
    assert by_id[f"{wing}.n0"].base_m == pytest.approx(3 * 4.0)  # 5 storeys, top 2 notched
    assert by_id[f"{wing}.n0"].height_m == pytest.approx(2 * 4.0)
    assert service.freshness(pid)[c.id]["geometry"] == "current"


def test_fill_keeps_its_edits_when_the_target_changes(pid):
    p = service.get(pid)
    target = lambda v: Declared(value=v, unit="m2", source="test")  # noqa: E731
    service.update_brief(pid, p.brief.model_copy(update={"target_floor_area_m2": target(3000.0)}))
    a, _ = service.fill_option(pid)
    first = a.masses[0].id
    b, _ = service.add_edit(pid, a.id, edit("move", [first], dx=1.0))
    service.update_brief(pid, service.get(pid).brief.model_copy(
        update={"target_floor_area_m2": target(2000.0)}))
    assert service.freshness(pid)[b.id]["geometry"] == "stale"
    c, _ = service.rebuild_option(pid, b.id)
    assert c.family == "fill" and len(c.edits) == 1
    assert [t.applied for t in c.trace if t.op == "edit:move"] == [True]
    total = sum(area(m) * m.floors for m in c.masses)
    assert total <= 2000.0 + 1e-6


def test_a_step_that_cannot_apply_says_why_and_the_rest_still_run(pid):
    a, _ = service.generate_option(pid, COURT)
    wing = a.masses[0].id
    es = [edit("delete", [wing]), edit("move", [wing], dx=1.0), edit("storeys", [a.masses[1].id],
                                                                     floors=3)]
    c, _ = service.generate_option(pid, COURT, [], a.id, es)
    log = [t for t in c.trace if t.op.startswith("edit:")]
    assert [t.applied for t in log] == [True, False, True]
    assert "no longer exists" in log[1].reason and wing in log[1].reason
    assert {m.id: m.floors for m in c.masses}[a.masses[1].id] == 3


def test_a_new_edit_that_cannot_apply_is_refused_with_the_reason(pid):
    a, _ = service.generate_option(pid, COURT)
    before = set(service.get(pid).options)
    with pytest.raises(ValueError, match="no longer exists"):
        service.add_edit(pid, a.id, edit("move", ["nothing-here"], dx=1.0))
    assert set(service.get(pid).options) == before


def test_switched_off_edit_does_nothing_but_stays_listed(pid):
    a, _ = service.generate_option(pid, COURT)
    e = edit("delete", [a.masses[0].id]).model_copy(update={"enabled": False})
    c, _ = service.generate_option(pid, COURT, [], a.id, [e])
    assert len(c.masses) == len(a.masses) and len(c.edits) == 1
    assert c.id != a.id


def test_same_recipe_and_edits_find_the_same_option(pid):
    a, _ = service.generate_option(pid, COURT)
    e1 = edit("move", [a.masses[0].id], dx=2.0)
    b, _ = service.add_edit(pid, a.id, e1)
    again, _ = service.add_edit(pid, a.id, e1.model_copy(update={"id": "another-id"}))
    assert again.id == b.id
    # Taking the edit away gives the recipe's own option back: undo lands on what it left.
    back, _ = service.generate_option(pid, COURT)
    assert back.id == a.id and back.geometry_hash == a.geometry_hash


# ---- locks -----------------------------------------------------------------------------------


def test_rebuilding_with_nothing_changed_keeps_locked_masses_exactly(pid):
    a, _ = service.generate_option(pid, COURT)
    wing = a.masses[0].id
    b, _ = service.apply_verb(pid, a.id, "notch", [wing], {"corner": "NE", "storeys": 2})
    top = f"{wing}.n0"
    c, _ = service.generate_option(pid, COURT, [top], b.id, b.edits)
    assert {m.id: (m.footprint, m.floors, m.base_m) for m in c.masses} == {
        m.id: (m.footprint, m.floors, m.base_m) for m in b.masses}
    assert {m.id: m.locked for m in c.masses}[top] is True
    runs = service.get(pid).runs[c.id]
    assert {x.key: x.assessment for x in runs["metrics"].checks}["locks"] == "pass"


def test_locked_mass_stays_put_when_the_recipe_changes(pid):
    a, _ = service.generate_option(pid, COURT)
    wing = a.masses[0].id
    b, _ = service.apply_verb(pid, a.id, "notch", [wing], {"corner": "NE", "storeys": 2})
    top = f"{wing}.n0"
    kept = {m.id: m for m in b.masses}[top]
    taller = COURT.model_copy(update={"floors": 7})
    c, _ = service.generate_option(pid, taller, [top], b.id, b.edits)
    now = {m.id: m for m in c.masses}[top]
    assert (now.footprint, now.floors, now.base_m, now.height_m) == (
        kept.footprint, kept.floors, kept.base_m, kept.height_m)
    assert sum(m.id == top for m in c.masses) == 1


def test_new_edits_refuse_locked_masses_but_old_ones_still_play(pid):
    a, _ = service.generate_option(pid, COURT)
    w0, w1 = a.masses[0].id, a.masses[1].id
    b, _ = service.apply_verb(pid, a.id, "notch", [w0], {"corner": "NE", "storeys": 2})
    with pytest.raises(ValueError, match="locked"):
        service.add_edit(pid, b.id, edit("move", [w1], dx=1.0), locks=[w1])
    c, _ = service.generate_option(pid, COURT, [w0], b.id, b.edits)
    assert f"{w0}.n0" in {m.id for m in c.masses}, "locking a mass lost the edit that made another"


def test_recipe_still_fits_around_a_mass_no_edit_touched(pid):
    a, _ = service.generate_option(pid, COURT)
    w0, w1 = a.masses[0].id, a.masses[1].id
    b, _ = service.add_edit(pid, a.id, edit("storeys", [w1], floors=3))
    c, _ = service.generate_option(pid, COURT, [w0], b.id, b.edits)
    assert {m.id: m.locked for m in c.masses}[w0] is True
    assert {m.id: m.floors for m in c.masses}[w1] == 3


# ---- each kind of edit, with answers worked out by hand --------------------------------------


def test_add_counts_height_in_storeys():
    out = play([], edit("add", [], mass_id="h1", footprint=to_rings(box(0, 0, 10, 10)), floors=3,
                        base_storeys=2))
    assert out["h1"].height_m == 9.0 and out["h1"].base_m == 6.0 and area(out["h1"]) == 100


def test_move_and_lift():
    out = play([mass()], edit("move", dx=5.0, dy=-1.0, dstoreys=2))
    assert to_polygon(out["m"].footprint).bounds == (5, -1, 25, 9) and out["m"].base_m == 6.0


def test_move_below_ground_is_refused():
    _, log = E.replay([mass()], [edit("move", dstoreys=-1)], FTF)
    assert not log[0].applied and "ground" in log[0].reason


def test_copy_uses_the_ids_it_was_given():
    out = play([mass()], edit("copy", dx=30.0, new_ids=["h9"]))
    assert set(out) == {"m", "h9"} and to_polygon(out["h9"].footprint).bounds == (30, 0, 50, 10)


def test_rotate_about_a_point():
    out = play([mass(x1=10, y1=10)], edit("rotate", angle=90.0, ox=0.0, oy=0.0))
    assert to_polygon(out["m"].footprint).bounds == pytest.approx((-10, 0, 0, 10))


def test_scale_along_turned_axes():
    out = play([mass(x1=10, y1=10)], edit("scale", fu=2.0, fv=1.0, ox=0.0, oy=0.0, angle=0.0))
    assert area(out["m"]) == pytest.approx(200)
    # Scaling along an axis turned 90 degrees stretches y instead of x.
    out = play([mass(x1=10, y1=10)], edit("scale", fu=2.0, fv=1.0, ox=0.0, oy=0.0, angle=90.0))
    assert to_polygon(out["m"].footprint).bounds == pytest.approx((0, 0, 10, 20))


def test_mirror_in_place_and_as_a_copy():
    line = {"ax": 0.0, "ay": 0.0, "bx": 0.0, "by": 1.0}  # the y axis: x becomes -x
    out = play([mass(x0=5, x1=10, y1=4)], edit("mirror", **line))
    assert to_polygon(out["m"].footprint).bounds == pytest.approx((-10, 0, -5, 4))
    out = play([mass(x0=5, x1=10, y1=4)], edit("mirror", **line, copy=True, new_ids=["h2"]))
    assert to_polygon(out["m"].footprint).bounds == pytest.approx((5, 0, 10, 4))
    assert to_polygon(out["h2"].footprint).bounds == pytest.approx((-10, 0, -5, 4))


def test_storeys_set_and_add_and_never_below_one():
    assert play([mass()], edit("storeys", floors=7))["m"].height_m == 21.0
    assert play([mass()], edit("storeys", delta=-1))["m"].floors == 3
    _, log = E.replay([mass()], [edit("storeys", delta=-9)], FTF)
    assert not log[0].applied and "at least one" in log[0].reason


def test_push_wall_moves_one_wall():
    # East wall of a 20 x 10 plan, pushed 5 m out: 25 x 10.
    out = play([mass()], edit("wall", mx=20.0, my=5.0, nx=1.0, ny=0.0, distance=5.0))
    assert to_polygon(out["m"].footprint).bounds == (0, 0, 25, 10)
    # Pulled in instead.
    out = play([mass()], edit("wall", mx=20.0, my=5.0, nx=1.0, ny=0.0, distance=-5.0))
    assert area(out["m"]) == pytest.approx(150)


def test_push_wall_finds_the_nearer_of_two_walls_facing_the_same_way():
    # A notched plan has two east-facing walls; only the one named moves.
    from shapely.geometry import Polygon

    L = Polygon([(0, 0), (20, 0), (20, 10), (10, 10), (10, 20), (0, 20)])
    m = mass().model_copy(update={"footprint": to_rings(L)})
    out = play([m], edit("wall", mx=10.0, my=15.0, nx=1.0, ny=0.0, distance=2.0))
    assert area(out["m"]) == pytest.approx(300 + 20)
    assert to_polygon(out["m"].footprint).bounds == (0, 0, 20, 20)


def test_push_wall_with_no_wall_facing_that_way():
    _, log = E.replay([mass()], [edit("wall", mx=0.0, my=0.0, nx=0.7, ny=0.7, distance=1.0)], FTF)
    assert not log[0].applied and "no wall" in log[0].reason


def test_outline_replaces_the_plan():
    out = play([mass()], edit("outline", footprint=to_rings(box(1, 1, 3, 3))))
    assert area(out["m"]) == pytest.approx(4)


def test_difference_cuts_only_the_storeys_it_overlaps():
    # 4 storeys, 20 x 10. A 5 x 5 cutter on storeys 3 and 4 (base 6 m, 2 storeys).
    cut = mass("c", x0=0, y0=0, x1=5, y1=5, floors=2, base=6.0)
    out = play([mass(), cut], edit("difference", ["m"], cutters=["c"]))
    assert set(out) == {"m", "m.d1"}, "the cutter is used up, and one stack becomes two"
    assert out["m"].floors == 2 and area(out["m"]) == pytest.approx(200)
    assert out["m.d1"].floors == 2 and out["m.d1"].base_m == 6.0
    assert area(out["m.d1"]) == pytest.approx(175)
    # Volume check: 200*2 + 175*2.
    assert sum(area(m) * m.floors for m in out.values()) == pytest.approx(750)


def test_difference_that_misses_in_height_changes_nothing_but_removes_the_cutter():
    cut = mass("c", x1=5, y1=5, floors=2, base=30.0)
    out = play([mass(), cut], edit("difference", ["m"], cutters=["c"]))
    assert set(out) == {"m"} and out["m"].floors == 4 and area(out["m"]) == pytest.approx(200)


def test_difference_at_a_height_off_the_storey_lines_is_refused_not_rounded():
    """Round 9: a cut from z=4 on 3 m storeys was rounded to z=3 and removed the wrong volume."""
    target = mass("m", x1=10, y1=10, floors=2)
    cut = mass("c", x1=5, y1=10, floors=1, base=4.0)
    _, log = E.replay([target, cut], [edit("difference", ["m"], cutters=["c"])], FTF)
    assert not log[0].applied and "storey lines" in log[0].reason


def test_difference_keeps_a_mass_it_misses_exactly_as_it_was():
    """Round 9: a distant cutter shortened a 7 m two-storey mass to 6 m."""
    tall = mass("m", x1=10, y1=10, floors=2).model_copy(update={"height_m": 7.0})
    far = mass("c", x0=50, x1=60, y1=10, floors=2)
    out = play([tall, far], edit("difference", ["m"], cutters=["c"]))
    assert out["m"].height_m == 7.0 and out["m"].floors == 2


def test_difference_uses_the_masss_own_storey_height():
    tall = mass("m", x1=10, y1=10, floors=2).model_copy(update={"height_m": 8.0})
    cut = mass("c", x1=5, y1=10, floors=1, base=4.0).model_copy(update={"height_m": 4.0})
    out = play([tall, cut], edit("difference", ["m"], cutters=["c"]))
    assert out["m"].height_m == 4.0 and out["m.d1"].base_m == 4.0 and out["m.d1"].height_m == 4.0
    assert area(out["m.d1"]) == pytest.approx(50)


def test_saved_masses_rescale_by_storeys():
    out = E.rescale(mass(floors=4, base=6.0), 4.0)
    assert out.height_m == 16.0 and out.base_m == 8.0


# ---- drawing from nothing, and options saved before edits existed ----------------------------


def test_draw_on_an_empty_lot(pid):
    e = edit("add", [], mass_id="h1", footprint=to_rings(box(0, 0, 10, 10)), floors=2)
    a, _ = service.add_edit(pid, None, e)
    assert a.family == "manual" and a.generated and a.edits == [e]
    b, _ = service.add_edit(pid, a.id, edit("storeys", ["h1"], floors=3))
    assert [m.floors for m in b.masses] == [3], "the second edit must not draw the first again"
    assert len(b.edits) == 2


def test_a_saved_hand_option_is_the_start_of_later_edits(pid):
    """Options made before edits existed have only their result; it becomes their base."""
    old, _ = service.manual_option(pid, [mass("m1", floors=4)])
    p = service.get(pid)
    p.options[old.id] = old.model_copy(update={"base_masses": []})
    b, _ = service.add_edit(pid, old.id, edit("move", ["m1"], dx=3.0))
    assert [m.id for m in b.masses] == ["m1"]
    assert to_polygon(b.masses[0].footprint).bounds == (3, 0, 23, 10)


def test_saved_project_without_edits_fields_still_loads(pid):
    a, _ = service.generate_option(pid, COURT)
    import json

    raw = json.loads(service._path(pid).read_text())
    for o in raw["options"].values():
        o.pop("edits"), o.pop("base_masses")
    service._path(pid).write_text(json.dumps(raw))
    service._PROJECTS.clear()
    assert service.get(pid).options[a.id].edits == []
    assert service.freshness(pid)[a.id]["geometry"] == "current"


def test_repair_keeps_the_edits(pid):
    p = service.get(pid)
    tight = p.brief.model_copy(update={"planning_far_cap": Declared(value=1.2, unit="ratio",
                                                                    source="t")})
    service.update_brief(pid, tight)
    a, _ = service.generate_option(pid, COURT)
    wing = a.masses[0].id
    b, _ = service.apply_verb(pid, a.id, "notch", [wing], {"corner": "NE", "storeys": 2})
    r = service.repair(pid, b.id)
    assert r["results"], r["statement"]
    best = r["results"][0]
    c, _ = service.generate_option(pid, DesignParams(**best["params"]), [], b.id, b.edits)
    assert f"{wing}.n0" in {m.id for m in c.masses}
    assert {x.key: x.assessment for x in service.get(pid).runs[c.id]["metrics"].checks}[
        "far_cap"] == "pass"


# ---- fast edits ------------------------------------------------------------------------------


def test_deferred_edit_answers_without_the_sun_study_and_can_finish_later(pid):
    a, _ = service.generate_option(pid, COURT)
    b, _ = service.add_edit(pid, a.id, edit("move", [a.masses[0].id], dx=2.0), defer=True)
    p = service.get(pid)
    assert set(p.runs[b.id]) == {"metrics", "structure"}
    f = service.freshness(pid)[b.id]
    assert f["solar"] == "missing" and f["metrics"] == "current"
    service.ensure_studies(pid, b.id)
    assert set(p.runs[b.id]) == {"metrics", "solar", "strategies", "structure", "performance"}
    assert all(v == "current" for v in service.freshness(pid)[b.id].values())


def test_coming_back_to_an_option_keeps_its_studies(pid):
    a, _ = service.generate_option(pid, COURT)
    solar = service.get(pid).runs[a.id]["solar"]
    again, _ = service.generate_option(pid, COURT, defer=True)
    assert again.id == a.id
    assert service.get(pid).runs[a.id]["solar"].input_hash == solar.input_hash


def test_study_reuse_from_the_parent_when_only_storey_labels_change(pid):
    """A deferred child with the same geometry as its parent needs no new sun study."""
    a, _ = service.generate_option(pid, COURT)
    e = edit("storeys", [a.masses[0].id], delta=0)
    b, _ = service.add_edit(pid, a.id, e, defer=True)
    assert b.geometry_hash == a.geometry_hash
    info = service.ensure_studies(pid, b.id)
    assert "solar" in info.reused


def test_preview_saves_nothing_and_changes_nothing(pid):
    a, _ = service.generate_option(pid, COURT)
    p = service.get(pid)
    before = (p.selected, set(p.options), service._path(pid).read_text())
    out = service.preview_option(pid, COURT.model_copy(update={"floors": 3}), [], a.id, [])
    assert {m["floors"] for m in out["masses"]} == {3}
    assert any(x["key"] == "far" for x in out["metrics"])
    assert before == (p.selected, set(p.options), service._path(pid).read_text())


def test_brief_change_reruns_only_the_options_in_view(pid):
    a, _ = service.generate_option(pid, COURT)
    b, _ = service.generate_option(pid, COURT.model_copy(update={"floors": 4}))
    p = service.get(pid)
    info = service.update_brief(pid, p.brief.model_copy(update={"structural_system": "clt"}))
    assert [i.option_id for i in info] == [b.id]
    assert service.freshness(pid)[a.id]["structure"] == "stale"


def test_edits_and_late_studies_can_overlap(pid):
    """The deferred studies finish while the designer keeps editing."""
    a, _ = service.generate_option(pid, COURT)
    errors = []
    wing = a.masses[0].id

    def studies(oid):
        try:
            service.ensure_studies(pid, oid)
        except Exception as e:  # pragma: no cover
            errors.append(e)

    workers, shown = [], a
    for i in range(6):
        shown, _ = service.add_edit(pid, shown.id, edit("move", [wing], dx=0.5 * (i + 1)),
                                    defer=True)
        t = threading.Thread(target=studies, args=(shown.id,))
        t.start()
        workers.append(t)
    for t in workers:
        t.join()
    assert not errors, errors
    service._PROJECTS.clear()  # the file on disk is whole and has all of it
    assert shown.id in service.get(pid).options
    assert len(service.get(pid).options[shown.id].edits) == 6


def test_stale_history_does_not_keep_bulky_data(pid):
    a, _ = service.generate_option(pid, COURT)
    p = service.get(pid)
    service.update_brief(pid, p.brief.model_copy(update={"floor_to_floor_m": 3.2}))
    service.rebuild_option(pid, a.id)
    assert all(r.data == {} for r in p.history)




def test_an_empty_drawing_has_every_study_and_no_crash(pid):
    empty, _ = service.generate_option(pid, DesignParams(family="manual"))
    assert empty.masses == [] and not empty.generated
    runs = service.get(pid).runs[empty.id]
    assert {k: r.exec_state for k, r in runs.items()} == {s: "ok" for s in (
        "metrics", "solar", "strategies", "structure", "performance")}, {
            k: r.error for k, r in runs.items()}


# ---- review round 9 ---------------------------------------------------------------------------


def test_edits_whose_id_names_a_mass_are_different_options(pid):
    """Round 9: the id of an add names its mass when no name is given. Ignoring it let two
    different buildings share one option id, and one overwrote the other."""
    def build(name):
        add = Edit(id=name, kind="add", params={"footprint": to_rings(box(0, 0, 10, 10)),
                                                "floors": 2})
        return service.generate_option(pid, DesignParams(family="manual"), [], None,
                                       [add, edit("move", ["A"], dx=20.0)])[0]

    a, b = build("A"), build("B")
    assert a.id != b.id
    assert to_polygon(service.get(pid).options[a.id].masses[0].footprint).bounds[0] == 20
    assert to_polygon(service.get(pid).options[b.id].masses[0].footprint).bounds[0] == 0


def test_late_study_answer_does_not_overwrite_results_for_a_newer_brief(pid, monkeypatch):
    """Round 9: a study started under 3 m floors finished after the brief went to 4 m, and put
    its old results over the new ones."""
    a, _ = service.generate_option(pid, COURT)
    b, _ = service.add_edit(pid, a.id, edit("move", [a.masses[0].id], dx=1.0), defer=True)
    real, changed = service.graph.refresh, []

    def slow(*args, **kw):
        out = real(*args, **kw)
        if not changed:
            changed.append(1)  # the brief changes while this first run is under way
            service.update_brief(pid, service.get(pid).brief.model_copy(
                update={"floor_to_floor_m": 4.0}))
        return out

    monkeypatch.setattr(service.graph, "refresh", slow)
    service.ensure_studies(pid, b.id)
    monkeypatch.undo()
    f = service.freshness(pid)[b.id]
    studies = ("metrics", "solar", "strategies", "structure", "performance")
    assert {f[s] for s in studies} == {"current"}, f


def test_locked_cutter_survives_having_its_difference_switched_on(pid):
    """Round 9: the difference used up the cutter, and a locked cutter vanished."""
    a, _ = service.generate_option(pid, COURT)
    w0, w1 = a.masses[0].id, a.masses[1].id
    off = edit("difference", [w0], cutters=[w1]).model_copy(update={"enabled": False})
    b, _ = service.generate_option(pid, COURT, [], a.id, [off])
    locked, _ = service.generate_option(pid, COURT, [w1], b.id, [off])
    on = off.model_copy(update={"enabled": True})
    c, _ = service.generate_option(pid, COURT, [w1], locked.id, [on])
    assert w1 in {m.id for m in c.masses}
    assert {x.key: x.assessment for x in service.get(pid).runs[c.id]["metrics"].checks}[
        "locks"] == "pass"


def test_stale_studies_are_pending_and_strategies_do_not_read_as_current_over_them(pid):
    """Round 9: only missing studies counted as pending, so a stale one was never refreshed."""
    from multitude.api import _option_view

    a, _ = service.generate_option(pid, COURT)
    service.generate_option(pid, COURT.model_copy(update={"floors": 4}))
    p = service.get(pid)
    tight = Declared(value=8.0, unit="m", source="t")
    service.update_brief(pid, p.brief.model_copy(update={"max_floorplate_depth_m": tight}))
    view = _option_view(p, a.id)
    assert view["freshness"]["metrics"] == "stale" and view["freshness"]["strategies"] == "stale"
    assert {"metrics", "strategies"} <= set(view["pending"])
    service.ensure_studies(pid, a.id)
    assert _option_view(p, a.id)["pending"] == []


def test_unlocked_manual_mass_follows_the_floor_height(pid):
    """Round 9: a lock flag saved on the base kept controlling its height after unlocking."""
    saved, _ = service.manual_option(pid, [mass("m1", floors=5).model_copy(
        update={"locked": True, "height_m": 15.0})])
    p = service.get(pid)
    service.update_brief(pid, p.brief.model_copy(update={"floor_to_floor_m": 4.0}))
    b, _ = service.add_edit(pid, saved.id, edit("move", ["m1"], dx=1.0), locks=[])
    assert b.masses[0].height_m == pytest.approx(20.0)
    assert not b.masses[0].locked
    # And locked, it stays as it was.
    c, _ = service.generate_option(pid, DesignParams(family="manual"), ["m1"], saved.id, [])
    assert c.masses[0].height_m == pytest.approx(15.0)


# ---------------------------------------------------------------- several sides, and Draw


SQUARE = box(0, 0, 60, 60)
BARS = DesignParams(family="bars", floors=5, depth_m=10)


def court(**kw):
    prm = DesignParams(family="court", floors=6, depth_m=10, **kw)
    return E.compose("t", SQUARE, Brief(), None, prm)


def drawing(prm):
    return prm.model_copy(update={"family": "manual"})


def box_edit(eid="drawn"):
    return Edit(id=eid, kind="add",
                params={"mass_id": eid, "footprint": to_rings(box(0, 0, 8, 8)), "floors": 2})


def test_passages_open_on_several_sides_at_once():
    one = {m.id for m in court(passage_sides=["N"]).masses}
    two = {m.id for m in court(passage_sides=["N", "S"]).masses}
    assert {"court.wing.N1.a", "court.wing.N1.b", "court.wing.S1"} <= one
    assert {"court.wing.N1.a", "court.wing.N1.b", "court.wing.S1.a", "court.wing.S1.b"} <= two
    assert "court.wing.S1" not in two


def test_several_sides_can_be_lowered_and_keep_the_others():
    floors = {m.id: m.floors for m in court(step_sides=["N", "E"], step_floors=2).masses}
    assert floors["court.wing.N1"] == floors["court.wing.E1"] == 4
    assert floors["court.wing.S1"] == floors["court.wing.W1"] == 6


def test_the_same_sides_are_the_same_recipe_in_any_order():
    assert court(passage_sides=["S", "N"]).id == court(passage_sides=["N", "S"]).id


def test_a_project_saved_with_one_side_still_loads():
    p = DesignParams.model_validate({"family": "court", "passage_side": "S", "step_side": None})
    assert p.passage_sides == ["S"] and p.step_sides == []


def test_draw_keeps_the_massing_and_the_history(pid):
    made, _ = service.generate_option(pid, BARS)
    moved, _ = service.add_edit(pid, made.id, edit("storeys", [made.masses[0].id], delta=1))
    drawn, _ = service.generate_option(pid, drawing(BARS), [], moved.id, moved.edits)
    assert drawn.family == "manual"
    assert drawn.geometry_hash == moved.geometry_hash, "switching to Draw changed the massing"
    assert [e.id for e in drawn.edits] == [e.id for e in moved.edits], "the history was lost"
    on_top, _ = service.add_edit(pid, drawn.id, box_edit())
    assert {m.id for m in moved.masses} < {m.id for m in on_top.masses}


def test_draw_keeps_a_fill_too(pid):
    made, _ = service.fill_option(pid)
    drawn, _ = service.generate_option(pid, DesignParams(family="manual"), [], made.id, [])
    assert drawn.geometry_hash == made.geometry_hash and drawn.masses


def test_draw_with_a_lock_keeps_the_massing(pid):
    made, _ = service.generate_option(pid, COURT)
    held = made.masses[0].id
    free = made.masses[1].id
    locked, _ = service.generate_option(pid, COURT, [held], made.id, [])
    moved, _ = service.add_edit(pid, locked.id, edit("storeys", [free], delta=1), [held])
    drawn, _ = service.generate_option(pid, drawing(COURT), [held], moved.id, moved.edits)
    assert drawn.geometry_hash == moved.geometry_hash
    assert held in drawn.locks


def test_what_was_drawn_survives_generating_again(pid):
    made, _ = service.generate_option(pid, BARS)
    drawn, _ = service.add_edit(pid, made.id, box_edit())
    frozen, _ = service.generate_option(pid, drawing(BARS), [], drawn.id, drawn.edits)
    again, _ = service.generate_option(pid, COURT, [], frozen.id, frozen.edits)
    ids = {m.id for m in again.masses}
    assert "drawn" in ids and any(i.startswith("court.") for i in ids)
    assert not any(i.startswith("bars.") for i in ids), "the old recipe's masses stayed behind"


def test_drawing_first_then_generating_keeps_the_drawing(pid):
    drawn, _ = service.add_edit(pid, None, box_edit())
    made, _ = service.generate_option(pid, COURT, [], drawn.id, drawn.edits)
    assert "drawn" in {m.id for m in made.masses} and len(made.masses) > 1


def test_previewing_draw_changes_nothing_and_saves_nothing(pid):
    made, _ = service.generate_option(pid, COURT)
    before = set(service.get(pid).options)
    out = service.preview_option(pid, drawing(COURT), [], made.id, [])
    assert sorted(m["id"] for m in out["masses"]) == sorted(m.id for m in made.masses)
    assert set(service.get(pid).options) == before


def test_a_drawing_outlasts_draw_when_a_lock_reshaped_the_recipe(pid):
    """Review round 12: the geometry was kept but the edit list was emptied, so generating again
    removed the drawing."""
    made, _ = service.generate_option(pid, COURT)
    held = made.masses[0].id
    locked, _ = service.generate_option(pid, COURT, [held], made.id, [])
    deeper = COURT.model_copy(update={"depth_m": 12})
    changed, _ = service.generate_option(pid, deeper, [held], locked.id, [])
    drawn, _ = service.add_edit(pid, changed.id, box_edit(), [held])
    frozen, _ = service.generate_option(pid, drawing(deeper), [held], drawn.id, drawn.edits)
    assert frozen.geometry_hash == drawn.geometry_hash
    assert [e.id for e in frozen.edits] == ["drawn"]
    again, _ = service.generate_option(pid, deeper, [held], frozen.id, frozen.edits)
    assert "drawn" in {m.id for m in again.masses}


def test_locking_after_draw_is_a_new_option(pid):
    """Review round 12: same id, so it overwrote the unlocked option and left no undo step."""
    made, _ = service.generate_option(pid, COURT)
    frozen, _ = service.generate_option(pid, drawing(COURT), [], made.id, [])
    locked, _ = service.generate_option(pid, drawing(COURT), [made.masses[0].id], frozen.id, [])
    assert locked.id != frozen.id and locked.parent_id == frozen.id
    assert service.get(pid).options[frozen.id].locks == []


def test_settings_kept_by_draw_do_not_overwrite_each_other(pid):
    made, _ = service.generate_option(pid, COURT)
    frozen, _ = service.generate_option(pid, drawing(COURT), [], made.id, [])
    other = service.generate_option(pid, drawing(COURT).model_copy(update={"depth_m": 12}), [],
                                    frozen.id, [])[0]
    assert other.id != frozen.id and other.geometry_hash == frozen.geometry_hash


def test_two_passages_still_measure_the_court():
    """Review round 12: only the first passage was closed, so a valid court read as no court."""
    from multitude.metrics import run_metrics
    for sides in (["N"], ["N", "S"], ["N", "E"]):
        opt = court(passage_sides=sides)
        m = {x.key: x.value for x in run_metrics(opt, SQUARE, Brief(), "t").metrics}
        assert m["court_area"] and m["court_width"] > 30, sides


def test_draw_on_an_option_out_of_date_with_the_brief_keeps_the_drawing(pid):
    """Review round 13: the history was emptied, so generating again removed the drawing."""
    made, _ = service.generate_option(pid, COURT)
    drawn, _ = service.add_edit(pid, made.id, box_edit())
    p = service.get(pid)
    brief = p.brief.model_copy(update={"floor_to_floor_m": 4.0})
    service.update_brief(pid, brief)
    old = service.get(pid).options[drawn.id]
    assert not service.geometry_current(service.get(pid), old)
    frozen, _ = service.generate_option(pid, drawing(COURT), [], drawn.id, old.edits)
    assert [e.id for e in frozen.edits] == ["drawn"]
    assert next(m for m in frozen.masses if m.id == "drawn").height_m == 8.0
    again, _ = service.generate_option(pid, COURT, [], frozen.id, frozen.edits)
    assert "drawn" in {m.id for m in again.masses}


def test_a_lock_replacing_a_passage_piece_still_measures_the_court():
    """Review round 13: measuring went by the pieces' names, so a same-shaped mass broke it."""
    from multitude.metrics import run_metrics
    plain = court(passage_sides=["N", "S"])
    piece = next(m for m in plain.masses if m.id == "court.wing.S1.a")
    plain.masses[plain.masses.index(piece)] = piece.model_copy(update={"id": "drawn"})
    m = {x.key: x.value for x in run_metrics(plain, SQUARE, Brief(), "t").metrics}
    assert m["court_area"] and m["court_width"] > 30


def test_reading_a_project_during_saves_does_not_fail(pid):
    """Found by the browser check: the options dict changed size while being read."""
    from fastapi.testclient import TestClient

    from multitude.api import app
    client = TestClient(app, raise_server_exceptions=False)
    made, _ = service.generate_option(pid, COURT)
    stop = threading.Event()
    codes = []

    def read():
        while not stop.is_set():
            codes.append(client.get(f"/api/projects/{pid}").status_code)
    t = threading.Thread(target=read)
    t.start()
    try:
        last = made
        for i in range(40):
            last, _ = service.add_edit(pid, last.id, box_edit(f"b{i}"), defer=True)
    finally:
        stop.set()
        t.join()
    assert codes and set(codes) == {200}, set(codes)


def test_a_moved_court_is_still_measured():
    """Review round 14: the recorded gap stays behind when every mass is moved."""
    from multitude.metrics import run_metrics
    plain = court(passage_sides=["N"])
    moved = play(plain.masses, edit("move", [m.id for m in plain.masses], dx=2.0, dy=0.0))
    opt = plain.model_copy(update={"masses": list(moved.values())})
    site = box(-5, -5, 70, 70)
    m = {x.key: x.value for x in run_metrics(opt, site, Brief(), "t").metrics}
    assert m["court_area"] and m["court_width"] > 30


def test_a_new_passage_gap_reruns_the_court_measure():
    """Review round 14: same geometry, so an old answer of no court was reused."""
    from multitude import graph
    with_gap = court(passage_sides=["N"])
    trace = [t.model_copy(update={"params": {k: v for k, v in t.params.items() if k != "gap"}})
             for t in with_gap.trace]
    without = with_gap.model_copy(update={"trace": trace})
    assert graph.measured_passages(with_gap) != graph.measured_passages(without)


def test_pieces_pulled_apart_do_not_invent_a_court():
    """Review round 15: the space between displaced pieces was filled and passed the check."""
    from multitude.metrics import run_metrics
    plain = court(passage_sides=["N"])
    moved = play(plain.masses, edit("move", ["court.wing.N1.a"], dx=10.0, dy=-12.0))
    opt = plain.model_copy(update={"masses": list(moved.values())})
    m = {x.key: x.value for x in run_metrics(opt, box(-20, -20, 80, 80), Brief(), "t").metrics}
    assert m["court_area"] is None


def test_a_scaled_court_is_still_measured():
    """Review round 16: an area limit failed a good court once the whole court was enlarged."""
    from multitude.metrics import run_metrics
    plain = court(passage_sides=["N"])
    ids = [m.id for m in plain.masses]
    grown = play(plain.masses, edit("scale", ids, fu=1.1, fv=1.1, ox=30.0, oy=30.0, angle=0.0))
    opt = plain.model_copy(update={"masses": list(grown.values())})
    m = {x.key: x.value for x in run_metrics(opt, box(-20, -20, 80, 80), Brief(), "t").metrics}
    assert m["court_area"] and m["court_width"] > 30


def test_pieces_pulled_apart_on_an_option_saved_with_the_gap_alone():
    """Review round 17: without the newer field, the size test was skipped and invented a court."""
    from multitude.metrics import run_metrics
    plain = court(passage_sides=["N"])
    moved = play(plain.masses, edit("move", ["court.wing.N1.a"], dx=10.0, dy=-12.0))
    trace = [t.model_copy(update={"params": {k: v for k, v in t.params.items()
                                             if k != "pieces_m2"}})
             for t in plain.trace]
    opt = plain.model_copy(update={"masses": list(moved.values()), "trace": trace})
    m = {x.key: x.value for x in run_metrics(opt, box(-20, -20, 80, 80), Brief(), "t").metrics}
    assert m["court_area"] is None
