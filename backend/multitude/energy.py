"""Heating, cooling and summer overheating for the assumed rooms, hour by hour, in milliseconds.

Method: the five-resistance, one-capacitance room model of ISO 13790 (annex C), the simple hourly
method, solved for every room at once. It is what makes hundreds of rooms affordable. Its results
are checked against EnergyPlus on the same rooms by scripts/energy_bench.py.

Sun on a window comes from the sky mask (daylight.py), so neighbours and the building's own wings
shade it. The weather is the same typical-year file as the climate study.

What it is not: an energy model of the building. Rooms are perimeter rooms with party walls that
lose no heat, one wall to the outside, plus a roof on the top floor and ground on the lowest.
Systems, fuel and carbon are not modelled: the answer is the heat to add or remove, not the bills.
"""

from __future__ import annotations

import numpy as np

from .climate import _rows
from .daylight import ROOM

ADAPTER_VERSION = "energy/0.4.0"  # 0.4: EN 16798-1 adaptive limit too

# Declared values, in line with IECC 2021 climate zone 4A. This is not a code check.
ENVELOPE = {
    "u_wall": 0.36,
    "u_roof": 0.18,
    "u_ground": 0.30,
    "u_window": 2.0,
    "g_window": 0.38,
    "frame_factor": 0.8,  # share of the window opening that is glass, for sun
    "incidence_factor": 0.85,  # glass lets through less sun at low angles than the rated value
    "solar_absorb": 0.6,
    "surface_resist": 0.04,
    "air_changes": 0.5,  # per hour, infiltration and ventilation with no heat recovery
    "vent_air_changes": 4.0,  # opened windows, free-running only
    "gains_w_m2": 5.0,  # people, appliances and lights, averaged through the day
    "heat_c": 20.0,
    "cool_c": 26.0,
    "capacity_j_m2k": 165000.0,  # ISO 13790 "medium"
    "mass_area_factor": 2.5,  # active mass area per floor area, ISO 13790 "medium"
    "ground_c_offset": 0.0,
}


def _weather() -> tuple[np.ndarray, np.ndarray]:
    rows = _rows()
    return np.array([r["t"] for r in rows]), np.array([r["ghi"] for r in rows])


def adaptive_limit(out_c: np.ndarray) -> np.ndarray:
    """ASHRAE 55 adaptive model, 80% acceptability: the upper limit of comfortable indoor heat
    from the running mean of outdoor temperature over the previous 7 days. The standard applies
    only when that mean is from 10 to 33.5 C; outside it the limit is not a number, and no hour
    counts against it."""
    daily = out_c.reshape(-1, 24).mean(axis=1)
    run = np.empty_like(daily)
    for i in range(len(daily)):
        idx = [(i - k) % len(daily) for k in range(1, 8)]
        run[i] = daily[idx].mean()
    run = np.where((run >= 10.0) & (run <= 33.5), run, np.nan)
    return np.repeat(0.31 * run + 17.8 + 3.5, 24)


def adaptive_limit_en(out_c: np.ndarray) -> np.ndarray:
    """EN 16798-1 (ISO 17772-1) adaptive model, Category II (normal expectation, new buildings):
    comfort temperature 0.33 x running mean + 18.8, upper limit 3 K above it. The running mean
    weighs each earlier day by 0.8 times the day after it (alpha 0.8). It applies when the running
    mean is from 10 to 30 C; outside that, as for ASHRAE 55, no hour counts against it."""
    daily = out_c.reshape(-1, 24).mean(axis=1)
    run = np.empty_like(daily)
    r = float(daily[-7:].mean())  # start from the end of the year, as the year repeats
    for i in range(len(daily)):
        prev = daily[i - 1]
        r = 0.2 * prev + 0.8 * r
        run[i] = r
    run = np.where((run >= 10.0) & (run <= 30.0), run, np.nan)
    return np.repeat(0.33 * run + 18.8 + 3.0, 24)


