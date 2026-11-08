"""Time and check the fast daylight estimate against a full Radiance run on the same rooms.

The question this answers: can a massing tool give annual daylight in seconds, on any laptop, and
how wrong is it? Radiance is the reference, because it is the validated, free engine that
ClimateStudio and Ladybug Tools build on. It needs installing once (see docs/SIMULATION_RESEARCH.md);
the app itself does not need it.

  uv run python scripts/daylight_bench.py [--rooms 40] [--lots 3044460100,...]

What is compared, room by room, for rooms cut into a real massing with its real neighbours:
  reference  every room built in full, with windows, in one Radiance scene (rfluxmtx, 5 bounces)
  fast       multitude.daylight: one room table calculated once per facing, sky blocked by a mask
  no mask    the same table with the neighbours ignored, to show what the mask is worth

Writes evals/daylight_bench.json.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from shapely.geometry import Point, box
from shapely.geometry.polygon import orient

from multitude.contracts import Brief, DesignParams
from multitude.daylight import (
    ADAPTER_VERSION,
    DEFAULT_LAYOUT,
    DEFAULT_WWR,
    GROUND_REFLECT,
    OCCUPIED_IDX,
    ROOM,
    SKY_PATH,
    SOLAR_SKY_PATH,
    Outside,
    SkyScene,
    annual_lux,
    ground_for,
    level_key,
    load_sky,
    point_shares,
    room_sensors,
    sda,
    table_for,
    tables_path,
)
from multitude.en17037 import EYE_M, VIEW_DEPTH_M, eye_tables_path
from multitude.geometry import polygons, to_polygon
from multitude.grammar import generate
from multitude.performance import reference_fingerprint
from multitude.sites import context_buildings, site_polygon
from multitude.windows import LAYOUTS, LEVELS, centre_height, windows

ROOT = Path(__file__).resolve().parents[1]
RADIANCE = ROOT / ".tools" / "rad" / "radiance"
AB = ["-ab", "5", "-ad", "4096", "-lw", "2e-4", "-ss", "0"]
# The stored room tables are made once, so they can afford four times the rays: less noise in every
# answer the app gives, and a fair blend between WWR steps (eval E12b).
TABLE_AB = ["-ab", "5", "-ad", "16384", "-lw", "5e-5", "-ss", "0"]
DEFAULT_LOTS = ["3044460100"]


def env() -> dict:
    e = dict(os.environ)
    e["PATH"] = f"{RADIANCE / 'bin'}:{e['PATH']}"
    e["RAYPATH"] = f".:{RADIANCE / 'lib'}"
    return e


def materials(ground_reflect: float = GROUND_REFLECT) -> str:
    """Radiance materials. The tables are traced twice: over grey ground, and over black ground
    to find how much of their light arrives off the ground (daylight.ground_for)."""
    g = ground_reflect
    return f"""
