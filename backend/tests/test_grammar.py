"""Grammar behaviour on the real candidate sites."""

from shapely.ops import unary_union

from multitude.contracts import Brief, DesignParams
from multitude.geometry import to_polygon
from multitude.grammar import generate
from multitude.metrics import run_metrics
from multitude.sites import site_polygon

ELTON, EGAN, ASHFORD = "3044480001", "3044520130", "3044460100"


def gen(bbl, **kw):
    locks = kw.pop("locks", None)
    parent = kw.pop("parent", None)
    return generate(bbl, site_polygon(bbl), Brief(), DesignParams(**kw), locks, parent)


def test_same_inputs_same_option():
    a, b = gen(ELTON, family="court"), gen(ELTON, family="court")
    assert a.id == b.id and a.geometry_hash == b.geometry_hash


def test_ids_stable_when_floors_change():
    a, b = gen(ELTON, family="court", floors=4), gen(ELTON, family="court", floors=7)
    assert [m.id for m in a.masses] == [m.id for m in b.masses]


def test_court_does_not_fit_on_shallow_site_and_says_why():
    o = gen(EGAN, family="court", depth_m=10)
    assert not o.generated and o.masses == []
    reason = next(t for t in o.trace if t.op == "perimeter_court").reason
    assert "too narrow" in reason


def test_lock_survives_regeneration():
    parent = gen(ASHFORD, family="court", floors=4, depth_m=12)
    lock = "court.wing.N1"
    child = gen(ASHFORD, family="court", floors=7, depth_m=10, passage_side="S",
                locks=[lock], parent=parent)
    pm = next(m for m in parent.masses if m.id == lock)
    cm = next(m for m in child.masses if m.id == lock)
    assert cm.locked and cm.footprint == pm.footprint and cm.floors == pm.floors == 4
    polys = [to_polygon(m.footprint) for m in child.masses]
    assert sum(p.area for p in polys) - unary_union(polys).area < 0.05  # no overlaps
    checks = {c.key: c for c in run_metrics(child, site_polygon(ASHFORD), Brief(), "h",
                                            parent).checks}
    assert checks["locks"].assessment == "pass"
    assert checks["inside_lot"].assessment == "pass"


def test_all_generated_options_stay_inside_their_lot():
    for bbl in (ELTON, EGAN, ASHFORD):
        for p in (dict(family="court"), dict(family="bars"),
                  dict(family="bars", bar_axis="site_long", connector=True),
                  dict(family="court", depth_m=9, passage_side="E", step_side="S")):
            o = gen(bbl, **p)
            if not o.generated:
                continue
            u = unary_union([to_polygon(m.footprint) for m in o.masses])
            assert u.difference(site_polygon(bbl)).area < 0.01, (bbl, p)
