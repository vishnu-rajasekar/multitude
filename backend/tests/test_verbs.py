"""Spatial verbs on a plain 40 x 20 m, 5-storey block, with answers worked out by hand."""

import pytest
from shapely.geometry import Polygon, box

from multitude import verbs
from multitude.contracts import DesignOption, Mass
from multitude.geometry import to_polygon, to_rings
from multitude.metrics import gfa, height_bands

FTF = 3.0


BLOCK = box(0, 0, 40, 20)


def block(mid="m", fp=BLOCK, floors=5, base=0.0, locked=False):
    return Mass(
        id=mid,
        role="manual",
        footprint=to_rings(fp),
        floors=floors,
        height_m=floors * FTF,
        base_m=base,
        locked=locked,
        created_by="t",
    )


def area(ms):
    return gfa(
        DesignOption(
            id="o",
            site_bbl="x",
            family="manual",
            params={"family": "manual"},
            masses=ms,
            trace=[],
            generated=True,
            geometry_hash="h",
            method_version="t",
        )
    )


def no_overlap(ms):
    """No two masses share volume: in every elevation band their plans are disjoint."""
    for i, a in enumerate(ms):
        for b in ms[i + 1 :]:
            lo = max(a.base_m, b.base_m)
            hi = min(a.base_m + a.height_m, b.base_m + b.height_m)
            if (
                hi - lo > 1e-6
                and to_polygon(a.footprint).intersection(to_polygon(b.footprint)).area > 1e-6
            ):
                return False
    return True


def run(verb, params, ms=None, targets=("m",)):
    ms = ms or [block()]
    out, sentence = verbs.apply(verb, ms, list(targets), params, FTF)
    assert sentence and no_overlap(out), (verb, sentence)
    return out


def test_notch_removes_a_corner_from_the_top_storeys_only():
    out = run("notch", {"corner": "NE", "width": 6, "depth": 5, "storeys": 2})
    assert area(out) == pytest.approx(5 * 800 - 2 * 30)
    assert {m.base_m for m in out} == {0.0, 9.0}


def test_full_height_notch_and_carve():
    assert area(
        run("notch", {"corner": "SW", "width": 10, "depth": 10, "storeys": 0})
    ) == pytest.approx(5 * 700)
    # Carve: top 2 storeys lose a 4 m strip on the south side (40 x 4 m).
    assert area(run("carve", {"side": "S", "depth": 4, "storeys": 2})) == pytest.approx(
        5 * 800 - 2 * 160
    )


def test_puncture_makes_a_light_well_through_every_storey():
    out = run("puncture", {"width": 6, "depth": 6})
    assert area(out) == pytest.approx(5 * (800 - 36))
    assert len(to_polygon(out[0].footprint).interiors) == 1


def _hole(out):
    from shapely.geometry import Polygon
    return Polygon(out[0].footprint[1])


def test_puncture_turns_by_an_angle_and_follows_the_mass_or_the_cplane():
    from shapely import affinity
    turned = affinity.rotate(BLOCK, 30, origin=(20, 10))
    # Square to the world, turned 45 degrees: a diamond whose corners are 6 / sqrt 2 * 2 apart.
    out = run("puncture", {"width": 6, "depth": 6, "angle": 45})
    x0, y0, x1, y1 = _hole(out).bounds
    assert x1 - x0 == pytest.approx(6 * 2 ** 0.5, abs=2e-3)
    assert area(out) == pytest.approx(5 * (800 - 36), abs=0.05)
    # Following the mass: a 12 x 4 hole in a block turned 30 degrees lies along its long edge.
    out = run("puncture", {"width": 12, "depth": 4, "align": "mass"}, ms=[block(fp=turned)])
    back = affinity.rotate(_hole(out), -30, origin=(20, 10))
    bx0, by0, bx1, by1 = back.bounds
    assert (bx1 - bx0, by1 - by0) == (pytest.approx(12, abs=2e-3), pytest.approx(4, abs=2e-3))
    # Following the CPlane recorded when placed is the same as typing its angle.
    a = run("puncture", {"width": 12, "depth": 4, "align": "cplane", "cplane_deg": 30})
    b = run("puncture", {"width": 12, "depth": 4, "angle": 30})
    assert a[0].footprint == b[0].footprint


