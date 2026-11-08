"""The performance study: annual daylight, heating, cooling and overheating for one option.

A massing has no rooms yet, so the study places the same assumed room behind the walls of the
massing, across every facing and storey, and answers for those rooms. Sky masks (daylight.py) link
the two halves: what a window can see sets both its daylight and its sun.

Checked against the slow engines by scripts/daylight_bench.py and scripts/energy_bench.py.
"""

from __future__ import annotations

import hashlib
import json
import time

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon
from shapely.geometry.polygon import orient

from . import codeprint
from .climate import EPW
from .climate import summary as climate_summary
from .contracts import DesignOption, Envelope, Glazing, Metric, StudyRun
from .daylight import ADAPTER_VERSION as DAYLIGHT_VERSION
from .daylight import (
    EN_LEVELS,
    LUX,
    ROOM,
    SKY_PATH,
    SOLAR_SKY_PATH,
    TIME_SHARE,
    Outside,
    SkyScene,
    annual_lux,
    en17037,
    file_sha,
    ground_for,
    load_solar_sky,
    load_union_sky,
    patch_vectors,
    point_shares,
    sda_of,
    table_for,
    tables_path,
    window_sun,
)
from .en17037 import (
    ENVIEW_VERSION,
    SUN_LEVELS,
    eye_table,
    eye_tables_path,
    glare,
    sun_directions,
    sun_hours,
    view_out,
)
from .en17037 import level_of as _level_of
from .energy import ADAPTER_VERSION as ENERGY_VERSION
from .energy import ENVELOPE, room_areas, simulate
from .envelope import ENVELOPE_VERSION, FRAMES, GLASSES, SYSTEMS, facade
from .geometry import facing_of, polygons, to_polygon
from .windows import (
    LABELS,
    LAYOUTS,
    MAX_WWR,
    MIN_WWR,
    STOREY_M,
    centre_height,
    glass_m2,
    windows,
)

# 0.9: EN 17037 view out, sunlight and glare per room
ADAPTER_VERSION = f"performance/0.9.0+{DAYLIGHT_VERSION}+{ENERGY_VERSION}+{ENVELOPE_VERSION}+{ENVIEW_VERSION}"  # noqa: E501
# 0.4: rooms side by side along every wall (up to this many), each with its floor's values, so the
# floor view shows the whole perimeter; above it, rooms are spaced out and stand for their share.
TARGET_ROOMS = 1200
ROOM_OK = 0.55  # IES LM-83: at least 55% of a space reaching the target is "nominally acceptable"
UNKNOWN_HEIGHT_M = 12.0
TABLE_VT = 0.6  # light transmittance of the glass the room tables were traced through (ROOM)
ROW_DEPTHS = np.arange(ROOM["grid_m"] / 2, ROOM["depth_m"], ROOM["grid_m"])  # as room_sensors
FACINGS = ("N", "E", "S", "W")


def room_and_sky() -> dict:
    """The room, envelope, weather, sky and room table are inputs too: changing any of them, even a
    file on disk while the app runs, must make old results stale."""
    return {
        "room": ROOM,
        "envelope": ENVELOPE,
        "target_rooms": TARGET_ROOMS,
        "weather": file_sha(EPW),
        "sky": file_sha(SKY_PATH),
        "solar_sky": file_sha(SOLAR_SKY_PATH),
        "room_tables": {k: file_sha(tables_path(k)) for k in LAYOUTS},
        "eye_tables": {k: file_sha(eye_tables_path(k)) for k in LAYOUTS},
    }


def reference_fingerprint(kind: str) -> str:
    """What a stored reference run was made with: every input and the method's code. An eval
    compares this with the stored run, so a change to any of them means a new comparison."""
    parts = {k: v for k, v in room_and_sky().items() if k != "target_rooms"}
    files = ["daylight.py"] if kind == "daylight" else ["daylight.py", "energy.py", "climate.py"]
    parts.pop("eye_tables")  # glare only: the stored comparisons do not read them
    if kind == "daylight":
        parts.pop("envelope")
    code = [codeprint.of_file(f) for f in files]
    return hashlib.sha256(json.dumps([parts, code], sort_keys=True).encode()).hexdigest()[:16]


