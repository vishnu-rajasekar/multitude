"""The performance study: annual daylight, heating, cooling and overheating for one option.

A massing has no rooms yet, so the study places the same assumed room behind the walls of the
massing, across every facing and storey, and answers for those rooms. Sky masks (daylight.py) link
the two halves: what a window can see sets both its daylight and its sun.

Checked against the slow engines by scripts/daylight_bench.py and scripts/energy_bench.py.
"""

from __future__ import annotations

import hashlib
import math
import time

import numpy as np
import shapely
from shapely.geometry.polygon import orient

from .contracts import DesignOption, Metric, StudyRun
from .daylight import ADAPTER_VERSION as DAYLIGHT_VERSION
from .daylight import (
    LUX,
    OCCUPIED_IDX,
    ROOM,
    ROOM_TABLE_PATH,
    SKY_PATH,
    SOLAR_SKY_PATH,
    TIME_SHARE,
    SkyScene,
    annual_lux,
    load_solar_sky,
    patch_vectors,
    sda,
    table_for,
    window_sun,
)
from .energy import ADAPTER_VERSION as ENERGY_VERSION
from .energy import ENVELOPE, room_areas, simulate
from .geometry import facing_of, polygons, to_polygon

ADAPTER_VERSION = f"performance/0.1.0+{DAYLIGHT_VERSION}+{ENERGY_VERSION}"
TARGET_ROOMS = 180
ROOM_OK = 0.55  # IES LM-83: at least 55% of a space reaching the target is "nominally acceptable"
UNKNOWN_HEIGHT_M = 12.0
FACINGS = ("N", "E", "S", "W")