def test_a_puncture_placed_before_alignment_existed_is_unchanged():
    out = run("puncture", {"width": 6, "depth": 6})
    assert sorted(_hole(out).exterior.coords)[:4] == [(17, 7), (17, 7), (17, 13), (23, 7)]


def test_puncture_refuses_an_unknown_alignment():
    with pytest.raises(verbs.VerbError, match="align must be"):
        run("puncture", {"width": 6, "depth": 6, "align": "north"})


def test_lift_raises_the_mass_on_a_support():
    out = run("lift", {"storeys": 2, "support": 0.25})
    top = next(m for m in out if m.id == "m")
    assert top.base_m == pytest.approx(6.0)
    sup = next(m for m in out if m.id != "m")
    assert to_polygon(sup.footprint).area == pytest.approx(0.25 * 800)
    # Regression: floor area counts each plate at its real elevation (metrics 0.5). Before, the
    # lifted block was counted from the ground and overlapped the support: 4,000 m2, not 4,400.
    assert area(out) == pytest.approx(5 * 800 + 2 * 200)
    assert max(z1 for _, _, z1 in height_bands_of(out)) == pytest.approx(21.0)


def height_bands_of(ms):
    o = DesignOption(
        id="o",
        site_bbl="x",
        family="manual",
        params={"family": "manual"},
        masses=ms,
        trace=[],
        generated=True,
        geometry_hash="h",
        method_version="t",
    )
    return height_bands(o)


def test_taper_steps_back_each_storey():
    out = run("taper", {"side": "S", "step": 2, "from_storey": 2})
    # Storeys 1-2 full (800), storey 3 loses 2 m (720), storey 4 loses 4 m (640), storey 5 (560).
    assert area(out) == pytest.approx(800 + 800 + 720 + 640 + 560)


def test_extrude_shift_rotate_array_merge_keep_volume_sensible():
    assert area(run("extrude", {"side": "S", "depth": 8, "width": 0.5})) == pytest.approx(
        5 * (800 + 160)
    )
    assert area(run("shift", {"axis": "long", "distance": 5})) == pytest.approx(5 * 800, rel=1e-6)
    # Rotated corners are snapped to the 0.1 mm grid, so the area moves by a few parts per million.
    assert area(run("rotate", {"angle": 30})) == pytest.approx(5 * 800, rel=1e-5)
    assert area(run("array", {"count": 3, "direction": "E", "gap": 10})) == pytest.approx(15 * 800)
    two = [block("a", box(0, 0, 20, 20)), block("b", box(20, 0, 40, 20))]
    merged = run("merge", {}, two, targets=("a", "b"))
    assert len(merged) == 1 and merged[0].floors == 5


def test_locked_masses_are_refused_and_ids_stay_unique():
    with pytest.raises(verbs.VerbError):
        verbs.apply("notch", [block(locked=True)], ["m"], {}, FTF)
    once = run("notch", {"corner": "NE", "width": 4, "depth": 4, "storeys": 1})
    twice, _ = verbs.apply(
        "notch", once, ["m"], {"corner": "NE", "width": 4, "depth": 4, "storeys": 1}, FTF
    )
    ids = [m.id for m in twice]
    assert len(ids) == len(set(ids))


def test_merge_refuses_masses_that_do_not_touch():
    with pytest.raises(verbs.VerbError):
        verbs.apply(
            "merge",
            [block("a", box(0, 0, 10, 10)), block("b", box(30, 0, 40, 10))],
            ["a", "b"],
            {},
            FTF,
        )


def test_stacked_masses_are_not_an_overlap():
    """Regression: the overlap check compared plans only, so a notch (whole lower storeys with a
    notched top on them) failed it. It now compares masses at the same height."""
    from multitude.metrics import overlap_area

    out = run("notch", {"corner": "NE", "width": 6, "depth": 6, "storeys": 2})
    o = DesignOption(id="o", site_bbl="x", family="manual", params={"family": "manual"},
                     masses=out, trace=[], generated=True, geometry_hash="h", method_version="t")
    assert overlap_area(o) == pytest.approx(0.0)
    o.masses.append(block("dup", box(30, 0, 40, 20), floors=1))
    assert overlap_area(o) == pytest.approx(200.0)


