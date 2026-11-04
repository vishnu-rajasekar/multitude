"""Curves are objects, as in Rhino (v1.0.1): drawn, kept, transformed, and extruded into masses."""

import math

import pytest
from shapely.geometry import box

from multitude import edits as E
from multitude import service
from multitude.contracts import Edit, Mass
from multitude.geometry import to_polygon, to_rings

BBL = "3044480001"
FTF = 3.0
SQUARE = [[0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0]]


@pytest.fixture
def pid(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "PROJECTS_DIR", tmp_path)
    return service.create_project("curves", BBL).id


def curve(cid="c1", points=SQUARE, closed=True, **extra):
    return Edit(id=f"e-{cid}", kind="curve", params={"curve_id": cid, "points": points,
                                                      "closed": closed, **extra})


def edit(kind, targets, eid=None, **params):
    return Edit(id=eid or f"e-{kind}", kind=kind, targets=list(targets), params=params)


def play(*es, masses=()):
    ms, cs, log = E.replay_model(list(masses), [], list(es), FTF)
    return ms, {c.id: c for c in cs}, log


def test_a_drawn_curve_stays_in_the_model():
    ms, cs, log = play(curve())
    assert ms == [] and cs["c1"].closed and len(cs["c1"].points) == 4
    assert log[-1].applied


def test_closing_point_is_not_kept_twice():
    _, cs, _ = play(curve(points=[*SQUARE, SQUARE[0]]))
    assert len(cs["c1"].points) == 4


def test_extrude_makes_a_mass_and_keeps_the_curve_unless_asked():
    ms, cs, _ = play(curve(), edit("extrude", ["c1"], floors=4, new_ids=["m1"]))
    assert [m.id for m in ms] == ["m1"] and "c1" in cs
    m = ms[0]
    assert m.floors == 4 and m.height_m == 12.0 and m.base_m == 0.0
    assert math.isclose(to_polygon(m.footprint).area, 100.0)
    ms, cs, _ = play(curve(), edit("extrude", ["c1"], floors=2, new_ids=["m1"], delete_input=True))
    assert len(ms) == 1 and cs == {}


def test_extrude_starts_at_the_curve_height():
    raised = [[x, y, 6.0] for x, y, _ in SQUARE]
    ms, _, _ = play(curve(points=raised), edit("extrude", ["c1"], floors=1, new_ids=["m1"]))
    assert ms[0].base_m == 6.0


@pytest.mark.parametrize("points,closed,why", [
    (SQUARE[:3], False, "open"),
    ([[0, 0, 0], [10, 10, 0], [10, 0, 0], [0, 10, 0]], True, "crosses itself"),
])
def test_extrude_refuses_what_it_cannot_make(points, closed, why):
    # An upright curve is no longer refused: since step 2 it extrudes along its normal
    # (test_solid.test_extrude_an_upright_curve_along_its_normal).
    ms, _, log = play(curve(points=points, closed=closed), edit("extrude", ["c1"], floors=2))
    assert ms == [] and not log[-1].applied and why in log[-1].reason


def test_transforms_act_on_curves():
    _, cs, _ = play(curve(), edit("move", ["c1"], dx=5, dy=-2, dstoreys=1))
    assert cs["c1"].points[0] == (5.0, -2.0, 3.0)
    _, cs, _ = play(curve(), edit("rotate", ["c1"], angle=90, ox=0, oy=0))
    assert cs["c1"].points[1] == pytest.approx((0.0, 10.0, 0.0), abs=1e-9)
    _, cs, _ = play(curve(), edit("scale", ["c1"], fu=2, fv=1, ox=0, oy=0))
    assert cs["c1"].points[1] == (20.0, 0.0, 0.0)
    _, cs, _ = play(curve(), edit("mirror", ["c1"], ax=0, ay=0, bx=0, by=1))
    assert {p[0] for p in cs["c1"].points} == {0.0, -10.0}
    _, cs, _ = play(curve(), edit("copy", ["c1"], dx=20, dy=0, new_ids=["c2"]))
    assert set(cs) == {"c1", "c2"} and cs["c2"].points[0] == (20.0, 0.0, 0.0)
    _, cs, _ = play(curve(), edit("delete", ["c1"]))
    assert cs == {}


def test_circle_stays_a_circle_until_stretched():
    ring = [[5 + 5 * math.cos(a), 5 + 5 * math.sin(a), 0] for a in
            [i * 2 * math.pi / 32 for i in range(32)]]
    c = curve(points=ring, circle=[5, 5, 0, 5])
    _, cs, _ = play(c, edit("move", ["c1"], dx=1, dy=0))
    assert cs["c1"].circle == (6.0, 5.0, 0.0, 5.0)
    _, cs, _ = play(c, edit("scale", ["c1"], fu=2, fv=2, ox=5, oy=5))
    assert cs["c1"].circle == (5.0, 5.0, 0.0, 10.0)
    _, cs, _ = play(c, edit("scale", ["c1"], fu=2, fv=1, ox=5, oy=5))
    assert cs["c1"].circle is None and cs["c1"].closed


def test_one_edit_on_a_curve_and_a_mass_together():
    m = Mass(id="m", role="manual", footprint=to_rings(box(30, 0, 40, 10)), floors=2,
             height_m=6.0, created_by="t")
    ms, cs, log = play(curve(), edit("copy", ["c1", "m"], dx=0, dy=50, new_ids=["c2", "m2"]),
                       masses=[m])
    assert {x.id for x in ms} == {"m", "m2"} and set(cs) == {"c1", "c2"}
    assert to_polygon(next(x for x in ms if x.id == "m2").footprint).bounds[1] == 50


def test_mass_only_commands_refuse_a_lone_curve():
    _, _, log = play(curve(), edit("storeys", ["c1"], floors=3))
    assert not log[-1].applied and "masses, not curves" in log[-1].reason


def test_curves_ride_through_the_service_and_undo_order(pid):
    a, _ = service.add_edit(pid, None, curve())
    assert [c.id for c in a.curves] == ["c1"] and a.masses == []
    b, _ = service.add_edit(pid, a.id, edit("extrude", ["c1"], floors=3, new_ids=["m1"]))
    assert [m.id for m in b.masses] == ["m1"] and [c.id for c in b.curves] == ["c1"]
    p = service.get(pid)
    assert p.options[a.id].curves and p.options[b.id].parent_id == a.id
    c, _ = service.add_edit(pid, b.id, curve("c9", SQUARE[:3], closed=False))
    with pytest.raises(E.EditError, match="open"):  # a new edit that cannot apply is refused
        service.add_edit(pid, c.id, edit("extrude", ["c9"], floors=1))


def test_curves_do_not_change_what_studies_see(pid):
    a, _ = service.add_edit(pid, None, edit("add", [], mass_id="m",
                                             footprint=to_rings(box(0, 0, 10, 10)), floors=2))
    b, _ = service.add_edit(pid, a.id, curve(points=[[20, 0, 0], [30, 0, 0], [30, 5, 0]]))
    assert a.geometry_hash == b.geometry_hash