def _storey_walls(option: DesignOption) -> list[dict]:
    """Each mass, storey by storey: the lengths of its walls that face outside. A wall is outside
    where no other mass stands against it. A neighbouring mass can end partway up a storey, so a
    storey is cut into bands there and each band is judged by itself. `window` marks the band that
    holds the storey's windows, the only one that gets rooms; the others still count as wall."""
    masses = [
        (to_polygon(m.footprint), m.base_m, m.base_m + m.height_m, max(1, m.floors))
        for m in option.masses
    ]
    mid_window = (ROOM["sill_m"] + ROOM["head_m"]) / 2
    out = []
    for mi, (plan, bottom, top, floors) in enumerate(masses):
        h = (top - bottom) / floors
        for i in range(floors):
            z = bottom + i * h
            cuts = {z, z + h}
            for j, m in enumerate(masses):
                # Only a mass that actually touches this one can cover part of its wall.
                if j != mi and plan.distance(m[0]) < 1e-6:
                    cuts |= {v for v in (m[1], m[2]) if z + 1e-6 < v < z + h - 1e-6}
            cuts = sorted(cuts)
            at_window = z + min(mid_window, h / 2)
            for lo, hi in zip(cuts[:-1], cuts[1:], strict=True):
                mid = (lo + hi) / 2
                others = [m[0] for j, m in enumerate(masses) if j != mi and m[1] <= mid < m[2]]
                other = shapely.union_all(others) if others else None
                cut = other.buffer(1e-6) if other is not None else None
                walls = []
                for poly in polygons(plan):
                    p = orient(poly, 1.0)
                    for ring in (p.exterior, *p.interiors):
                        c = list(ring.coords)
                        for a, b in zip(c[:-1], c[1:], strict=True):
                            edge = LineString([a, b])
                            pieces = [edge] if cut is None else _lines(edge.difference(cut))
                            for piece in pieces:
                                pa, pb = piece.coords[0], piece.coords[-1]
                                # Keep the edge's direction: it decides which way is outside.
                                along = (pb[0] - pa[0]) * (b[0] - a[0])
                                along += (pb[1] - pa[1]) * (b[1] - a[1])
                                if along < 0:
                                    pa, pb = pb, pa
                                walls.append((pa, pb, piece.length))
                out.append(
                    {
                        "z": z,
                        "h": h,
                        "band": hi - lo,
                        "window": lo <= at_window < hi,
                        "walls": walls,
                        "standing": shapely.union_all([plan, *others]),
                    }
                )
    return out


def _lines(geom) -> list:
    if geom.is_empty:
        return []
    return list(geom.geoms) if hasattr(geom, "geoms") else [geom]


def _has_solid(masses: list, x: float, y: float, z: float) -> bool:
    """Is a mass standing at this height over this point?"""
    pt = shapely.Point(x, y)
    return any(m[1] <= z < m[2] and m[0].contains(pt) for m in masses)


