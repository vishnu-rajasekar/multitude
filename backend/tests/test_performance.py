"""Daylight, energy, overheating and the climate diagrams. Answers by hand where possible.

The comparison with Radiance and EnergyPlus needs those programs installed, so it lives in
scripts/daylight_bench.py and scripts/energy_bench.py; these tests need nothing but the stored data.
"""

import math

import numpy as np
import pytest
from fastapi.testclient import TestClient
from shapely.geometry import box

from multitude import climate, codeprint, daylight, energy, performance, service
from multitude.api import app
from multitude.contracts import Brief, DesignParams, Mass
from multitude.geometry import to_rings
from multitude.grammar import generate
from multitude.sites import candidates, site_polygon


def mass(id_, plan, floors=4, base=0.0):
    return Mass(
        id=id_,
        role="manual",
        footprint=to_rings(plan),
        base_m=base,
        floors=floors,
        height_m=floors * 3.0,
        created_by="test",
    )


def option_of(*masses):
    bbl = candidates()[0].bbl
    opt = generate(bbl, site_polygon(bbl), Brief(), DesignParams(family="bars", floors=4))
    return opt.model_copy(update={"masses": list(masses)})


# ------------------------------------------------------------------ the sky
def test_patches_cover_the_sky():
    v, omega = daylight.patch_vectors()
    assert omega[1:].sum() == pytest.approx(2 * math.pi, rel=0.001)
    # Each patch's directions must really lie in it: the top band's patch is near the zenith.
    assert v[145][2] == pytest.approx(1.0)
    assert np.linalg.norm(v[1:], axis=1) == pytest.approx(np.ones(145))


def test_patch_order_matches_the_stored_room_table():
    """A south-facing room gets its light from patches to the south, or masks would hit the wrong
    sky.
    This is the check that the order of patches here is the order Radiance used."""
    v, _ = daylight.patch_vectors()
    south = daylight.table_for((0.0, -1.0)).sum(axis=0)
    north = daylight.table_for((0.0, 1.0)).sum(axis=0)
    assert (south[1:] * v[1:, 1]).sum() < 0 < (north[1:] * v[1:, 1]).sum()
    east = daylight.table_for((1.0, 0.0)).sum(axis=0)
    assert (east[1:] * v[1:, 0]).sum() > 0


def test_open_sky_is_fully_seen():
    assert daylight.sky_mask((0, 0, 5), (0, -1), []).min() == 1.0


def test_tall_wall_in_front_hides_the_low_sky_only():
    # A wall 10 m away across the window's outlook, rising 10 m above it: 45 degrees.
    wall = (box(-500, -10.2, 500, -10), 0.0, 15.0)
    m = daylight.sky_mask((0, 0, 5), (0, -1), [wall])
    v, _ = daylight.patch_vectors()
    alt = np.degrees(np.arcsin(v[:, 2]))
    south = v[:, 1] < -0.9 * np.cos(np.radians(alt))  # compass direction, whatever the height
    assert m[(alt < 30) & south].max() == 0.0, "low sky to the south is behind the wall"
    assert m[(alt > 60) & south].min() == 1.0, "high sky is above it"


def test_a_building_below_the_window_blocks_nothing():
    low = (box(-50, -30, 50, -5), 0.0, 4.0)
    assert daylight.sky_mask((0, 0, 5), (0, -1), [low]).min() == 1.0


def test_lifted_mass_lets_sky_through_underneath():
    lifted = (box(-5, -20, 5, -10), 30.0, 40.0)
    m = daylight.sky_mask((0, 0, 5), (0, -1), [lifted])
    v, _ = daylight.patch_vectors()
    alt = np.degrees(np.arcsin(v[:, 2]))
    assert m[(alt < 12) & (v[:, 1] < -0.9)].min() == 1.0


def test_window_inside_another_solid_sees_nothing():
    inside = (box(-5, -5, 5, 5), 0.0, 20.0)
    assert daylight.sky_mask((0, 0, 5), (0, -1), [inside]).max() == 0.0


