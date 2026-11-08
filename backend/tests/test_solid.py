"""Solids (v1.0.1, D24): sloped, twisted and bent masses, measured storey by storey, with exact lot
and envelope checks, Rhino's deformations, and Booleans on any shape."""

import math

import pytest
from shapely.geometry import box

from multitude import edits as E
from multitude import graph, service
from multitude import solid as S
from multitude.contracts import Brief, DesignOption, DesignParams, Edit, Mass
from multitude.geometry import to_polygon, to_rings
from multitude.metrics import run_metrics, storey_option

FTF = 3.0
BBL = "3044480001"


def block(mid="m", x0=0.0, y0=0.0, x1=20.0, y1=12.0, floors=6, base=0.0):
    return Mass(id=mid, role="manual", footprint=to_rings(box(x0, y0, x1, y1)), floors=floors,
                height_m=floors * FTF, base_m=base, created_by="t")


def edit(kind, targets=("m",), eid=None, **params):
    return Edit(id=eid or f"e-{kind}", kind=kind, targets=list(targets), params=params)


def play(*es, masses=None):
    ms, cs, log = E.replay_model(masses or [block()], [], list(es), FTF)
    assert all(r.applied for r in log), [r.reason for r in log]
    return {m.id: m for m in ms}


def option(masses, oid="o"):
    return DesignOption(id=oid, site_bbl=BBL, family="manual", params=DesignParams(family="manual"),
                        method_version="t", masses=masses, trace=[], geometry_hash="h",
                        generated=True)


# ---- measuring: plates are exact where they can be ----------------------------------------


def test_a_sheared_block_keeps_every_plate_and_overhangs_in_plan():
    m = play(edit("shear", origin=[0, 0, 0], along=[1, 0, 0], by=[0, 0, 1], angle=20))["m"]
    assert m.solid is not None and m.floors == 6 and m.height_m == pytest.approx(18.0)
    for plate, _, _ in S.storey_plates(m):
        assert plate.area == pytest.approx(240.0, abs=1e-6)
    lean = 18 * math.tan(math.radians(20))
    # Stored outlines are rounded to the millimetre (geometry.to_rings).
    assert to_polygon(m.footprint).area == pytest.approx(12 * (20 + lean), rel=1e-5)


def test_a_twisted_block_keeps_its_plates_within_half_a_percent():
    m = play(edit("twist", a=[10, 6, 0], b=[10, 6, 18], angle=45))["m"]
    for plate, _, _ in S.storey_plates(m):
        assert plate.area == pytest.approx(240.0, rel=0.005)


def test_a_tapered_block_has_plates_that_shrink_as_the_square():
    m = play(edit("taper", a=[10, 6, 0], b=[10, 6, 18], f0=1.0, f1=0.5))["m"]
    for k, (plate, _, _) in enumerate(S.storey_plates(m)):
        f = 1 - 0.5 * (1.5 + 3 * k) / 18
        assert plate.area == pytest.approx(240 * f * f, rel=1e-4)


def test_metrics_measure_solids_by_storey():
    m = play(edit("taper", a=[10, 6, 0], b=[10, 6, 18], f0=1.0, f1=0.5))["m"]
    site = box(-50, -50, 70, 70)
    run = run_metrics(option([m]), site, Brief(), "t")
    gfa = {x.key: x.value for x in run.metrics}["gfa"]
    # The same plates, stored to the millimetre for measuring.
    assert gfa == pytest.approx(sum(p.area for p, _, _ in S.storey_plates(m)), rel=1e-6)
    assert len(storey_option(option([m])).masses) == 6


def test_the_lot_check_sees_an_overhang_that_the_ground_floor_does_not():
    m = play(edit("shear", origin=[0, 0, 0], along=[1, 0, 0], by=[0, 0, 1], angle=20))["m"]
    lot = box(-1, -1, 21, 13)  # the ground floor fits; the top leans 6.6 m past the lot
    checks = {c.key: c for c in run_metrics(option([m]), lot, Brief(), "t").checks}
    assert checks["inside_lot"].assessment == "fail"


def test_options_without_solids_are_measured_exactly_as_before():
    o = option([block()])
    assert storey_option(o) is o


# ---- Rhino's deformations as edits ----------------------------------------------------------


def test_bend_lifts_a_bar_and_keeps_it_solid():
    m = play(edit("bend", a=[0, 6, 0], b=[20, 6, 0], toward=[0, 0, 1], angle=30))["m"]
    assert m.solid is not None and m.base_m == pytest.approx(0.0, abs=1e-3) and m.height_m > 18


def test_a_deformation_that_would_go_underground_is_refused():
    _, _, log = E.replay_model([block()], [], [
        edit("bend", a=[0, 6, 0], b=[20, 6, 0], toward=[0, 0, -1], angle=30)], FTF)
    assert not log[-1].applied and "below the ground" in log[-1].reason


def test_transforms_move_a_solid_and_keep_its_volume():
    tw = edit("twist", a=[10, 6, 0], b=[10, 6, 18], angle=45)
    base = S.of_mass(play(tw)["m"]).volume()
    for e in [edit("move", dx=5, dy=1, dstoreys=1), edit("rotate", angle=30),
              edit("scale", fu=1, fv=1), edit("mirror", ax=0, ay=0, bx=0, by=1)]:
        m = play(tw, e)["m"]
        assert S.of_mass(m).volume() == pytest.approx(base, rel=1e-4), e.kind
    moved = play(tw, edit("move", dx=5, dy=0, dstoreys=1))["m"]
    assert moved.base_m == pytest.approx(3.0)
    got = play(tw, edit("copy", dx=30, dy=0, new_ids=["m2"]))
    assert set(got) == {"m", "m2"} and got["m2"].solid is not None