def place_rooms(option: DesignOption, target: int | None = None) -> list[dict]:
    """Rooms behind the outside walls, where the assumed room fits. Each room stands for its share
    of the wall, so sparse sampling still adds up. A wall too short, a plan too narrow or a storey
    too low for the room gets none: `assessed_share` says how much of the wall that leaves."""
    storeys = [s for s in _storey_walls(option) if s["window"] and s["h"] >= ROOM["height_m"]]
    total = sum(L for s in storeys for *_, L in s["walls"] if L >= ROOM["width_m"])
    if total <= 0:
        return []
    masses = [(to_polygon(m.footprint), m.base_m, m.base_m + m.height_m) for m in option.masses]
    levels = {z: i + 1 for i, z in enumerate(sorted({round(s["z"], 1) for s in storeys}))}
    spacing = max(ROOM["width_m"], total / (target or TARGET_ROOMS))
    w, q = ROOM["width_m"], ROOM["wall_m"] + ROOM["depth_m"]
    rooms: list[dict] = []
    for st in storeys:
        z, h = st["z"], st["h"]
        fit = st["standing"].buffer(1e-3)
        for a, b, L in st["walls"]:
            if L < w:
                continue
            n = max(1, int(L // spacing))  # rounded down, so every room's width fits on the wall
            dx, dy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
            nx, ny = dy, -dx
            for k in range(n):
                s = (k + 0.5) * L / n
                x, y = a[0] + dx * s, a[1] + dy * s
                plan = Polygon(
                    [
                        (x - dx * w / 2, y - dy * w / 2),
                        (x + dx * w / 2, y + dy * w / 2),
                        (x + dx * w / 2 - nx * q, y + dy * w / 2 - ny * q),
                        (x - dx * w / 2 - nx * q, y - dy * w / 2 - ny * q),
                    ]
                )
                if not fit.contains(plan):
                    continue
                cx, cy = x - nx * q / 2, y - ny * q / 2
                ground = z < 0.5
                rooms.append(
                    {
                        "x": x,
                        "y": y,
                        "z": z,
                        "h": h,
                        "nx": nx,
                        "ny": ny,
                        "dx": dx,
                        "dy": dy,
                        "storey": levels[round(z, 1)],
                        "facing": facing_of(b[0] - a[0], b[1] - a[1]),
                        "wall_m2": (L / n) * st["band"],
                        "w": L / n,
                        "top": not _has_solid(masses, cx, cy, z + h + 0.05),
                        "bottom": ground,
                        "soffit": not ground and not _has_solid(masses, cx, cy, z - 0.05),
                    }
                )
    return rooms


def outside_wall_m2(option: DesignOption) -> float:
    return sum(L * s["band"] for s in _storey_walls(option) for *_, L in s["walls"])


def _weighted(
    values: np.ndarray, weights: np.ndarray, mask: np.ndarray | None = None
) -> float | None:
    if mask is not None:
        values, weights = values[mask], weights[mask]
    return float((values * weights).sum() / weights.sum()) if len(values) else None


def wwr_for(glazing: Glazing, facing: str) -> float:
    """The ratio on walls of this facing, kept within what the layout can hold."""
    v = glazing.wwr_by_facing.get(facing, glazing.wwr)
    return min(MAX_WWR[glazing.layout], max(MIN_WWR, v))


def analyse(
    option: DesignOption, context: list, glazing: Glazing | None = None,
    envelope: Envelope | None = None,
) -> dict:
    """Numbers for every room. `context` is (plan, height or None) as in the other studies.
    `glazing` sets each room's windows from its facing (the brief's, by default)."""
    g = glazing or Glazing()
    ev = envelope or Envelope()
    solar, vec = load_solar_sky(), patch_vectors()
    rooms = place_rooms(option)
    wall = outside_wall_m2(option)
    if not rooms:
        return {"rooms": [], "assessed_share": 0.0 if wall else None}
    solids = [(p, 0.0, h if h is not None else UNKNOWN_HEIGHT_M) for p, h in context]
    solids += [(to_polygon(m.footprint), m.base_m, m.base_m + m.height_m) for m in option.masses]
    scene = SkyScene(solids)
    d_room = ROOM["wall_m"] + ROOM["depth_m"]
    kept, masks, views = [], [], []
    for r in rooms:
        r["wwr"] = wwr_for(g, r["facing"])
        at = (r["x"] + r["nx"] * 0.1, r["y"] + r["ny"] * 0.1,
              r["z"] + centre_height(g.layout, r["wwr"]))
        m = scene.mask(at, (r["nx"], r["ny"]))
        # No outlook: a party wall against a neighbour. No window there, so no room to assess.
        if m.max() > 0.0:
            kept.append(r)
            masks.append(m)
            views.append(scene.ground_view(at, (r["nx"], r["ny"])))
    rooms = kept
    assessed = sum(r["wall_m2"] for r in rooms) / wall if wall else None
    if not rooms:
        return {"rooms": [], "assessed_share": assessed}
    masks = np.array(masks)
    # One sky for the hours both daylight standards count; each takes its own hours from it.
    sky_u, occ_pos, day_pos = load_union_sky()
    outside = Outside(sky_u)
    # Each room's facade and windows (envelope.py), one calculation per ratio in use.
    fac = {w: facade(ev.system, ev.frame, ev.glass, g.layout, w) for w in {r["wwr"] for r in rooms}}
    per = [fac[r["wwr"]] for r in rooms]
    # The tables were traced through unframed glass of light transmittance TABLE_VT; real windows
    # pass light in proportion to their glass's transmittance and the share of the opening that is
    # glass, not frame.
    shares, en = [], []
    # EN 17037's other parts: view out, sunlight on 21 March, glare at the eyes (en17037.py).
    clim = climate_summary()
    suns = sun_directions(clim["lat"], clim["lon"], round(clim["lon"] / 15))
    has_eye = eye_tables_path(g.layout).exists()
    for i, (r, f) in enumerate(zip(rooms, per, strict=True)):
        n, scale = (r["nx"], r["ny"]), np.float32(f["vt"] * f["frame_factor"] / TABLE_VT)
        wins = windows(g.layout, r["wwr"])
        foot = (r["x"], r["y"], r["z"])
        v_out = view_out(scene, foot, n, (r["dx"], r["dy"]), wins)
        r["view"], r["view_deg"], r["view_m"] = v_out["level"], v_out["angle"], v_out["distance"]
        r["layers"] = len(v_out["layers"])
        r["sun_h"] = sun_hours(scene, foot, n, (r["dx"], r["dy"]), wins, suns)
        r["sun"] = _level_of(r["sun_h"], SUN_LEVELS)
        if has_eye:
            ev = annual_lux(eye_table(n, g.layout, r["wwr"]) * scale, masks[i], sky_u, n,
                            eye_table(n, g.layout, r["wwr"], "/ground") * scale, views[i],
                            outside)[0, occ_pos]
            r["glare"], r["glare_share"] = glare(ev)
        lux = annual_lux(
            table_for(n, g.layout, r["wwr"]) * scale, masks[i], sky_u, n,
            ground_for(n, g.layout, r["wwr"]) * scale, views[i], outside)
        shares.append(point_shares(lux[:, occ_pos]))  # IES LM-83, 8:00 to 18:00
        en.append(en17037(lux[:, day_pos]))  # EN 17037, daylight hours
    sdas = np.array([sda_of(s) for s in shares])
    tops = np.array([r["top"] for r in rooms])
    bottoms = np.array([r["bottom"] for r in rooms])
    soffits = np.array([r["soffit"] for r in rooms])
    glass = np.array([glass_m2(g.layout, r["wwr"]) for r in rooms])
    areas = room_areas(tops, bottoms, soffits, glass)
    roof_masks = np.ones_like(masks)
    for i, r in enumerate(rooms):
        if r["top"]:
            roof_masks[i] = scene.mask_up(
                (
                    r["x"] - r["nx"] * d_room / 2,
                    r["y"] - r["ny"] * d_room / 2,
                    r["z"] + r["h"] + 0.05,
                )
            )
    env = {
        "u_wall": np.array([f["u_wall"] for f in per]),
        "u_window": np.array([f["u_window"] for f in per]),
        "g_window": np.array([f["g_glass"] for f in per]),
        "frame_factor": np.array([f["frame_factor"] for f in per]),
    }
    win, opaque = window_sun(
        masks, [(r["nx"], r["ny"]) for r in rooms], tops, solar, vec, areas, roof_masks=roof_masks,
        env=env,
    )
    res = simulate(**areas, window_sun_w=win, opaque_sun_w=opaque, env=env)
    floor = areas["floor_m2"]
    for i, r in enumerate(rooms):
        for k in ("x", "y", "z", "wall_m2", "w"):
            r[k] = round(r[k], 2)
        for k in ("nx", "ny", "dx", "dy"):
            r[k] = round(r[k], 3)
        r["sda"] = round(float(sdas[i]), 3)
        r["en"], r["en300"] = en[i][0], round(en[i][1], 3)
        # Daylight autonomy at each point of the room's floor grid, as rows from the window inward,
        # each row along the wall in the direction (dx, dy). The stored room tables run along the
        # wall the other way (daylight.build: d = (ny, -nx) = -(dx, dy)), hence the reversal.
        grid = shares[i].reshape(len(ROW_DEPTHS), -1)[:, ::-1]
        r["pts"] = [[round(float(v), 2) for v in row] for row in grid]
        r["sky"] = round(float(masks[i][1:].mean()), 3)
        r["heat"] = round(float(res["heating_kwh"][i] / floor[i]), 1)
        r["cool"] = round(float(res["cooling_kwh"][i] / floor[i]), 1)
        r["over"] = int(res["over_hours"][i])
        r["over_en"] = int(res["over_hours_en"][i])
    return {"rooms": rooms, "assessed_share": assessed}


def _wwr_text(g: Glazing) -> str:
    if not g.wwr_by_facing:
        return f"{g.wwr:.0%}"
    return ", ".join(f"{f} {wwr_for(g, f):.0%}" for f in FACINGS)


def run_performance(
    option: DesignOption, context: list, input_hash: str, glazing: Glazing | None = None,
    envelope: Envelope | None = None,
) -> StudyRun:
    t0 = time.perf_counter()
    g = glazing or Glazing()
    ev = envelope or Envelope()
    result = analyse(option, context, g, ev)
    f_s = facade(ev.system, ev.frame, ev.glass, g.layout, wwr_for(g, "S"))
    rooms = result["rooms"]
    metrics: list[Metric] = []

    def add(key, label, value, unit, note=""):
        metrics.append(
            Metric(key=key, label=label, value=value, unit=unit, kind="calculated", note=note)
        )

    if result["assessed_share"] is not None:
        add(
            "walls_assessed",
            "Outside walls assessed",
            result["assessed_share"],
            "share",
            "The rest are too short or narrow for the assumed room, or stand against a neighbour.",
        )
    if rooms:
        w = np.array([r["wall_m2"] for r in rooms])
        sd = np.array([r["sda"] for r in rooms])
        heat = np.array([r["heat"] for r in rooms])
        cool = np.array([r["cool"] for r in rooms])
        over = np.array([r["over"] for r in rooms], dtype=float)
        over_en = np.array([r["over_en"] for r in rooms], dtype=float)
        en_level = np.array([r["en"] for r in rooms])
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
        add(
            "en17037_rooms",
            "Rooms meeting EN 17037 minimum",
            _weighted((en_level >= 1).astype(float), w),
            "share",
            "Share of the assumed rooms where half the floor reaches 300 lux and 95% reaches "
            "100 lux, each for half of the daylight hours (EN 17037, vertical openings).",
        )
        for k, (name, *_ ) in enumerate(EN_LEVELS):
            best = (en_level == k + 1).astype(float)
            add(f"en17037_{name}", f"EN 17037 {name}", _weighted(best, w), "share",
                f"Share of rooms whose best level is {name}.")
        parts = [("view", "view out", "Horizontal sight angle, distance to what blocks the view "
                  "and layers seen (sky, landscape, ground), from the middle of the room."),
                 ("sun", "sunlight", "Sun reaching the window for 1.5 h on 21 March, above "
                  "19 degrees (declared: New York is not in the standard's table)."),
                 ("glare", "glare", "Daylight glare probability above 0.45 for no more than 5% "
                  "of 8:00 to 18:00, at the eyes facing the window, no blinds.")]
        for key, label, note in parts:
            if all(key in r for r in rooms):
                lv = np.array([r[key] for r in rooms])
                add(f"en17037_{key}", f"Rooms meeting EN 17037 {label}",
                    _weighted((lv >= 1).astype(float), w), "share", note)
        add("heating", "Heating", _weighted(heat, w), "kWh/m2", "Heat to add, per m² of room.")
        add("cooling", "Cooling", _weighted(cool, w), "kWh/m2", "Heat to remove, per m² of room.")
        add(
            "overheating",
            "Overheating, no cooling",
            _weighted(over, w),
            "h",
            "Hours a year with operative temperature above the ASHRAE 55 adaptive limit, windows "
            "opened when it helps.",
        )
        add(
            "overheating_en",
            "Overheating, no cooling (EN 16798-1)",
            _weighted(over_en, w),
            "h",
            "Hours a year with operative temperature above the EN 16798-1 adaptive Category II "
            "limit (ISO 17772-1), windows opened when it helps.",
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
        f"One assumed room {ROOM['width_m']} x {ROOM['depth_m']} x {ROOM['height_m']} m; "
        f"{LABELS[g.layout].lower()} windows, {_wwr_text(g)} of the wall glazed (glass opening "
        f"over the room's width times a {STOREY_M:.1f} m storey); glass transmittance 0.6, "
        f"surfaces {ROOM['floor_reflect']}/{ROOM['wall_reflect']}/{ROOM['ceiling_reflect']} "
        "(floor, walls, ceiling). Your real rooms and windows will differ.",
        f"Daylight target {LUX:.0f} lux for {TIME_SHARE:.0%} of 8:00 to 18:00, after LM-83, but "
        "without its blinds: not a compliance result.",
        f"Energy: {SYSTEMS[ev.system].label.lower()} wall U {f_s['u_wall']:.2f}, roof U "
        f"{ENVELOPE['u_roof']}, windows ({FRAMES[ev.frame].label.lower()}, "
        f"{GLASSES[ev.glass].label.lower()}) U {f_s['u_window']:.2f} and g {GLASSES[ev.glass].g} "
        f"on south walls (envelope.py: ISO 6946, ISO 10077-1, ISO 12631), "
        f"{ENVELOPE['air_changes']} air changes "
        f"an hour, {ENVELOPE['gains_w_m2']} W/m² gains, kept between {ENVELOPE['heat_c']:.0f} and "
        f"{ENVELOPE['cool_c']:.0f} °C. Not a code check.",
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