def simulate(
    wall_m2: np.ndarray,
    window_m2: np.ndarray,
    roof_m2: np.ndarray,
    ground_m2: np.ndarray,
    floor_m2: np.ndarray,
    volume_m3: np.ndarray,
    window_sun_w: np.ndarray,
    opaque_sun_w: np.ndarray,
    env: dict | None = None,
    exposed_floor_m2: np.ndarray | None = None,
) -> dict:
    """Every argument is per room; the two sun arrays are rooms x 8760 in watts.

    Returns per-room heating and cooling (kWh a year) and free-running hours when the operative
    temperature is over the adaptive limit (windows opened when that helps). A floor open to the air
    below, under a lifted mass, loses heat like a roof but takes no sun.

    The method's equations are linear, so everything that does not depend on the previous hour is
    worked out once, for the whole year, and the hourly loop only does a handful of array sums.
    """
    e = {**ENVELOPE, **(env or {})}
    out_c, _ = _weather()
    h_w = e["u_window"] * window_m2
    exposed = np.zeros_like(wall_m2) if exposed_floor_m2 is None else exposed_floor_m2
    h_op = e["u_wall"] * wall_m2 + e["u_roof"] * (roof_m2 + exposed)
    # Ground loss is against the year's mean air temperature, so it does not swing with the hour.
    h_g = e["u_ground"] * ground_m2
    t_ground = float(out_c.mean()) + e["ground_c_offset"]
    a_t = 4.5 * floor_m2
    a_m = e["mass_area_factor"] * floor_m2
    h_is = 3.45 * a_t
    h_ms = 9.1 * a_m
    h_em = 1.0 / (1.0 / np.maximum(h_op + h_g, 1e-6) - 1.0 / h_ms)
    c_m = e["capacity_j_m2k"] * floor_m2 / 3600.0  # watt hours per kelvin
    gains = e["gains_w_m2"] * floor_m2
    # The ground share of the opaque path sees a different outside temperature; a blend keeps the
    # single node of the method.
    ground_share = h_g / np.maximum(h_op + h_g, 1e-6)
    t_e = (
        out_c[None, :] * (1 - ground_share)[:, None]
        + (t_ground * ground_share)[:, None]
        + opaque_sun_w / np.maximum(h_op + h_g, 1e-6)[:, None]
    )
    phi_rest = 0.5 * gains[:, None] + window_sun_w
    phi_m = (a_m / a_t)[:, None] * phi_rest
    phi_st = (1.0 - a_m / a_t - h_w / (9.1 * a_t))[:, None] * phi_rest
    phi_ia = 0.5 * gains[:, None]

    def coeffs(air_changes: float):
        """The hour's update as a set of numbers: A, B, X, Y and how far added heat moves them."""
        h_ve = 0.34 * air_changes * volume_m3
        h1 = 1.0 / (1.0 / h_ve + 1.0 / h_is)
        h2 = h1 + h_w
        h3 = 1.0 / (1.0 / h2 + 1.0 / h_ms)
        den = c_m + 0.5 * (h3 + h_em)
        a = (c_m - 0.5 * (h3 + h_em)) / den
        w = h_ms + h_w + h1
        p = (
            phi_m
            + h_em[:, None] * t_e
            + (h3 / h2)[:, None]
            * (phi_st + h_w[:, None] * out_c + h1[:, None] * (phi_ia / h_ve[:, None] + out_c))
        ) / den[:, None]
        x = h_is * h_ms / ((h_is + h_ve) * w)
        y = (
            (h_is / w)[:, None]
            * (phi_st + h_w[:, None] * out_c + h1[:, None] * (out_c + phi_ia / h_ve[:, None]))
            + h_ve[:, None] * out_c
            + phi_ia
        ) / (h_is + h_ve)[:, None]
        dp = h3 * h1 / (h_ve * h2) / den  # per watt added to the air
        k = x * 0.5 * dp + (h_is * h1 / (h_ve * w) + 1.0) / (h_is + h_ve)
        # The surface node, for operative temperature (ISO 13790 C.12: 0.3 air + 0.7 surface).
        s_m = h_ms / w
        s_u = (phi_st + h_w[:, None] * out_c + h1[:, None] * (out_c + phi_ia / h_ve[:, None])) / w[
            :, None
        ]
        return a, p.T, x, y.T, dp, k, s_m, s_u.T

    a_b, p_b, x_b, y_b, dp_b, k_b, sm_b, su_b = coeffs(e["air_changes"])
    a_o, p_o, x_o, y_o, _, _, sm_o, su_o = coeffs(e["vent_air_changes"])
    limit = adaptive_limit(out_c)
    limit_en = adaptive_limit_en(out_c)
    n = len(wall_m2)
    heat_wh, cool_wh, over, over_en = np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n)
    tm_c, tm_f = np.full(n, 20.0), np.full(n, 20.0)
    heat_c, cool_c = e["heat_c"], e["cool_c"]
    warm_up = list(range(8760 - 30 * 24, 8760))  # December, to bring the mass to its yearly cycle
    for i, t in enumerate(warm_up + list(range(8760))):
        counted = i >= len(warm_up)
        # Conditioned room: the heat needed to reach the setpoint is linear in heat added.
        tn = a_b * tm_c + p_b[t]
        ta = x_b * 0.5 * (tm_c + tn) + y_b[t]
        q = np.where(
            ta < heat_c, (heat_c - ta) / k_b, np.where(ta > cool_c, (cool_c - ta) / k_b, 0.0)
        )
        tm_c = tn + dp_b * q
        if counted:
            heat_wh += np.maximum(q, 0.0)
            cool_wh += np.maximum(-q, 0.0)
        # Free-running room: windows open when the room is warm and the air outside is cooler.
        tn = a_b * tm_f + p_b[t]
        mean = 0.5 * (tm_f + tn)
        ta = x_b * mean + y_b[t]
        ts = sm_b * mean + su_b[t]
        opening = (ta > 24.0) & (out_c[t] < ta)
        if opening.any():
            tn2 = a_o * tm_f + p_o[t]
            mean2 = 0.5 * (tm_f + tn2)
            ta = np.where(opening, x_o * mean2 + y_o[t], ta)
            ts = np.where(opening, sm_o * mean2 + su_o[t], ts)
            tn = np.where(opening, tn2, tn)
        tm_f = tn
        if counted:
            op = 0.3 * ta + 0.7 * ts
            over += op > limit[t]
            over_en += op > limit_en[t]
    return {"heating_kwh": heat_wh / 1000.0, "cooling_kwh": cool_wh / 1000.0, "over_hours": over,
            "over_hours_en": over_en}


def room_areas(
    top: np.ndarray,
    bottom: np.ndarray,
    soffit: np.ndarray | None = None,
    window_m2: np.ndarray | None = None,
) -> dict:
    """Areas of the assumed room for each room, given whether it has a roof, whether it is on the
    ground, whether its floor is open to the air, and its glass (windows.py; the old assumed window
    if not given). The outside wall is the room's width times its height, less the glass."""
    w, d, h = ROOM["width_m"], ROOM["depth_m"], ROOM["height_m"]
    n = len(top)
    if window_m2 is None:
        window_m2 = np.full(n, (ROOM["head_m"] - ROOM["sill_m"]) * ROOM["window_w_m"])
    win = np.minimum(np.asarray(window_m2, dtype=float), w * h)
    floor = np.full(n, w * d)
    return {
        "wall_m2": w * h - win,
        "window_m2": win,
        "roof_m2": np.where(top, w * d, 0.0),
        "ground_m2": np.where(bottom, w * d, 0.0),
        "exposed_floor_m2": np.zeros(n) if soffit is None else np.where(soffit, w * d, 0.0),
        "floor_m2": floor,
        "volume_m3": floor * h,
    }