# ------------------------------------------------------------------ daylight
def _sda(normal, mask=None):
    sky = np.load(daylight.SKY_PATH)["sky"][:, daylight.OCCUPIED_IDX]
    m = np.ones(146) if mask is None else mask
    return daylight.sda(daylight.annual_lux(daylight.table_for(normal), m, sky, normal))


def test_occupied_hours_are_ten_a_day():
    assert daylight.OCCUPIED.sum() == 3650


def test_daylight_follows_the_sun_and_falls_with_the_view():
    south, north = _sda((0.0, -1.0)), _sda((0.0, 1.0))
    assert 0 < north < south < 1
    half = np.ones(146)
    v, _ = daylight.patch_vectors()
    half[1:][v[1:, 2] < math.sin(math.radians(40))] = 0.0  # a canyon
    assert _sda((0.0, -1.0), half) < south


def test_annual_lux_is_linear_in_the_sky():
    sky = np.load(daylight.SKY_PATH)["sky"][:, daylight.OCCUPIED_IDX][:, :50]
    t = daylight.table_for((0.0, -1.0))
    a = daylight.annual_lux(t, np.ones(146), sky, (0.0, -1.0))
    b = daylight.annual_lux(t, np.ones(146), 2 * sky, (0.0, -1.0))
    assert b == pytest.approx(2 * a, rel=1e-5)


def test_open_ground_gives_back_the_table_it_was_traced_on():
    sky = np.load(daylight.SKY_PATH)["sky"][:, daylight.OCCUPIED_IDX][:, :200]
    n = (0.0, -1.0)
    t, g = daylight.table_for(n), daylight.ground_for(n)
    assert 0.0 < g.sum() < 0.2 * t.sum()  # light off the ground is a small part
    split = daylight.annual_lux(t, np.ones(146), sky, n, g)
    assert split == pytest.approx(179.0 * (t @ sky), rel=1e-4, abs=1e-3)


def test_a_street_in_shade_sends_less_light_than_open_ground():
    sky = np.load(daylight.SKY_PATH)["sky"][:, daylight.OCCUPIED_IDX]
    n = (0.0, -1.0)
    # A tall block 20 m across the street from a first-floor window.
    scene = daylight.SkyScene([(box(-50, -32, 50, -20), 0.0, 40.0)])
    at = (0.0, 0.1, 4.6)
    seen, wall = scene.ground_view(at, n)
    assert 0.0 < wall < 1.0 and seen[1:].max() <= 1.0 - wall + 1e-9
    open_seen, open_wall = daylight.SkyScene([]).ground_view(at, n)
    assert open_wall == 0.0 and open_seen == pytest.approx(np.ones(146))
    t, g, m = daylight.table_for(n), daylight.ground_for(n), scene.mask(at, n)
    street = daylight.annual_lux(t, m, sky, n, g, (seen, wall))
    no_street = daylight.annual_lux(t, m, sky, n, g)
    assert street.sum() < no_street.sum()


def test_neighbours_facing_the_sun_are_brighter_than_those_in_shade():
    out = daylight.Outside(np.load(daylight.SKY_PATH)["sky"][:, daylight.OCCUPIED_IDX])
    half = np.ones(146)
    # A north window looks at walls facing south; a south window at walls facing north.
    assert out.wall((0.0, 1.0), half).sum() > 1.5 * out.wall((0.0, -1.0), half).sum()
    # And a wall in a narrower street, seeing less sky, is darker.
    v, _ = daylight.patch_vectors()
    canyon = half.copy()
    canyon[1:][v[1:, 2] < math.sin(math.radians(40))] = 0.0
    assert out.wall((0.0, 1.0), canyon).sum() < out.wall((0.0, 1.0), half).sum()


# ------------------------------------------------------------------ energy
def _room(top=False, bottom=False, n=1):
    return energy.room_areas(np.full(n, top), np.full(n, bottom))