def test_old_commands_refuse_a_sloped_mass():
    tw = edit("twist", a=[10, 6, 0], b=[10, 6, 18], angle=45)
    for e in [edit("storeys", floors=3), edit("verb", verb="notch", corner="NE"),
              edit("wall", mx=20, my=6, nx=1, ny=0, distance=2)]:
        _, _, log = E.replay_model([block()], [], [tw, e], FTF)
        assert not log[-1].applied and "straight masses only" in log[-1].reason, e.kind


# ---- Booleans on any shape ---------------------------------------------------------------------


def test_union_of_unequal_heights_is_one_solid_and_of_equal_heights_one_prism():
    a, low, tall = block("a"), block("b", 10, 0, 30, 12, floors=3), block("c", 10, 0, 30, 12)
    out = play(edit("union", ["a", "b"]), masses=[a, low])
    assert list(out) == ["a"] and out["a"].solid is not None
    out = play(edit("union", ["a", "c"]), masses=[a, tall])
    assert out["a"].solid is None and to_polygon(out["a"].footprint).area == pytest.approx(360)


def test_exact_difference_cuts_anywhere_and_removes_the_cutter_as_in_rhino():
    a, cut = block("a"), block("c", 15, -1, 25, 13, floors=1, base=10.0)  # 10 m to 13 m
    out = play(edit("difference", ["a"], cutters=["c"], exact=True), masses=[a, cut])
    assert set(out) == {"a"}
    assert S.of_mass(out["a"]).volume() == pytest.approx(4320 - 5 * 12 * 3, rel=1e-6)


def test_split_keeps_both_parts():
    a, cut = block("a"), block("c", 15, -1, 25, 13, floors=6)
    out = play(edit("split", ["a"], cutters=["c"]), masses=[a, cut])
    assert {"a", "a.i0", "c"} <= set(out)
    assert S.of_mass(out["a.i0"]).volume() == pytest.approx(5 * 12 * 18, rel=1e-6)


def test_an_old_difference_without_exact_keeps_its_old_rule():
    a, cut = block("a"), block("c", 15, -1, 25, 13, floors=1, base=10.0)
    _, _, log = E.replay_model([a, cut], [], [edit("difference", ["a"], cutters=["c"])], FTF)
    assert not log[-1].applied and "storey lines" in log[-1].reason


# ---- upright curves extrude into solids ------------------------------------------------------


def test_extrude_an_upright_curve_along_its_normal():
    wall = [[0, 0, 0], [8, 0, 0], [8, 0, 6], [0, 0, 6]]
    ms, _, log = E.replay_model([], [], [
        Edit(id="c", kind="curve", params={"curve_id": "c1", "points": wall, "closed": True}),
        edit("extrude", ["c1"], distance=5, new_ids=["w"])], FTF)
    assert log[-1].applied, log[-1].reason
    assert S.of_mass(ms[0]).volume() == pytest.approx(8 * 6 * 5, rel=1e-6)


# ---- the floor height and the other studies ----------------------------------------------------


def test_a_solid_follows_a_new_floor_height():
    m = play(edit("twist", a=[10, 6, 0], b=[10, 6, 18], angle=45))["m"]
    r = E.rescale(m, 3.5)
    assert r.height_m == pytest.approx(21.0) and max(z for _, _, z in r.solid.vertices) == \
        pytest.approx(21.0, abs=1e-5)


def test_studies_that_read_straight_masses_say_they_did_not_run(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "PROJECTS_DIR", tmp_path)
    pid = service.create_project("solids", BBL).id
    a, _ = service.add_edit(pid, None, edit("add", [], mass_id="m",
                                             footprint=to_rings(box(0, 0, 12, 10)), floors=3))
    b, _ = service.add_edit(pid, a.id, edit("twist", ["m"], a=[6, 5, 0], b=[6, 5, 9], angle=30))
    service.ensure_studies(pid, b.id)  # the slow studies, if they were left for later
    runs = service.get(pid).runs[b.id]
    assert runs["metrics"].exec_state == "ok" and runs["metrics"].metrics
    for study in [s for s in graph.STUDIES if s != "metrics"]:
        c = runs[study].checks[0]
        assert c.assessment == "unassessed" and "not run" in c.label, study


def test_array_makes_a_grid_of_copies_in_one_edit():
    out = play(edit("array", nx=3, ny=2, nz=1, x=[1, 0], y=[0, 1], sx=30, sy=20, sz=0))
    assert len(out) == 6 and "m.r2.1.0" in out
    assert to_polygon(out["m.r2.1.0"].footprint).bounds[:2] == pytest.approx((60.0, 20.0))
    up = play(edit("array", nx=1, ny=1, nz=3, sz=18))
    assert sorted(m.base_m for m in up.values()) == [0.0, 18.0, 36.0]


def test_storey_plates_are_simplified_to_a_centimetre_for_measuring():
    # A slice of a curved mesh has a point every few centimetres; the checks that walk its edges
    # were three times slower for it (Nov 8: a move with a twisted and a bent mass took 0.75 s).
    m = play(edit("twist", a=[10, 6, 0], b=[10, 6, 18], angle=70))["m"]
    exact = [p for p, _, _ in S.storey_plates(m)]
    measured = storey_option(option([m])).masses
    assert len(measured) == len(exact)
    for p, q in zip(exact, measured, strict=True):
        assert len(q.footprint[0]) < len(p.exterior.coords)
        assert to_polygon(q.footprint).area == pytest.approx(p.area, rel=5e-4)