void plastic ground_mat 0 0 5 {g} {g} {g} 0 0
void plastic facade_mat 0 0 5 {ROOM['outside_reflect']} {ROOM['outside_reflect']} {ROOM['outside_reflect']} 0 0
void plastic context_mat 0 0 5 {ROOM['outside_reflect']} {ROOM['outside_reflect']} {ROOM['outside_reflect']} 0 0
void plastic floor_mat 0 0 5 {ROOM['floor_reflect']} {ROOM['floor_reflect']} {ROOM['floor_reflect']} 0 0
void plastic wall_mat 0 0 5 {ROOM['wall_reflect']} {ROOM['wall_reflect']} {ROOM['wall_reflect']} 0 0
void plastic ceil_mat 0 0 5 {ROOM['ceiling_reflect']} {ROOM['ceiling_reflect']} {ROOM['ceiling_reflect']} 0 0
void glass glass_mat 0 0 3 {ROOM['glass_tn']} {ROOM['glass_tn']} {ROOM['glass_tn']}
"""


MATERIALS = materials()

SKY = """#@rfluxmtx h=u
void glow groundglow 0 0 4 1 1 1 0
groundglow source ground 0 0 4 0 0 -1 180
#@rfluxmtx u=+Y h=r1
void glow skyglow 0 0 4 1 1 1 0
skyglow source skydome 0 0 4 0 0 1 180
"""


def poly(mat: str, name: str, pts) -> str:
    flat = " ".join(f"{x:.4f} {y:.4f} {z:.4f}" for x, y, z in pts)
    return f"{mat} polygon {name} 0 0 {len(pts) * 3} {flat}\n"


class Scene:
    def __init__(self, ground_reflect: float = GROUND_REFLECT):
        self.parts: list[str] = [materials(ground_reflect)]
        self.n = 0

    def add(self, mat, pts):
        self.n += 1
        self.parts.append(poly(mat, f"p{self.n}", pts))

    def rect(self, mat, a, b, z0, z1):
        self.add(mat, [(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)])

    def text(self) -> str:
        return "".join(self.parts)


def ground(scene: Scene, r: float = 2000.0) -> None:
    scene.add("ground_mat", [(-r, -r, 0), (r, -r, 0), (r, r, 0), (-r, r, 0)])


def prism(scene: Scene, ring, z0, z1, mat, holes=None) -> None:
    """Walls and roof of a prism. `holes` maps a wall index to windows cut through that wall."""
    holes = holes or {}
    c = list(ring)
    for i, (a, b) in enumerate(zip(c[:-1], c[1:], strict=True)):
        wins = holes.get(i)
        if not wins:
            scene.rect(mat, a, b, z0, z1)
            continue
        L = math.dist(a, b)
        d = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        at = lambda s, a=a, d=d: (a[0] + d[0] * s, a[1] + d[1] * s)  # noqa: E731
        ss = sorted({0.0, L, *[w[k] for w in wins for k in (0, 1)]})
        zs = sorted({z0, z1, *[w[k] for w in wins for k in (2, 3)]})
        for s0, s1 in zip(ss[:-1], ss[1:], strict=True):
            for zz0, zz1 in zip(zs[:-1], zs[1:], strict=True):
                inside = any(w[0] <= s0 + 1e-6 and s1 <= w[1] + 1e-6 and w[2] <= zz0 + 1e-6
                             and zz1 <= w[3] + 1e-6 for w in wins)
                if not inside:
                    scene.rect(mat, at(s0), at(s1), zz0, zz1)
    z = z1
    scene.add(mat, [(x, y, z) for x, y in c[:-1]])


def add_room(scene: Scene, a, d, n, s0, z0, wins=None) -> list[tuple[float, float, float, float]]:
    """A room behind wall point a + d*s0, with inward normal -n, and its windows (room coordinates,
    windows.py; the old assumed window if none given). Returns the windows in wall coordinates
    (s from, s to, z from, z to), for cutting the outside wall."""
    w, dp, h = ROOM["width_m"], ROOM["depth_m"], ROOM["height_m"]
    t = ROOM["wall_m"]
    p = lambda s, q: (a[0] + d[0] * (s0 + s) - n[0] * q, a[1] + d[1] * (s0 + s) - n[1] * q)  # noqa: E731
    fl, ce = z0, z0 + h
    if wins is None:
        w0 = (w - ROOM["window_w_m"]) / 2
        wins = [(w0, w0 + ROOM["window_w_m"], ROOM["sill_m"], ROOM["head_m"])]
    q0, q1 = t, t + dp
    scene.add("floor_mat", [(*p(0, q0), fl), (*p(w, q0), fl), (*p(w, q1), fl), (*p(0, q1), fl)])
    scene.add("ceil_mat", [(*p(0, q0), ce), (*p(0, q1), ce), (*p(w, q1), ce), (*p(w, q0), ce)])
    scene.rect("wall_mat", p(0, q1), p(w, q1), fl, ce)
    scene.rect("wall_mat", p(0, q0), p(0, q1), fl, ce)
    scene.rect("wall_mat", p(w, q0), p(w, q1), fl, ce)
    # Inside face of the window wall, in pieces around the windows.
    ss = sorted({0.0, w, *[x for o in wins for x in o[:2]]})
    zs = sorted({0.0, h, *[x for o in wins for x in o[2:]]})
    for sa, sb in zip(ss[:-1], ss[1:], strict=True):
        for za, zb in zip(zs[:-1], zs[1:], strict=True):
            if not any(o[0] <= sa + 1e-6 and sb <= o[1] + 1e-6 and o[2] <= za + 1e-6
                       and zb <= o[3] + 1e-6 for o in wins):
                scene.rect("wall_mat", p(sa, q0), p(sb, q0), z0 + za, z0 + zb)
    for ws0, ws1, zs0, zs1 in wins:
        z_s, z_h = z0 + zs0, z0 + zs1
        # Reveal: the thickness of the wall around the window.
        scene.rect("wall_mat", p(ws0, 0), p(ws0, q0), z_s, z_h)
        scene.rect("wall_mat", p(ws1, 0), p(ws1, q0), z_s, z_h)
        scene.add("wall_mat", [(*p(ws0, 0), z_s), (*p(ws1, 0), z_s), (*p(ws1, q0), z_s), (*p(ws0, q0), z_s)])
        scene.add("wall_mat", [(*p(ws0, 0), z_h), (*p(ws1, 0), z_h), (*p(ws1, q0), z_h), (*p(ws0, q0), z_h)])
        scene.rect("glass_mat", p(ws0, q0), p(ws1, q0), z_s, z_h)
    return [(s0 + ws0, s0 + ws1, z0 + zs0, z0 + zs1) for ws0, ws1, zs0, zs1 in wins]


def pick_rooms(option, n: int, seed: int, context=()) -> list[dict]:
    """Rooms that fit inside the massing, away from each other, across facings and heights."""
    rng = random.Random(seed)
    masses = [(to_polygon(m.footprint), m.base_m, m.base_m + m.height_m) for m in option.masses]
    others = list(masses) + [(p, 0.0, h_) for p, h_ in context]
    cand = []
    w, dp, h, t = ROOM["width_m"], ROOM["depth_m"], ROOM["height_m"], ROOM["wall_m"]
    for mi, (pl, b, top) in enumerate(masses):
        for poly_ in polygons(pl):
            ring = list(orient(poly_, 1.0).exterior.coords)
            for wi, (a, e) in enumerate(zip(ring[:-1], ring[1:], strict=True)):
                L = math.dist(a, e)
                if L < w + 1:
                    continue
                d = ((e[0] - a[0]) / L, (e[1] - a[1]) / L)
                nrm = (d[1], -d[0])
                floors = max(1, option.masses[mi].floors)
                storey = (top - b) / floors
                for fl in range(floors):
                    for k in range(int(L // (w + 1))):
                        s0 = 0.5 + k * (w + 1)
                        cand.append({"mass": mi, "wall": wi, "a": a, "d": d, "n": nrm, "s0": s0,
                                     "z0": b + fl * storey, "ring": ring})
    rng.shuffle(cand)
    picked, plans = [], []
    for c in cand:
        a, d, nn, s0 = c["a"], c["d"], c["n"], c["s0"]
        corners = [(a[0] + d[0] * (s0 + s) - nn[0] * q, a[1] + d[1] * (s0 + s) - nn[1] * q)
                   for s, q in ((0, 0), (w, 0), (w, t + dp), (0, t + dp))]
        from shapely.geometry import Polygon
        plan = Polygon(corners)
        pl = masses[c["mass"]][0]
        if not pl.buffer(1e-6).contains(plan):
            continue
        if c["z0"] + h > masses[c["mass"]][2] + 1e-6:
            continue
        # A window that would open into another mass or a neighbour is not a window.
        cx = a[0] + d[0] * (s0 + w / 2) + nn[0] * 0.1
        cy = a[1] + d[1] * (s0 + w / 2) + nn[1] * 0.1
        here = Point(cx, cy)
        if any(o.contains(here) and ob <= c["z0"] + 1.5 <= ot for o, ob, ot in others):
            continue
        # One room per floor area, and a spread of facings.
        if any(plan.buffer(0.3).intersects(o) and abs(z - c["z0"]) < h + 0.5 for o, z in plans):
            continue
        picked.append(c)
        plans.append((plan, c["z0"]))
        if len(picked) >= n:
            break
    return picked


def read_matrix(path: Path, rows: int, cols: int) -> np.ndarray:
    """A Radiance float matrix with an ASCII header, RGB per cell, to rows x cols in lux terms."""
    raw = path.read_bytes()
    i = raw.find(b"\n\n")
    vals = np.frombuffer(raw[i + 2:], dtype=np.float32)
    v = vals.reshape(rows, cols, 3)
    return 0.265 * v[..., 0] + 0.670 * v[..., 1] + 0.065 * v[..., 2]


def rfluxmtx(scene_text: str, sensors: np.ndarray, sky: str = SKY, ab=AB, cols: int = 146,
             normals: np.ndarray | None = None) -> tuple[np.ndarray, float]:
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "scene.rad").write_text(scene_text)
        (td / "sky.rad").write_text(sky)
        ns = np.tile([0.0, 0.0, 1.0], (len(sensors), 1)) if normals is None else normals
        pts = "\n".join(f"{x:.4f} {y:.4f} {z:.4f} {u:.4f} {v:.4f} {w:.4f}"
                         for (x, y, z), (u, v, w) in zip(sensors, ns, strict=True))
        t0 = time.perf_counter()
        with (td / "dc.mtx").open("wb") as out:
            subprocess.run(
                ["rfluxmtx", "-faf", "-y", str(len(sensors)), "-I+", *ab, "-n",
                 str(os.cpu_count() or 4), "-", "sky.rad", "scene.rad"],
                input=pts.encode(), stdout=out, cwd=td, env=env(), check=True)
        el = time.perf_counter() - t0
        return read_matrix(td / "dc.mtx", len(sensors), cols), el


def build_tables(wins=None, label: str = "", ground_reflect: float = GROUND_REFLECT,
                 eye: bool = False) -> dict:
    """A lone room in open ground with these windows, one table per facing. With `eye`, the table
    is for one point instead of the floor grid: a seated person's eyes facing the window, for
    glare (en17037.EYE_M high, en17037.VIEW_DEPTH_M behind the glass)."""
    w = ROOM["width_m"]
    out = {}
    for k, angle in enumerate(np.arange(0, 360, 360 / ROOM["facings"])):
        th = math.radians(float(angle))
        nrm = (math.sin(th), math.cos(th))  # outward normal, angle from north clockwise
        d = (nrm[1], -nrm[0])  # along the wall (the opposite way to a CCW plan's edges)
        a = (-d[0] * 30.0, -d[1] * 30.0)
        scene = Scene(ground_reflect)
        ground(scene)
        win = add_room(scene, a, d, nrm, 30.0 - w / 2, 3.0, wins)
        b = (a[0] + d[0] * 60, a[1] + d[1] * 60)
        # A wall of the same face as a real building, so the window has a reveal and shades itself.
        prism_holes(scene, a, b, 0.0, 12.0, win)
        if eye:
            q = ROOM["wall_m"] + VIEW_DEPTH_M
            sens = np.array([(a[0] + d[0] * 30.0 - nrm[0] * q, a[1] + d[1] * 30.0 - nrm[1] * q,
                              3.0 + EYE_M)])
            dc, _ = rfluxmtx(scene.text(), sens, ab=TABLE_AB,
                             normals=np.array([(nrm[0], nrm[1], 0.0)]))
        else:
            sens = room_sensors(a, d, nrm, 30.0 - w / 2, 3.0)
            dc, _ = rfluxmtx(scene.text(), sens, ab=TABLE_AB)
        out[f"f{k}"] = dc.astype(np.float32)
        print(f"  {label} table {k + 1}/{ROOM['facings']} facing {angle:.0f}", flush=True)
    return out


def build_all_tables(only: str | None = None) -> dict:
    """The one-off step: tables for every window layout at every WWR step (windows.LEVELS), one file
    per layout, each with its part that comes off the ground. Steps already in a file are kept, so
    an interrupted run carries on where it stopped."""
    t0 = time.perf_counter()
    done = 0
    for layout in LAYOUTS:
        if only and layout != only:
            continue
        path = tables_path(layout)
        have = dict(np.load(path)) if path.exists() else {}
        for wwr in LEVELS[layout]:
            key = level_key(wwr)
            last = f"{key}/f{ROOM['facings'] - 1}"
            if not (f"{key}/f0" in have and last in have):
                for f, m in build_tables(windows(layout, wwr), f"{layout} {wwr:.0%}").items():
                    have[f"{key}/{f}"] = m
                have = {k: v for k, v in have.items() if not (k.startswith(key) and k.endswith(
                    "/ground"))}
                path.parent.mkdir(parents=True, exist_ok=True)
                np.savez_compressed(path, **have)
                done += 1
            if f"{last}/ground" in have:
                continue
            # The same room over black ground: what is left of each table is the light that
            # came off the ground. Stored at half precision: it is under a tenth of the light.
            black = build_tables(windows(layout, wwr), f"{layout} {wwr:.0%} black ground", 0.0)
            for f, m in black.items():
                have[f"{key}/{f}/ground"] = (have[f"{key}/{f}"] - m).astype(np.float16)
            np.savez_compressed(path, **have)
            done += 1
    return {"seconds": time.perf_counter() - t0, "steps_built": done, "facings": ROOM["facings"]}


def prism_holes(scene: Scene, a, b, z0, z1, wins) -> None:
    L = math.dist(a, b)
    d = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
    at = lambda s: (a[0] + d[0] * s, a[1] + d[1] * s)  # noqa: E731
    ss = sorted({0.0, L, *[w[k] for w in wins for k in (0, 1)]})
    zs = sorted({z0, z1, *[w[k] for w in wins for k in (2, 3)]})
    for s0, s1 in zip(ss[:-1], ss[1:], strict=True):
        for zz0, zz1 in zip(zs[:-1], zs[1:], strict=True):
            if any(w[0] <= s0 + 1e-6 and s1 <= w[1] + 1e-6 and w[2] <= zz0 + 1e-6
                   and zz1 <= w[3] + 1e-6 for w in wins):
                continue
            scene.rect("facade_mat", at(s0), at(s1), zz0, zz1)


def build_eye_tables() -> dict:
    """Glare: the light at a seated person's eyes, facing the window, for every layout, WWR step
    and facing, over grey and over black ground (as the floor tables). One point per run, so the
    whole set takes a few minutes. Resumable like build_all_tables."""
    t0 = time.perf_counter()
    for layout in LAYOUTS:
        path = eye_tables_path(layout)
        have = dict(np.load(path)) if path.exists() else {}
        for wwr in LEVELS[layout]:
            key = level_key(wwr)
            if f"{key}/f{ROOM['facings'] - 1}/ground" in have:
                continue
            lit = build_tables(windows(layout, wwr), f"{layout} {wwr:.0%} eye", eye=True)
            black = build_tables(windows(layout, wwr), f"{layout} {wwr:.0%} eye black", 0.0,
                                 eye=True)
            for f, m in lit.items():
                have[f"{key}/{f}"] = m
                have[f"{key}/{f}/ground"] = m - black[f]
            path.parent.mkdir(parents=True, exist_ok=True)
            np.savez_compressed(path, **have)
    return {"seconds": time.perf_counter() - t0}


def build_sky() -> dict:
    """The one-off step: the year's sky from the weather file, stored for the app."""
    from multitude.climate import EPW

    SKY_PATH.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        subprocess.run(["epw2wea", str(EPW), str(td / "w.wea")], env=env(), check=True)
        with (td / "sky.mtx").open("wb") as out:
            subprocess.run(["gendaymtx", "-m", "1", "-of", "-O0", str(td / "w.wea")], stdout=out,
                           env=env(), check=True)
        sky = read_matrix(td / "sky.mtx", 146, 8760).astype(np.float32)
        with (td / "sol.mtx").open("wb") as out:
            subprocess.run(["gendaymtx", "-m", "1", "-of", "-O1", str(td / "w.wea")], stdout=out,
                           env=env(), check=True)
        solar = read_matrix(td / "sol.mtx", 146, 8760).astype(np.float32)
    np.savez_compressed(SKY_PATH, sky=sky)
    np.savez_compressed(SOLAR_SKY_PATH, sky=solar)
    return {"shape": list(sky.shape)}