def test_heat_loss_with_no_sun_or_gains_matches_degree_hours():
    """By hand: no gains or sun, so heating is the skin's loss, UA x (20 C - outside), each hour."""
    a = _room()
    zero = np.zeros((1, 8760))
    r = energy.simulate(**a, window_sun_w=zero, opaque_sun_w=zero, env={"gains_w_m2": 0.0})
    e = energy.ENVELOPE
    ua = (
        e["u_wall"] * a["wall_m2"][0]
        + e["u_window"] * a["window_m2"][0]
        + 0.34 * e["air_changes"] * a["volume_m3"][0]
    )
    t = np.array([row["t"] for row in climate._rows()])
    by_hand = (ua * np.maximum(20.0 - t, 0.0)).sum() / 1000.0
    assert r["heating_kwh"][0] == pytest.approx(by_hand, rel=0.08)
    assert r["cooling_kwh"][0] < 0.05 * by_hand


def test_more_sun_means_less_heating_and_more_cooling():
    a = _room()
    zero, sun = np.zeros((1, 8760)), np.full((1, 8760), 60.0)
    dull = energy.simulate(**a, window_sun_w=zero, opaque_sun_w=zero)
    bright = energy.simulate(**a, window_sun_w=sun, opaque_sun_w=zero)
    assert bright["heating_kwh"][0] < dull["heating_kwh"][0]
    assert bright["cooling_kwh"][0] > dull["cooling_kwh"][0]
    assert bright["over_hours"][0] > dull["over_hours"][0]


def test_a_roof_costs_heat():
    zero = np.zeros((1, 8760))
    mid = energy.simulate(**_room(), window_sun_w=zero, opaque_sun_w=zero)
    top = energy.simulate(**_room(top=True), window_sun_w=zero, opaque_sun_w=zero)
    assert top["heating_kwh"][0] > mid["heating_kwh"][0]


def test_rooms_are_solved_independently():
    """The whole point of solving together is speed: it must not change any room's answer."""
    tops = np.array([False, True])
    a = energy.room_areas(tops, np.zeros(2, dtype=bool))
    both = energy.simulate(**a, window_sun_w=np.zeros((2, 8760)), opaque_sun_w=np.zeros((2, 8760)))
    one = energy.simulate(
        **_room(top=True), window_sun_w=np.zeros((1, 8760)), opaque_sun_w=np.zeros((1, 8760))
    )
    assert both["heating_kwh"][1] == pytest.approx(one["heating_kwh"][0])


def test_adaptive_limit_is_the_ashrae_line():
    # 20 C for a week: 0.31 x 20 + 17.8 + 3.5 = 27.5.
    assert energy.adaptive_limit(np.full(8760, 20.0))[100] == pytest.approx(27.5)
    # Below 10 C the standard does not apply, so there is no limit to break.
    assert np.isnan(energy.adaptive_limit(np.full(8760, -5.0))[100])


# ------------------------------------------------------------------ rooms on a massing
def test_room_walls_add_up_to_the_outside_walls():
    plan = box(0, 0, 30, 12)
    rooms = performance.place_rooms(option_of(mass("a", plan, floors=4)), target=500)
    # The perimeter 84 m times the 12 m height. The top storey's nominal height is the room's.
    assert sum(r["wall_m2"] for r in rooms) == pytest.approx(84 * 12, rel=0.02)
    assert {r["facing"] for r in rooms} == {"N", "E", "S", "W"}
    assert all(r["top"] == (r["storey"] == 4) for r in rooms)
    assert all(r["bottom"] == (r["storey"] == 1) for r in rooms)
    assert not any(r["soffit"] for r in rooms)


def test_rooms_face_outwards():
    plan = box(0, 0, 30, 12)
    for r in performance.place_rooms(option_of(mass("a", plan)), target=200):
        out = (r["x"] + r["nx"] * 2, r["y"] + r["ny"] * 2)
        assert not plan.contains(box(out[0], out[1], out[0] + 0.01, out[1] + 0.01))


def test_no_room_on_a_wall_where_two_masses_meet():
    a, b = box(0, 0, 20, 12), box(20, 0, 40, 12)
    rooms = performance.place_rooms(option_of(mass("a", a), mass("b", b)), target=400)
    assert not [r for r in rooms if abs(r["x"] - 20) < 0.01 and 0 < r["y"] < 12]


