"""Structure screen on simple blocks, with answers worked out by hand from the declared rules."""

import math

import pytest
from shapely.geometry import box

from multitude import verbs
from multitude.contracts import Brief, DesignOption, Mass
from multitude.geometry import to_rings
from multitude.structure import run_structure


def option(masses):
    return DesignOption(id="o", site_bbl="x", family="manual", params={"family": "manual"},
                        masses=masses, trace=[], generated=True, geometry_hash="h",
                        method_version="t")


def block(fp=None, floors=5, ftf=3.0):
    fp = fp if fp is not None else box(0, 0, 40, 10)
    return Mass(id="m", role="manual", footprint=to_rings(fp), floors=floors,
                height_m=floors * ftf, created_by="t")


def result(run):
    return ({m.key: m.value for m in run.metrics}, {c.key: c.assessment for c in run.checks})


def test_concrete_flat_slab_on_a_10_m_deep_block():
    m, c = result(run_structure(option([block()]), Brief(), "k"))
    # 10 m deep > 9 m economic span: two spans of 5 m, one internal column line.
    # 40 m long, bays aimed at 7 m (middle of 5 to 9): six bays of 6.67 m.
    # Depth = max(0.20, 6.67 / 28) = 0.238 m.
    assert m["internal_column_lines"] == 1
    assert m["longest_span"] == pytest.approx(40 / 6)
    assert m["structure_depth"] == pytest.approx(40 / 6 / 28)
    assert m["clear_height"] == pytest.approx(3.0 - 40 / 6 / 28 - 0.25)
    assert c["clear_height"] == "pass" and c["span"] == "pass"


def test_clt_needs_more_floor_to_floor_than_concrete():
    b = Brief(structural_system="clt")
    m, c = result(run_structure(option([block(box(0, 0, 42, 14))]), b, "k"))
    # 14 m deep: two 7 m spans; 42 m long: six 7 m bays. Depth = 7/30 + 0.08 = 0.313 m.
    assert m["structure_depth"] == pytest.approx(7 / 30 + 0.08)
    # 3.0 - 0.313 - 0.25 = 2.437 m, just under the 2.44 m (8 ft) assumption.
    assert c["clear_height"] == "fail"
    b2 = b.model_copy(update={"floor_to_floor_m": 3.1})
    assert result(run_structure(option([block(box(0, 0, 42, 14), ftf=3.1)]), b2, "k"))[1][
        "clear_height"] == "pass"


def test_lifted_mass_is_flagged_as_a_cantilever():
    lifted, _ = verbs.apply("lift", [block(box(0, 0, 40, 20))], ["m"],
                            {"storeys": 2, "support": 0.35}, 3.0)
    m, c = result(run_structure(option(lifted), Brief(), "k"))
    assert c["cantilever"] == "fail"
    run = run_structure(option(lifted), Brief(), "k")
    reach = next(x.value for x in run.checks if x.key == "cantilever")
    # Support is the plan scaled by sqrt(0.35) about the centre. The furthest unsupported point
    # is a corner: (40 - 23.66) / 2 = 8.17 m and (20 - 11.83) / 2 = 4.08 m from the support's
    # corner, so hypot(8.17, 4.08) = 9.13 m.
    k = 0.35 ** 0.5
    assert reach == pytest.approx(math.hypot((40 - 40 * k) / 2, (20 - 20 * k) / 2), rel=1e-3)


def test_ground_masses_have_no_cantilever_check():
    _, c = result(run_structure(option([block()]), Brief(), "k"))
    assert "cantilever" not in c


def test_review_round_4_structure_fixes():
    import json

    from multitude.contracts import Declared

    # A mass raised with nothing below: a failed check with no value, and JSON-safe output.
    floating = block().model_copy(update={"base_m": 3.0})
    run = run_structure(option([floating]), Brief(), "k")
    chk = next(c for c in run.checks if c.key == "cantilever")
    assert chk.assessment == "fail" and chk.value is None
    json.dumps(run.model_dump(), allow_nan=False)
    # Unknown services zone: clear height unknown and unassessed, never treated as zero.
    b = Brief(services_zone_m=Declared(value=None, unit="m", source="test"))
    m, c = result(run_structure(option([block()]), b, "k"))
    assert m["clear_height"] is None and c["clear_height"] == "unassessed"
    # Clear height uses the building's own storey height, not the brief's.
    m4, _ = result(run_structure(option([block()]), Brief(floor_to_floor_m=4.0), "k"))
    assert m4["clear_height"] == pytest.approx(3.0 - 40 / 6 / 28 - 0.25)
    # Splitting one solid into stacked pieces does not change the core allowance.
    whole = block(box(0, 0, 10, 10), floors=5)
    low = block(box(0, 0, 10, 10), floors=2)
    high = block(box(0, 0, 10, 10), floors=3).model_copy(update={"id": "m2", "base_m": 6.0})
    a, _ = result(run_structure(option([whole]), Brief(), "k"))
    b2, _ = result(run_structure(option([low, high]), Brief(), "k"))
    assert a["cores"] == b2["cores"] == 1
    assert a["core_area_share"] == pytest.approx(b2["core_area_share"])