STRONG_SKY = SKY.replace("h=r1", "h=r4")
STRONG_AB = ["-ab", "7", "-ad", "16384", "-lw", "5e-5", "-ss", "0"]


def strong_sky_matrix() -> np.ndarray:
    """A sky of 2,305 patches, so the sun is no longer spread across a large patch."""
    from multitude.climate import EPW

    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        subprocess.run(["epw2wea", str(EPW), str(td / "w.wea")], env=env(), check=True)
        with (td / "sky.mtx").open("wb") as out:
            subprocess.run(["gendaymtx", "-m", "4", "-of", "-O0", str(td / "w.wea")], stdout=out,
                           stderr=subprocess.DEVNULL, env=env(), check=True)
        return read_matrix(td / "sky.mtx", 2306, 8760)[:, OCCUPIED_IDX].astype(np.float32)


def run_lot(bbl: str, n_rooms: int, seed: int, params: dict, strong=None,
            layout: str = DEFAULT_LAYOUT, wwr: float = DEFAULT_WWR, open_site: bool = False) -> dict:
    """One lot's rooms, fast against Radiance. `open_site` leaves the neighbours out, to test the
    method where the street is open ground; `layout` and `wwr` set every room's windows."""
    site = site_polygon(bbl)
    context = [] if open_site else [(p, h if h is not None else 12.0)
                                    for p, h in context_buildings(bbl)]
    option = generate(bbl, site, Brief(), DesignParams(**params))
    if not option.generated or not option.masses:
        return {"bbl": bbl, "skipped": "no massing"}
    ox, oy = site.centroid.x, site.centroid.y
    rooms = pick_rooms(option, n_rooms, seed, context)
    scene = Scene()
    ground(scene)
    near = [(p, h) for p, h in context if p.distance(Point(ox, oy)) < 250]
    for pl, h in near:
        for pp in polygons(pl):
            ring = [(x - ox, y - oy) for x, y in orient(pp, 1.0).exterior.coords]
            prism(scene, ring, 0.0, h, "context_mat")
    holes_by_mass: dict = {}
    wins = windows(layout, wwr)
    sensors = []
    masks_at = []
    for r in rooms:
        a = (r["a"][0] - ox, r["a"][1] - oy)
        win = add_room(scene, a, r["d"], r["n"], r["s0"], r["z0"], wins)
        holes_by_mass.setdefault(r["mass"], {}).setdefault(r["wall"], []).extend(win)
        sensors.append(room_sensors(a, r["d"], r["n"], r["s0"], r["z0"]))
        masks_at.append((a, r))
    for mi, m in enumerate(option.masses):
        pl = to_polygon(m.footprint)
        for pp in polygons(pl):
            ring = [(x - ox, y - oy) for x, y in orient(pp, 1.0).exterior.coords]
            prism(scene, ring, m.base_m, m.base_m + m.height_m, "facade_mat",
                  holes_by_mass.get(mi, {}))
    s_all = np.vstack(sensors)
    dc, ref_s = rfluxmtx(scene.text(), s_all)
    per = len(sensors[0])
    sky = np.load(SKY_PATH)["sky"][:, OCCUPIED_IDX]
    ref_rooms, fast_rooms, open_rooms, facings, heights, vis = [], [], [], [], [], []
    solids = [(pl, 0.0, h) for pl, h in near] + [(to_polygon(m.footprint), m.base_m,
                                                  m.base_m + m.height_m) for m in option.masses]
    t0 = time.perf_counter()
    fast_lux = []
    sky_scene = SkyScene(solids)
    out_ = Outside(sky)
    for (_a, r) in masks_at:
        at = _centre(r, centre_height(layout, wwr))
        V = sky_scene.mask(at, r["n"])
        vis.append(float(V[1:].mean()))
        T, G = table_for(r["n"], layout, wwr), ground_for(r["n"], layout, wwr)
        fast_lux.append((annual_lux(T, V, sky, r["n"], G, sky_scene.ground_view(at, r["n"]), out_),
                         annual_lux(T, np.ones_like(V), sky, r["n"], G, None, out_)))
    fast_s = time.perf_counter() - t0
    ref_lux = 179.0 * (dc @ sky)  # sensors x hours, in lux
    for i, (r, (flux, olux)) in enumerate(zip(rooms, fast_lux, strict=True)):
        ref_rooms.append(sda(ref_lux[i * per:(i + 1) * per]))
        fast_rooms.append(sda(flux))
        open_rooms.append(sda(olux))
        facings.append(math.degrees(math.atan2(r["n"][0], r["n"][1])) % 360)
        heights.append(r["z0"])
    ref_a, fast_a, open_a = map(np.array, (ref_rooms, fast_rooms, open_rooms))
    extra = {}
    if strong is not None:
        dc4, strong_s = rfluxmtx(scene.text(), s_all, STRONG_SKY, STRONG_AB, 2306)
        lux4 = 179.0 * (dc4 @ strong)
        st_a = np.array([sda(lux4[i * per:(i + 1) * per]) for i in range(len(rooms))])
        extra = {"strong_s": strong_s,
                 "strong_mean": float(st_a.mean()),
                 "ref_vs_strong_mae": float(np.abs(ref_a - st_a).mean()),
                 "fast_vs_strong_mae": float(np.abs(fast_a - st_a).mean()),
                 "fast_vs_strong_bias": float((fast_a - st_a).mean()),
                 "fast_vs_strong_p90": float(np.percentile(np.abs(fast_a - st_a), 90)),
                 "fast_vs_strong_r": float(np.corrcoef(fast_a, st_a)[0, 1]),
                 "no_mask_vs_strong_mae": float(np.abs(open_a - st_a).mean()),
                 "pass_agree_strong": float(((fast_a >= 0.55) == (st_a >= 0.55)).mean())}
    return {**extra,
        "bbl": bbl, "params": params, "rooms": len(rooms), "sensors": len(s_all),
        "reference_s": ref_s, "fast_s": fast_s,
        "fast_mae": float(np.abs(fast_a - ref_a).mean()),
        "fast_bias": float((fast_a - ref_a).mean()),
        "fast_p90": float(np.percentile(np.abs(fast_a - ref_a), 90)),
        "fast_r": float(np.corrcoef(fast_a, ref_a)[0, 1]) if ref_a.std() > 0 else None,
        "no_mask_mae": float(np.abs(open_a - ref_a).mean()),
        "pass_agree": float(((fast_a >= 0.55) == (ref_a >= 0.55)).mean()),
        "reference_mean": float(ref_a.mean()), "fast_mean": float(fast_a.mean()),
        "per_room": [
            {"facing": round(f), "z": round(z, 1), "sky_open": round(v, 2), "ref": round(a, 3),
             "fast": round(b, 3)}
            for f, z, v, a, b in zip(facings, heights, vis, ref_rooms, fast_rooms, strict=True)
        ],
    }