def test_height_and_roof_count_stacked_masses_correctly():
    """Regression (review round 4): tallest mass ignored its base, and roof area counted the top
    of a mass that another mass stands on."""
    from multitude.contracts import Brief
    from multitude.metrics import run_metrics

    lower = block("a", box(0, 0, 10, 10), floors=2)
    upper = block("b", box(0, 0, 10, 10), floors=3, base=6.0)
    o = DesignOption(id="o", site_bbl="x", family="manual", params={"family": "manual"},
                     masses=[lower, upper], trace=[], generated=True, geometry_hash="h",
                     method_version="t")
    run = run_metrics(o, box(-5, -5, 15, 15), Brief(), "k")
    m = {x.key: x.value for x in run.metrics}
    assert m["max_height"] == pytest.approx(15.0)
    assert m["roof_area"] == pytest.approx(100.0)


def test_review_round_4_verb_fixes():
    from shapely import affinity

    # Merge refuses masses at different heights instead of deleting volume.
    low = block("a", box(0, 0, 10, 10), floors=2)
    high = block("b", box(0, 0, 10, 10), floors=3, base=6.0)
    with pytest.raises(verbs.VerbError):
        verbs.apply("merge", [low, high], ["a", "b"], {}, FTF)
    # Extrude attaches to a real wall on a rotated block.
    rotated = block("m", affinity.rotate(box(0, 0, 40, 20), 30, origin="centroid"))
    out = run("extrude", {"side": "S", "depth": 8, "width": 0.5}, [rotated])
    added = [m for m in out if m.id != "m"]
    assert len(added) == 1
    assert to_polygon(added[0].footprint).area == pytest.approx(20 * 8, rel=1e-3)


# Two wings meeting on a diagonal at (40, 0), as Court builds its corners.
EAST = Polygon([(30, 10), (40, 0), (40, 20), (30, 20)])
SOUTH = Polygon([(0, 0), (40, 0), (30, 10), (0, 10)])
CORNER = box(34, 0, 40, 6)


def _corner_left(ms, z):
    """Plan area inside the 6 x 6 corner at height z."""
    return sum(
        to_polygon(m.footprint).intersection(CORNER).area
        for m in ms
        if m.base_m <= z < m.base_m + m.height_m
    )


def test_notch_cuts_the_building_corner_across_both_wings():
    ms = [block("e", EAST), block("s", SOUTH)]
    p = {"corner": "SE", "width": 6, "depth": 6, "storeys": 0, "cut": "building"}
    out, note = verbs.apply("notch", ms, ["e"], p, FTF)
    assert _corner_left(out, 1.0) < 1e-6 and _corner_left(out, 13.0) < 1e-6
    assert "s: its part of the corner cut too" in note
    assert no_overlap(out)


def test_notch_on_the_top_storeys_cuts_both_wings_from_the_same_level():
    ms = [block("e", EAST), block("s", SOUTH)]
    p = {"corner": "SE", "width": 6, "depth": 6, "storeys": 2, "cut": "building"}
    out, _ = verbs.apply("notch", ms, ["e"], p, FTF)
    assert _corner_left(out, 13.0) < 1e-6 and _corner_left(out, 10.0) < 1e-6
    assert abs(_corner_left(out, 7.0) - 36.0) < 1e-6  # storeys 1 to 3 keep the whole corner


def test_notch_saved_without_cut_still_cuts_the_selected_mass_only():
    ms = [block("e", EAST), block("s", SOUTH)]
    out, _ = verbs.apply("notch", ms, ["e"], {"corner": "SE", "width": 6, "depth": 6}, FTF)
    assert _corner_left(out, 1.0) > 1.0  # the south wing's half of the corner stays
    out2, _ = verbs.apply(
        "notch", ms, ["e"], {"corner": "SE", "width": 6, "depth": 6, "cut": "mass"}, FTF
    )
    assert _corner_left(out2, 1.0) == _corner_left(out, 1.0)


def test_notch_leaves_a_locked_neighbour_and_says_so():
    ms = [block("e", EAST), block("s", SOUTH, locked=True)]
    p = {"corner": "SE", "width": 6, "depth": 6, "cut": "building"}
    out, note = verbs.apply("notch", ms, ["e"], p, FTF)
    assert "s is locked" in note
    assert next(m for m in out if m.id == "s") == ms[1]
