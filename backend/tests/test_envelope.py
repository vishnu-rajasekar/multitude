"""The envelope (envelope.py) against hand calculations and the user's ABECE results."""

import pytest

from multitude import envelope as E


def test_masonry_cavity_wall_u_by_hand():
    # ISO 6946: 0.13 + 0.1025/0.77 + 0.18 + 0.1/0.022 + 0.14/0.51 + 0.013/0.57 + 0.04
    r = 0.13 + 0.1025 / 0.77 + 0.18 + 0.1 / 0.022 + 0.14 / 0.51 + 0.013 / 0.57 + 0.04
    w = E.wall_u("masonry_cavity")
    assert w["r_total"] == pytest.approx(r)
    assert w["u_layers"] == pytest.approx(1 / r)
    assert 0 < w["du_fixings"] < 0.01  # thin stainless ties barely matter


def test_rainscreen_leaves_out_the_vented_layers_and_takes_still_air_outside():
    w = E.wall_u("rainscreen")
    names = [n for n, _ in w["layers"]]
    assert not any("panel" in n.lower() or "cavity" in n.lower() for n in names)
    assert w["r_se"] == E.R_SI
    r = 0.13 + 0.13 + 0.16 / 0.035 + 0.2 / 2.3 + 0.015 / 0.57
    assert w["u"] == pytest.approx(1 / r + 0.06)


def test_curtain_wall_reproduces_the_abece_module():
    """The ABECE spreadsheet: Ucw 1.906 for the FW 60+ module with its own glass share."""
    share = E.CW["vision_m2"] / E.CW["module_m2"]
    assert E.curtain_wall_u("double_solar", share)["u"] == pytest.approx(1.906, abs=0.005)


def test_window_u_by_hand_for_one_punched_window():
    # Punched at 40%: one window 2.618 x 1.65 m; frame 0.12 m all round.
    w, h, b = 0.4 * 3.6 * 3.0 / 1.65, 1.65, 0.12
    ag = (w - 2 * b) * (h - 2 * b)
    af = w * h - ag
    lg = 2 * (w - 2 * b + h - 2 * b)
    uw = (ag * 1.0 + af * 2.1 + lg * 0.106) / (w * h)
    assert E.window_u("aluminium", "double_solar", "punched", 0.4)["u"] == pytest.approx(uw)


def test_better_parts_give_lower_u():
    assert E.window_u("timber", "triple", "punched", 0.4)["u"] < \
        E.window_u("steel", "double_solar", "punched", 0.4)["u"]
    for s in ("rainscreen", "masonry_cavity", "precast"):
        assert E.wall_u(s)["u"] < 0.36  # better than the old assumed wall (IECC 4A mass wall)


def test_surface_checks_use_the_abece_conditions():
    """At 20 C, 50% inside the dew point is 9.3 C, as in the ABECE sheet (9.5 rounded there); at
    0 C outside every ABECE junction stays above it."""
    c = E.surface_checks("rainscreen", "aluminium", "double_solar", 0.0)
    assert c["dew_point_c"] == pytest.approx(9.3, abs=0.1)
    therm = [p for p in c["parts"] if p["source"] == "ABECE THERM model"]
    assert therm and all(p["ok"] for p in therm)


def test_junctions_without_a_model_are_not_passed():
    c = E.surface_checks("rainscreen", "pvc", "double_solar", 0.6)
    missing = [p for p in c["parts"] if p["f_rsi"] is None]
    assert missing and all(p["ok"] is None for p in missing)


def test_the_facade_reaches_the_room_study():
    """A curtain wall loses more heat than an insulated masonry wall; triple glass beats
    double; solar control glass with a frame lets in less light than the old unframed window."""
    from shapely.geometry import box
    from test_performance import mass, option_of

    from multitude import performance
    from multitude.contracts import Envelope, Glazing

    opt = option_of(mass("a", box(0, 0, 40, 12), floors=3))

    def heat(**kw):
        r = performance.analyse(opt, [], Glazing(), Envelope(**kw))["rooms"]
        return sum(x["heat"] for x in r) / len(r), sum(x["sda"] for x in r) / len(r)

    cw, _ = heat(system="curtain_wall")
    brick, _ = heat(system="masonry_cavity")
    triple, _ = heat(system="masonry_cavity", glass="triple")
    assert cw > brick > triple
    _, light_low_e = heat(glass="double_low_e")
    _, light_solar = heat(glass="double_solar")
    assert light_low_e >= light_solar