def _centre(r, height: float) -> tuple[float, float, float]:
    """The middle of the room's window, just outside the wall, with the site offset already off;
    `height` is the glass's centre above the floor (windows.centre_height), as the app uses."""
    w = ROOM["width_m"]
    s = r["s0"] + w / 2
    ax, ay = r["a"]
    return (ax + r["d"][0] * s + r["n"][0] * 0.1, ay + r["d"][1] * s + r["n"][1] * 0.1,
            r["z0"] + height)


BLEND_CASES = [("punched", 2.4 * 1.65 / 10.8), ("ribbon", 0.52), ("floor_to_ceiling", 0.37),
               ("paired", 0.375), ("punched", 0.675)]


def blend_check() -> dict:
    """What blending tables between WWR steps costs: Radiance tables made directly at ratios
    between steps against the blend, on daylight autonomy at each point, for every eighth facing
    with an open sky and with half the sky blocked. Two direct runs of one window give the
    noise of Radiance itself at these settings, for scale."""
    sky = load_sky()
    out_ = Outside(sky)
    rng = np.random.default_rng(1)
    half = (rng.random(146) > 0.5).astype(float)
    half[0] = 1.0
    facings = range(0, ROOM["facings"], 3)

    def da(t, m, n):
        return point_shares(annual_lux(t, m, sky, n, outside=out_))

    cases = []
    for layout, wwr in BLEND_CASES:
        direct = build_tables(windows(layout, wwr), f"blend {layout} {wwr:.0%}")
        errs = []
        for k in facings:
            th = math.radians(k * 360 / ROOM["facings"])
            n = (math.sin(th), math.cos(th))
            blend = table_for(n, layout, wwr)
            for m in (np.ones(146), half):
                errs.append(float(np.abs(da(direct[f"f{k}"], m, n) - da(blend, m, n)).mean()))
        cases.append({"layout": layout, "wwr": round(wwr, 4), "mean_abs_da": float(np.mean(errs)),
                      "worst_abs_da": float(np.max(errs))})
    layout, wwr = BLEND_CASES[0]
    a = build_tables(windows(layout, wwr), "noise run 1")
    b = build_tables(windows(layout, wwr), "noise run 2")
    def nk(k):
        th = math.radians(k * 360 / ROOM["facings"])
        return (math.sin(th), math.cos(th))

    noise = [float(np.abs(da(a[f"f{k}"], m, nk(k)) - da(b[f"f{k}"], m, nk(k))).mean())
             for k in facings for m in (np.ones(146), half)]
    return {"cases": cases, "radiance_noise_mean_abs_da": float(np.mean(noise))}