def test_a_setback_storey_puts_a_roof_on_the_room_below():
    low, high = box(0, 0, 30, 12), box(0, 0, 15, 12)
    rooms = performance.place_rooms(
        option_of(mass("a", low, floors=2), mass("b", high, floors=2, base=6.0)), target=400
    )
    second = [r for r in rooms if r["storey"] == 2]
    assert any(r["top"] for r in second if r["x"] > 16), "open to the sky beyond the setback"
    assert not any(r["top"] for r in second if r["x"] < 14), "another storey stands on these"


def test_neighbours_take_daylight_and_sun_from_the_study():
    plan = box(0, 0, 30, 12)
    opt = option_of(mass("a", plan))
    open_rooms = performance.analyse(opt, [])["rooms"]
    wall = (box(-100, -15, 130, -13), 40.0)
    shaded = performance.analyse(opt, [wall])["rooms"]
    pick = lambda rs: np.mean([r["sda"] for r in rs if r["facing"] == "S"])  # noqa: E731
    assert pick(shaded) < pick(open_rooms)
    heat = lambda rs: np.mean([r["heat"] for r in rs if r["facing"] == "S"])  # noqa: E731
    assert heat(shaded) > heat(open_rooms)


def test_unknown_neighbour_height_is_assumed_not_ignored():
    opt = option_of(mass("a", box(0, 0, 30, 12)))
    unknown = performance.analyse(opt, [(box(-100, -15, 130, -13), None)])["rooms"]
    none = performance.analyse(opt, [])["rooms"]
    pick = lambda rs: np.mean([r["sda"] for r in rs if r["facing"] == "S"])  # noqa: E731
    assert pick(unknown) < pick(none)


def test_massing_with_no_long_walls_says_so_and_does_not_fail():
    run = performance.run_performance(option_of(mass("a", box(0, 0, 2, 2))), [], "k")
    assert run.exec_state == "ok" and run.data["rooms"] == []
    assert [(m.key, m.value) for m in run.metrics] == [("walls_assessed", 0.0)]


# ------------------------------------------------------------------ review round 19
def test_a_lifted_slab_overhead_hides_the_sky():
    # A ray can go in through the underside and out above the roof without crossing a wall.
    slab = (box(-100, -100, 100, 100), 3.0, 6.0)
    m = daylight.sky_mask((0, 0, 1.5), (0, -1), [slab])
    v, _ = daylight.patch_vectors()
    alt = np.degrees(np.arcsin(v[:, 2]))
    assert m[(alt > 30) & (v[:, 1] < 0)].max() == 0.0


def test_no_outlook_means_no_light_and_no_sun():
    sky = np.load(daylight.SKY_PATH)["sky"][:, daylight.OCCUPIED_IDX]
    none = np.zeros(146)
    lux = daylight.annual_lux(daylight.table_for((0.0, -1.0)), none, sky, (0.0, -1.0))
    assert lux.max() == 0.0
    a = _room()
    win, op = daylight.window_sun(
        none[None, :],
        [(0.0, -1.0)],
        np.array([False]),
        daylight.load_solar_sky(),
        daylight.patch_vectors(),
        a,
    )
    assert win.max() == 0.0 and op.max() == 0.0


def test_a_party_wall_gets_no_room_and_says_so():
    plan = box(0, 0, 30, 12)
    neighbour = (box(30, -10, 50, 30), 40.0)  # flush against the east wall, taller than the mass
    r = performance.analyse(option_of(mass("a", plan)), [neighbour])
    assert not [x for x in r["rooms"] if x["facing"] == "E"]
    assert 0.5 < r["assessed_share"] < 1.0


def test_masses_of_different_floor_heights_keep_their_own_storeys():
    a, b = box(0, 0, 20, 12), box(40, 0, 60, 12)
    tall = mass("b", b, floors=3).model_copy(update={"height_m": 12.0})
    opt = option_of(mass("a", a, floors=3), tall)
    rooms = performance.place_rooms(opt, target=800)
    assert {r["z"] for r in rooms if r["x"] < 30} == {0.0, 3.0, 6.0}
    assert {r["z"] for r in rooms if r["x"] > 30} == {0.0, 4.0, 8.0}
    assert sum(r["wall_m2"] for r in rooms) == pytest.approx(64 * 9 + 64 * 12, rel=0.02)
    assert performance.outside_wall_m2(opt) == pytest.approx(64 * 9 + 64 * 12)