def _file_sha(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# The room, envelope, sky and room table are inputs too: changing them must make old results stale.
ROOM_AND_SKY = {
    "room": ROOM,
    "envelope": ENVELOPE,
    "target_rooms": TARGET_ROOMS,
    "sky": _file_sha(SKY_PATH),
    "solar_sky": _file_sha(SOLAR_SKY_PATH),
    "room_table": _file_sha(ROOM_TABLE_PATH),
}

_sky: np.ndarray | None = None
_solar: np.ndarray | None = None
_vec = None


def _skies():
    global _sky, _solar, _vec
    if _sky is None:
        _sky = np.load(SKY_PATH)["sky"][:, OCCUPIED_IDX]
        _solar = load_solar_sky()
        _vec = patch_vectors()
    return _sky, _solar, _vec


def place_rooms(option: DesignOption, target: int | None = None) -> list[dict]:
    """Rooms behind the outside walls at each storey. Walls where masses meet are not outside walls,
    because each storey's plan is the union of what stands at that height. Each room stands for the
    length of wall and the storeys around it, so sparse sampling still adds up to the whole."""
    masses = [
        (to_polygon(m.footprint), m.base_m, m.base_m + m.height_m, m.floors) for m in option.masses
    ]
    levels = sorted(
        {round(b + i * (t - b) / max(1, f), 3) for _, b, t, f in masses for i in range(max(1, f))}
    )
    if not levels:
        return []
    per_level = []
    total = 0.0
    for z in levels:
        mid = z + 1.2
        here = [m for m in masses if m[1] <= mid < m[2]]
        if not here:
            per_level.append((z, []))
            continue
        union = shapely.union_all([m[0] for m in here])
        walls = []
        for poly in polygons(union):
            p = orient(poly, 1.0)
            for ring in (p.exterior, *p.interiors):
                c = list(ring.coords)
                for a, b in zip(c[:-1], c[1:], strict=True):
                    L = math.dist(a, b)
                    if L >= ROOM["width_m"]:
                        walls.append((a, b, L))
                        total += L
        per_level.append((z, walls))
    if total <= 0:
        return []
    spacing = max(ROOM["width_m"], total / (target or TARGET_ROOMS))
    rooms: list[dict] = []
    for idx, (z, walls) in enumerate(per_level):
        # Above this storey at this spot is open sky if nothing stands one storey up there.
        next_z = per_level[idx + 1][0] if idx + 1 < len(per_level) else None
        above = None
        if next_z is not None:
            here = [m[0] for m in masses if m[1] <= next_z + 1.2 < m[2]]
            above = shapely.union_all(here) if here else None
        below_z = per_level[idx - 1][0] if idx else None
        below = None
        if below_z is not None:
            here = [m[0] for m in masses if m[1] <= below_z + 1.2 < m[2]]
            below = shapely.union_all(here) if here else None
        height = (next_z - z) if next_z is not None else ROOM["height_m"] + 0.3
        for a, b, L in walls:
            n = max(1, round(L / spacing))
            dx, dy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
            nx, ny = dy, -dx
            for k in range(n):
                s = (k + 0.5) * L / n
                # A point at the middle of the room, to ask what is above and below it.
                cx = a[0] + dx * s - nx * (ROOM["depth_m"] / 2)
                cy = a[1] + dy * s - ny * (ROOM["depth_m"] / 2)
                pt = shapely.Point(cx, cy)
                rooms.append(
                    {
                        "x": a[0] + dx * s,
                        "y": a[1] + dy * s,
                        "z": z,
                        "nx": nx,
                        "ny": ny,
                        "dx": dx,
                        "dy": dy,
                        "storey": idx + 1,
                        "facing": facing_of(b[0] - a[0], b[1] - a[1]),
                        "wall_m2": (L / n) * height,
                        "top": above is None or not above.contains(pt),
                        "bottom": z < 0.5 or below is None or not below.contains(pt),
                    }
                )
    return rooms


def _weighted(
    values: np.ndarray, weights: np.ndarray, mask: np.ndarray | None = None
) -> float | None:
    if mask is not None:
        values, weights = values[mask], weights[mask]
    return float((values * weights).sum() / weights.sum()) if len(values) else None


def analyse(option: DesignOption, context: list) -> dict:
    """Numbers for every room. `context` is (plan, height or None) as in the other studies."""
    sky, solar, vec = _skies()
    rooms = place_rooms(option)
    if not rooms:
        return {"rooms": []}
    solids = [(p, 0.0, h if h is not None else UNKNOWN_HEIGHT_M) for p, h in context]
    solids += [(to_polygon(m.footprint), m.base_m, m.base_m + m.height_m) for m in option.masses]
    scene = SkyScene(solids)
    mid_window = (ROOM["sill_m"] + ROOM["head_m"]) / 2
    masks = np.zeros((len(rooms), 146))
    sdas = np.zeros(len(rooms))
    for i, r in enumerate(rooms):
        at = (r["x"] + r["nx"] * 0.1, r["y"] + r["ny"] * 0.1, r["z"] + mid_window)
        n = (r["nx"], r["ny"])
        masks[i] = scene.mask(at, n)
        sdas[i] = sda(annual_lux(table_for(n), masks[i], sky))
    tops = np.array([r["top"] for r in rooms])
    bottoms = np.array([r["bottom"] for r in rooms])
    areas = room_areas(tops, bottoms)
    win, opaque = window_sun(masks, [(r["nx"], r["ny"]) for r in rooms], tops, solar, vec, areas)
    res = simulate(**areas, window_sun_w=win, opaque_sun_w=opaque)
    floor = areas["floor_m2"]
    for i, r in enumerate(rooms):
        for k in ("x", "y", "z", "wall_m2"):
            r[k] = round(r[k], 2)
        for k in ("nx", "ny", "dx", "dy"):
            r[k] = round(r[k], 3)
        r["sda"] = round(float(sdas[i]), 3)
        r["sky"] = round(float(masks[i][1:].mean()), 3)
        r["heat"] = round(float(res["heating_kwh"][i] / floor[i]), 1)
        r["cool"] = round(float(res["cooling_kwh"][i] / floor[i]), 1)
        r["over"] = int(res["over_hours"][i])
    return {"rooms": rooms}


def run_performance(option: DesignOption, context: list, input_hash: str) -> StudyRun:
    t0 = time.perf_counter()
    rooms = analyse(option, context)["rooms"]
    metrics: list[Metric] = []

    def add(key, label, value, unit, note=""):
        metrics.append(
            Metric(key=key, label=label, value=value, unit=unit, kind="calculated", note=note)
        )

    if rooms:
        w = np.array([r["wall_m2"] for r in rooms])
        sd = np.array([r["sda"] for r in rooms])
        heat = np.array([r["heat"] for r in rooms])
        cool = np.array([r["cool"] for r in rooms])
        over = np.array([r["over"] for r in rooms], dtype=float)
        face = np.array([r["facing"] for r in rooms])
        add(
            "daylit_rooms",
            "Rooms with enough daylight",
            _weighted((sd >= ROOM_OK).astype(float), w),
            "share",
            "Share of the assumed rooms where at least 55% of the floor reaches 300 lux "
            "for half of 8:00 to 18:00.",
        )
        add(
            "daylight_sda",
            "Average daylit floor",
            _weighted(sd, w),
            "share",
            "Spatial daylight autonomy of the assumed room, averaged. No blinds.",
        )
        add("heating", "Heating", _weighted(heat, w), "kWh/m2", "Heat to add, per m² of room.")
        add("cooling", "Cooling", _weighted(cool, w), "kWh/m2", "Heat to remove, per m² of room.")
        add(
            "overheating",
            "Overheating, no cooling",
            _weighted(over, w),
            "h",
            "Hours a year above the ASHRAE 55 adaptive limit with windows opened when it helps.",
        )
        add(
            "overheated_rooms",
            "Rooms over 200 h",
            _weighted((over > 200).astype(float), w),
            "share",
            "A screen of 200 h a year, about 2.3% of the year; not a standard's limit.",
        )
        for f in FACINGS:
            m = face == f
            add(f"daylit_{f}", f"Daylight {f}", _weighted(sd, w, m), "share")
            add(f"heating_{f}", f"Heating {f}", _weighted(heat, w, m), "kWh/m2")
            add(f"cooling_{f}", f"Cooling {f}", _weighted(cool, w, m), "kWh/m2")
            add(f"over_{f}", f"Overheating {f}", _weighted(over, w, m), "h")
    assumptions = [
        f"One assumed room {ROOM['width_m']} x {ROOM['depth_m']} x {ROOM['height_m']} m, window "
        f"{ROOM['window_w_m']} x {ROOM['head_m'] - ROOM['sill_m']:.2f} m, glass transmittance 0.6, "
        f"surfaces {ROOM['floor_reflect']}/{ROOM['wall_reflect']}/{ROOM['ceiling_reflect']} "
        "(floor, walls, ceiling). Your real rooms and windows will differ.",
        f"Daylight target {LUX:.0f} lux for {TIME_SHARE:.0%} of 8:00 to 18:00, after LM-83, but "
        "without its blinds: not a compliance result.",
        f"Energy: wall U {ENVELOPE['u_wall']}, roof U {ENVELOPE['u_roof']}, window U "
        f"{ENVELOPE['u_window']}, g {ENVELOPE['g_window']}, {ENVELOPE['air_changes']} air changes "
        f"an hour, {ENVELOPE['gains_w_m2']} W/m² gains, kept between {ENVELOPE['heat_c']:.0f} and "
        f"{ENVELOPE['cool_c']:.0f} °C. In line with IECC 2021 zone 4A; not a code check.",
        "Rooms next to the walls only, with party walls that lose no heat; no corridors, systems "
        "or fuel.",
        f"Neighbours with no known height are taken as {UNKNOWN_HEIGHT_M:.0f} m.",
    ]
    return StudyRun(
        study="performance",
        adapter_version=ADAPTER_VERSION,
        option_id=option.id,
        input_hash=input_hash,
        exec_state="ok",
        runtime_ms=(time.perf_counter() - t0) * 1000,
        metrics=metrics,
        assumptions=assumptions,
        data={"rooms": rooms},
    )