# E12c: the cases E12 leaves out. Other window layouts, on the lot where E12 is worst; and the
# same lots with no neighbours at all, where the street is open ground.
EXTRA_CASES = [
    {"bbl": "3044460100", "params": {"family": "bars", "floors": 6}, "layout": "ribbon", "wwr": 0.6},
    {"bbl": "3044460100", "params": {"family": "bars", "floors": 6}, "layout": "floor_to_ceiling",
     "wwr": 0.6},
    {"bbl": "3044460100", "params": {"family": "bars", "floors": 6}, "layout": "paired", "wwr": 0.45},
    {"bbl": "3044460100", "params": {"family": "bars", "floors": 6}, "open_site": True},
    {"bbl": "3044480001", "params": {"family": "court", "floors": 5, "depth_m": 10},
     "open_site": True},
]


def extra_cases(strong, n_rooms: int = 40, seed: int = 7) -> list[dict]:
    out = []
    for c in EXTRA_CASES:
        print("extra", c, flush=True)
        kw = {k: c[k] for k in ("layout", "wwr", "open_site") if k in c}
        res = run_lot(c["bbl"], n_rooms, seed, c["params"], strong, **kw)
        res["case"] = {k: v for k, v in c.items() if k != "params"}
        print({k: v for k, v in res.items() if k != "per_room"}, flush=True)
        out.append(res)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rooms", type=int, default=40)
    ap.add_argument("--lots", default=",".join(DEFAULT_LOTS))
    ap.add_argument("--tables", action="store_true", help="rebuild the sky and the room tables")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--strong", action="store_true", help="also run a much stricter reference")
    ap.add_argument("--eye-tables", action="store_true", help="build the glare tables and stop")
    ap.add_argument("--extra-only", action="store_true",
                    help="only the other window layouts and the open sites (E12c), added to the file")
    a = ap.parse_args()
    if not (RADIANCE / "bin" / "rfluxmtx").exists():
        sys.exit(f"Radiance not found at {RADIANCE}: see docs/SIMULATION_RESEARCH.md")
    if shutil.which("rfluxmtx", path=env()["PATH"]) is None:
        sys.exit("rfluxmtx not runnable")
    if a.eye_tables:
        print(build_eye_tables())
        return
    if a.extra_only:
        path = ROOT / "evals" / "daylight_bench.json"
        out = json.loads(path.read_text())
        out["extra"] = extra_cases(strong_sky_matrix())
        out["extra_fingerprint"] = reference_fingerprint("daylight")
        path.write_text(json.dumps(out, indent=1))
        return
    prep = {}
    if a.tables or not SKY_PATH.exists() or not tables_path(DEFAULT_LAYOUT).exists():
        print("building sky and room tables")
        prep["sky"] = build_sky()
        prep["tables"] = build_all_tables()
    strong = strong_sky_matrix() if a.strong else None
    blend = blend_check()
    print("blend", blend, flush=True)
    out = {"adapter_version": ADAPTER_VERSION, "fingerprint": reference_fingerprint("daylight"), "preparation": prep, "ambient": AB, "strong_ambient": STRONG_AB, "room": ROOM, "blend": blend, "lots": []}
    for bbl in a.lots.split(","):
        for params in ({"family": "court", "floors": 5, "depth_m": 10},
                       {"family": "bars", "floors": 6}):
            print("lot", bbl, params, flush=True)
            res = run_lot(bbl, a.rooms, a.seed, params, strong)
            print({k: v for k, v in res.items() if k != "per_room"}, flush=True)
            out["lots"].append(res)
    (ROOT / "evals" / "daylight_bench.json").write_text(json.dumps(out, indent=1))


_ = box  # kept for quick edits when trying other scenes
if __name__ == "__main__":
    main()