def test_a_gap_between_masses_is_open_air_not_a_shared_floor():
    plan = box(0, 0, 30, 12)
    low = mass("a", plan, floors=1)
    high = mass("b", plan, floors=1, base=9.0)
    rooms = performance.place_rooms(option_of(low, high), target=400)
    lower = [r for r in rooms if r["z"] < 1]
    upper = [r for r in rooms if r["z"] > 1]
    assert all(r["top"] for r in lower), "the gap is open air above the lower mass"
    assert all(r["soffit"] and not r["bottom"] for r in upper), "the upper floor is exposed"
    assert sum(r["wall_m2"] for r in rooms) == pytest.approx(84 * 3 * 2, rel=0.02)


def test_a_lifted_mass_is_not_on_the_ground_and_loses_heat_through_its_floor():
    rooms = performance.place_rooms(option_of(mass("a", box(0, 0, 30, 12), floors=1, base=6.0)))
    assert all(not r["bottom"] and r["soffit"] for r in rooms)
    zero = np.zeros((1, 8760))
    a = energy.room_areas(np.array([False]), np.array([False]), np.array([True]))
    open_below = energy.simulate(**a, window_sun_w=zero, opaque_sun_w=zero)
    closed = energy.simulate(**_room(), window_sun_w=zero, opaque_sun_w=zero)
    assert open_below["heating_kwh"][0] > closed["heating_kwh"][0]


def test_a_plan_too_narrow_for_the_room_is_not_assessed():
    r = performance.analyse(option_of(mass("a", box(0, 0, 30, 2))), [])
    assert r["rooms"] == [] and r["assessed_share"] == 0.0
    run = performance.run_performance(option_of(mass("a", box(0, 0, 30, 2))), [], "k")
    assert [m.key for m in run.metrics] == ["walls_assessed"]


def test_rooms_all_fit_inside_the_plan():
    plan = box(0, 0, 40, 40).difference(box(14, 14, 26, 26))  # a court, with inner walls
    rooms = performance.place_rooms(option_of(mass("a", plan)), target=300)
    assert any(14 <= r["x"] <= 26 and 14 <= r["y"] <= 26 for r in rooms), "inner walls have rooms"
    for r in rooms:
        depth = daylight.ROOM["wall_m"] + daylight.ROOM["depth_m"]
        back = (r["x"] - r["nx"] * depth, r["y"] - r["ny"] * depth)
        assert plan.buffer(0.01).contains(box(back[0], back[1], back[0] + 0.001, back[1] + 0.001))


def test_overheating_counts_only_when_the_standard_applies():
    a = _room()
    hot = np.full((1, 8760), 3000.0)
    r = energy.simulate(**a, window_sun_w=hot, opaque_sun_w=np.zeros((1, 8760)))
    t = np.array([row["t"] for row in climate._rows()])
    assert r["over_hours"][0] <= np.isfinite(energy.adaptive_limit(t)).sum() < 8760


def test_a_shaded_roof_takes_less_sun():
    tops = np.array([True])
    a = energy.room_areas(tops, np.array([False]))
    sky, vec = daylight.load_solar_sky(), daylight.patch_vectors()
    mask = np.ones((1, 146))
    _, open_roof = daylight.window_sun(mask, [(0.0, -1.0)], tops, sky, vec, a)
    _, shaded = daylight.window_sun(
        mask, [(0.0, -1.0)], tops, sky, vec, a, roof_masks=np.zeros((1, 146))
    )
    assert shaded.sum() < open_roof.sum()
    # And the mask for it sees what stands over the roof.
    scene = daylight.SkyScene([(box(-5, 5, 5, 15), 0.0, 40.0)])
    assert scene.mask_up((0, 0, 10)).min() < 0.5 and scene.mask_up((0, 0, 50)).min() == 1.0


def test_the_study_key_covers_weather_and_the_code_that_reads_it():
    assert "weather" in performance.room_and_sky()
    assert "climate.py" in codeprint.STUDY_CODE["performance"]


def test_a_stored_reference_run_goes_out_of_date_with_its_inputs(monkeypatch):
    before = performance.reference_fingerprint("energy")
    monkeypatch.setitem(energy.ENVELOPE, "u_window", 200.0)
    assert performance.reference_fingerprint("energy") != before


# ------------------------------------------------------------------ review round 20
def test_a_changed_file_on_disk_changes_the_study_key_while_the_app_runs(tmp_path, monkeypatch):
    weather = tmp_path / "w.epw"
    weather.write_text("one")
    monkeypatch.setattr(performance, "EPW", weather)
    before = performance.room_and_sky()["weather"]
    weather.write_text("other text")
    assert performance.room_and_sky()["weather"] != before
    fp = performance.reference_fingerprint("daylight")
    weather.write_text("a third text")
    assert performance.reference_fingerprint("daylight") != fp


def test_missing_stored_files_fail_the_study_not_the_app(tmp_path, monkeypatch):
    monkeypatch.setattr(performance, "SKY_PATH", tmp_path / "gone.npz")
    monkeypatch.setattr(daylight, "SKY_PATH", tmp_path / "gone.npz")
    assert performance.room_and_sky()["sky"] == "missing"
    pid = service.create_project("gone", candidates()[0].bbl).id
    a, _ = service.generate_option(pid, DesignParams(family="bars", floors=4))
    p = service.get(pid)
    run = p.runs[a.id]["performance"]
    assert run.exec_state == "error" and "gone.npz" in run.error
    assert p.runs[a.id]["metrics"].exec_state == "ok", "the rest of the tool still works"
    v = TestClient(app).get(f"/api/projects/{pid}/options/{a.id}").json()
    assert v["runs"]["performance"]["exec_state"] == "error" and not v.get("rooms")


def test_a_neighbouring_mass_ending_partway_up_a_storey():
    # Two storeys of 3 m beside a 4 m mass: the shared wall is covered up to 4 m, open above.
    tall = mass("a", box(0, 0, 20, 12), floors=2)
    low = mass("b", box(20, 0, 40, 12), floors=1).model_copy(update={"height_m": 4.0})
    opt = option_of(tall, low)
    tall_wall = (20 + 12 + 20) * 6 + 12 * 2  # three open sides, and the shared side above 4 m
    low_wall = (20 + 12 + 20) * 4
    assert performance.outside_wall_m2(opt) == pytest.approx(tall_wall + low_wall)


def test_a_storey_too_low_for_the_room_is_not_assessed():
    low = mass("a", box(0, 0, 20, 12), floors=1).model_copy(update={"height_m": 2.0})
    r = performance.analyse(option_of(low), [])
    assert r["rooms"] == [] and r["assessed_share"] == 0.0


def test_only_this_machines_pages_may_use_the_api():
    c = TestClient(app)
    bad = {"Origin": "https://untrusted.example"}
    assert c.get("/api/health", headers=bad).status_code == 403
    assert c.post("/api/projects", json={"site_bbl": "x"}, headers=bad).status_code == 403
    refused = c.options("/api/health", headers={**bad, "Access-Control-Request-Method": "GET"})
    assert refused.status_code >= 400 and "access-control-allow-origin" not in refused.headers
    good = c.get("/api/health", headers={"Origin": "http://127.0.0.1:5173"})
    assert good.status_code == 200
    assert good.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"
    lookalike = {"Origin": "http://127.0.0.1.evil.example"}
    assert c.get("/api/health", headers=lookalike).status_code == 403
    assert c.get("/api/health", headers={"Host": "evil.example"}).status_code == 400
    assert c.get("/api/health").status_code == 200, "a script or Rhino sends no origin"


def test_the_same_height_is_assumed_for_unknown_neighbours_everywhere():
    bbl = candidates()[0].bbl
    assert service.local_context(bbl)["unknown_height_m"] == performance.UNKNOWN_HEIGHT_M
    pid = service.create_project("h", bbl).id
    a, _ = service.generate_option(pid, DesignParams(family="bars", floors=4))
    assert service.rhino_payload(pid, a.id)["unknown_height_m"] == performance.UNKNOWN_HEIGHT_M


# ------------------------------------------------------------------ the study graph
@pytest.fixture
def pid():
    return service.create_project("perf", candidates()[0].bbl).id


def test_edit_defers_the_study_then_it_arrives_and_reads_current(pid):
    a, _ = service.generate_option(pid, DesignParams(family="bars", floors=4), defer=True)
    p = service.get(pid)
    assert "performance" not in p.runs[a.id]
    assert service.freshness(pid)[a.id]["performance"] == "missing"
    service.ensure_studies(pid, a.id)
    run = service.get(pid).runs[a.id]["performance"]
    assert run.exec_state == "ok" and run.data["rooms"]
    assert service.freshness(pid)[a.id]["performance"] == "current"
    assert {m.key for m in run.metrics} >= {"daylit_rooms", "heating", "cooling", "overheating"}


def test_a_brief_change_leaves_the_study_current(pid):
    a, _ = service.generate_option(pid, DesignParams(family="bars", floors=4))
    b = service.get(pid).brief.model_copy(deep=True)
    b.avg_unit_gia_m2.value = 90.0
    info = service.update_brief(pid, b)
    assert "performance" not in next(i for i in info if i.option_id == a.id).rerun


def test_view_hands_the_rooms_to_the_page(pid):
    a, _ = service.generate_option(pid, DesignParams(family="bars", floors=4))
    v = TestClient(app).get(f"/api/projects/{pid}/options/{a.id}").json()
    assert v["rooms"] and {"sda", "heat", "cool", "over", "facing"} <= set(v["rooms"][0])
    assert "data" not in v["runs"]["performance"]


# ------------------------------------------------------------------ climate diagrams
def test_chart_data_adds_up():
    c = climate.charts(40.66, -73.87)
    for season in ("year", "summer", "winter"):
        w = c["wind"][season]
        assert sum(map(sum, w["sectors"])) + w["calm"] == w["hours"]
    assert c["wind"]["year"]["hours"] == 8760
    assert all(len(v) == 8760 for v in c["year"].values())
    assert 4000 < len(c["sun_hours"]) < 4800, "about half the hours of the year have sun"
    assert all(h[1] >= 0 for h in c["sun_hours"])  # rounded to a tenth of a degree


def test_sun_path_noon_heights_by_hand():
    # Noon altitude is 90 - latitude + declination: about 72.8 degrees on 21 June, 26 on 21 Dec.
    lat = 40.66
    c = climate.charts(lat, -73.87)
    top = {a["month"]: max(p[1] for p in a["points"]) for a in c["arcs"]}
    assert top["Jun"] == pytest.approx(90 - lat + 23.44, abs=0.2)
    assert top["Dec"] == pytest.approx(90 - lat - 23.44, abs=0.2)
    assert top["Mar"] == pytest.approx(90 - lat, abs=1.0)


def test_humidity_ratio_by_hand():
    # Standard psychrometric table: 25 C, 50% at sea level is about 9.9 g of water per kg of air.
    assert climate._humidity_ratio(25.0, 50.0, 101325.0) * 1000 == pytest.approx(9.9, abs=0.15)


def test_comfort_data_is_stored_for_every_hour():
    c = climate.charts(40.66, -73.87)
    u = np.array(c["year"]["utci_shade_c"])
    t = np.array(c["year"]["temperature_c"])
    assert u.min() < -20 and 28 < u.max() < 46
    # UTCI follows air temperature; wind and humidity move it around that.
    assert np.corrcoef(u, t)[0, 1] > 0.9
    z = c["psychro"]["zones"]
    assert len(z["summer"]["polygon"]) == len(z["winter"]["polygon"]) == 18


def test_chart_endpoint_uses_the_lots_own_place():
    bbl = candidates()[0].bbl
    r = TestClient(app).get(f"/api/climate/charts?bbl={bbl}").json()
    assert r["lat"] == pytest.approx(40.66, abs=0.05) and "JFK" not in r["station"].split("(")[1]
    assert r["arcs"][5]["month"] == "Jun"
