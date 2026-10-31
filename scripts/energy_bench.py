"""Check the fast room energy model (multitude.energy) against EnergyPlus on the same rooms.

  uv run python scripts/energy_bench.py

Eight rooms: facing N, E, S, W, in the middle of a building and under the roof, with open sky. The
reference is EnergyPlus (BSD-style licence, installed under .tools, see docs/SIMULATION_RESEARCH.md),
which the app does not need. Writes evals/energy_bench.json.
"""

from __future__ import annotations

import json
import math
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np

from multitude.climate import EPW, _rows
from multitude.daylight import ROOM, load_solar_sky, patch_vectors, window_sun
from multitude.energy import ADAPTER_VERSION, ENVELOPE, adaptive_limit, room_areas, simulate
from multitude.performance import reference_fingerprint

ROOT = Path(__file__).resolve().parents[1]
EP_DIR = next((ROOT / ".tools" / "ep").glob("EnergyPlus-*"), None)


HVAC = """ZoneControl:Thermostat, Stat, Z, CtrlType, ThermostatSetpoint:DualSetpoint, Dual;
ThermostatSetpoint:DualSetpoint, Dual, Heat, Cool;
ZoneHVAC:EquipmentConnections, Z, ZEq, ZIn, , ZAir, ZRet;
ZoneHVAC:EquipmentList, ZEq, SequentialLoad, ZoneHVAC:IdealLoadsAirSystem, Ideal, 1, 1, , ;
ZoneHVAC:IdealLoadsAirSystem, Ideal, , ZIn, , , 50, 13, 0.015, 0.009, NoLimit, , , NoLimit, , , , , None, , None;"""
# Windows open when the room is over 24 C and the air outside is cooler, as in the fast model.
FREE_VENT = """ZoneVentilation:DesignFlowRate, Open, Z, AlwaysOn, AirChanges/Hour, , , , {ach}, Natural, 0, 1, 1, 0, 0, 0, 24, , 100, , 0, , -100, , 100, , 40;"""


def construction_block(e: dict) -> str:
    """Layers tuned to the stated U-values, with concrete inside so the thermal mass matches."""
    r_se_si = 0.04 + 0.13
    wall_r = 1 / e["u_wall"] - r_se_si
    roof_r = 1 / e["u_roof"] - (0.04 + 0.10)
    return f"""
Material:NoMass, Wall_Ins, MediumRough, {wall_r:.3f}, 0.9, 0.6, 0.6;
Material:NoMass, Roof_Ins, MediumRough, {roof_r:.3f}, 0.9, 0.6, 0.6;
Material, Slab, MediumRough, 0.10, 1.4, 2100, 900, 0.9, 0.6, 0.6;
Material, Gypsum, Smooth, 0.0125, 0.25, 900, 1000, 0.9, 0.5, 0.5;
Construction, ExtWall, Wall_Ins, Gypsum;
Construction, RoofC, Roof_Ins, Slab;
Construction, SlabC, Slab;
Construction, Party, Gypsum;
WindowMaterial:SimpleGlazingSystem, Glz, {e['u_window']}, {e['g_window'] * e['frame_factor']}, 0.6;
Construction, Win, Glz;
"""


def idf(azimuth_deg: float, top: bool, free: bool = False) -> str:
    e = ENVELOPE
    w, d, h = ROOM["width_m"], ROOM["depth_m"], ROOM["height_m"]
    z_base = 12.0
    win_w, sill, head = ROOM["window_w_m"], ROOM["sill_m"], ROOM["head_m"]
    w0 = (w - win_w) / 2
    # Local coordinates: the window wall faces -Y; the building north axis turns the whole room.
    north_axis = azimuth_deg - 180.0
    v = lambda *p: ",".join(f"{c:.3f}" for c in p)  # noqa: E731
    z0, z1 = z_base, z_base + h
    ceil_con = ("RoofC", "Outdoors", "", "SunExposed", "WindExposed") if top else (
        "SlabC", "Adiabatic", "", "NoSun", "NoWind")
    weekly = "Schedule:Constant, AlwaysOn, Any, 1;"
    gains_w = e["gains_w_m2"] * w * d
    area = w * d
    return f"""
Version, 26.2;
Building, Room, {north_axis:.1f}, City, 0.04, 0.4, FullInteriorAndExterior, 25, 6;
GlobalGeometryRules, UpperLeftCorner, CounterClockwise, Relative;
Timestep, 6;
SimulationControl, No, No, No, No, Yes;
RunPeriod, Year, 1, 1, , 12, 31, , Monday, No, No, No, Yes, Yes;
ScheduleTypeLimits, Any, , , Continuous;
{weekly}
Schedule:Constant, Heat, Any, {e['heat_c']};
Schedule:Constant, Cool, Any, {e['cool_c']};
Schedule:Constant, CtrlType, Any, 4;
{construction_block(e)}
Zone, Z;
Site:GroundTemperature:BuildingSurface, 13,13,13,13,13,13,13,13,13,13,13,13;
BuildingSurface:Detailed, South, Wall, ExtWall, Z, , Outdoors, , SunExposed, WindExposed, , 4,
  {v(0, 0, z1)}, {v(0, 0, z0)}, {v(w, 0, z0)}, {v(w, 0, z1)};
FenestrationSurface:Detailed, W1, Window, Win, South, , , , , 4,
  {v(w0, 0, z0 + head)}, {v(w0, 0, z0 + sill)}, {v(w0 + win_w, 0, z0 + sill)}, {v(w0 + win_w, 0, z0 + head)};
BuildingSurface:Detailed, East, Wall, Party, Z, , Adiabatic, , NoSun, NoWind, , 4,
  {v(w, 0, z1)}, {v(w, 0, z0)}, {v(w, d, z0)}, {v(w, d, z1)};
BuildingSurface:Detailed, North, Wall, Party, Z, , Adiabatic, , NoSun, NoWind, , 4,
  {v(w, d, z1)}, {v(w, d, z0)}, {v(0, d, z0)}, {v(0, d, z1)};
BuildingSurface:Detailed, West, Wall, Party, Z, , Adiabatic, , NoSun, NoWind, , 4,
  {v(0, d, z1)}, {v(0, d, z0)}, {v(0, 0, z0)}, {v(0, 0, z1)};
BuildingSurface:Detailed, Floor, Floor, SlabC, Z, , Adiabatic, , NoSun, NoWind, , 4,
  {v(0, 0, z0)}, {v(0, d, z0)}, {v(w, d, z0)}, {v(w, 0, z0)};
BuildingSurface:Detailed, Ceil, Roof, {ceil_con[0]}, Z, , {ceil_con[1]}, {ceil_con[2]}, {ceil_con[3]}, {ceil_con[4]}, , 4,
  {v(0, d, z1)}, {v(0, 0, z1)}, {v(w, 0, z1)}, {v(w, d, z1)};
OtherEquipment, Gains, None, Z, AlwaysOn, EquipmentLevel, {gains_w:.2f}, , , 0, 0.5, 0;
ZoneInfiltration:DesignFlowRate, Air, Z, AlwaysOn, AirChanges/Hour, , , , {e['air_changes']}, 1, 0, 0, 0;
{FREE_VENT.format(ach=e['vent_air_changes'] - e['air_changes']) if free else HVAC}
Output:Variable, *, Zone Ideal Loads Zone Sensible Heating Energy, Hourly;
Output:Variable, *, Zone Ideal Loads Zone Sensible Cooling Energy, Hourly;
Output:Variable, *, Zone Operative Temperature, Hourly;
Output:Variable, *, Enclosure Windows Total Transmitted Solar Radiation Energy, Hourly;
_area, {area};
""".replace(f"_area, {area};\n", "")


def run_free(azimuth: float, top: bool) -> float:
    """Operative hours over the adaptive limit in EnergyPlus, no heating or cooling, windows opened."""
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "in.idf").write_text(idf(azimuth, top, free=True))
        r = subprocess.run([str(EP_DIR / "energyplus"), "-w", str(EPW), "-d", str(td), "-r",
                            str(td / "in.idf")], capture_output=True, text=True)
        csv = td / "eplusout.csv"
        if not csv.exists():
            raise RuntimeError(((td / "eplusout.err").read_text() or r.stdout)[-1200:])
        lines = csv.read_text().splitlines()
        head = lines[0].split(",")
        col = next(i for i, h in enumerate(head) if "Zone Operative Temperature" in h)
        temps = np.array([float(ln.split(",")[col]) for ln in lines[1:8761]])
        out_c = np.array([r_["t"] for r_ in _rows()])
        return float((temps > adaptive_limit(out_c)).sum())


def run_ep(azimuth: float, top: bool) -> dict:
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "in.idf").write_text(idf(azimuth, top))
        t0 = time.perf_counter()
        r = subprocess.run([str(EP_DIR / "energyplus"), "-w", str(EPW), "-d", str(td), "-r",
                            str(td / "in.idf")], capture_output=True, text=True)
        el = time.perf_counter() - t0
        csv = td / "eplusout.csv"
        if not csv.exists():
            err = (td / "eplusout.err").read_text() if (td / "eplusout.err").exists() else r.stdout
            raise RuntimeError(err[-1500:])
        lines = csv.read_text().splitlines()
        head = lines[0].split(",")
        rows = np.array([[float(x or 0) for x in ln.split(",")[1:]] for ln in lines[1:8761]])
        col = {h: i - 1 for i, h in enumerate(head) if i}
        heat = next(i for h, i in col.items() if "Heating Energy" in h)
        cool = next(i for h, i in col.items() if "Cooling Energy" in h)
        sol = next(i for h, i in col.items() if "Transmitted Solar" in h)
        return {"seconds": el, "heating_kwh": rows[:, heat].sum() / 3.6e6,
                "cooling_kwh": rows[:, cool].sum() / 3.6e6,
                "window_sun_kwh": rows[:, sol].sum() / 3.6e6}


def main() -> None:
    cases = [(a, top) for top in (False, True) for a in (0, 90, 180, 270)]
    ref = []
    for a, top in cases:
        r = run_ep(a, top)
        r["over_hours"] = run_free(a, top)
        ref.append(r)
        print(f"E+ facing {a:3d} top={top}: heat {r['heating_kwh']:.0f} cool {r['cooling_kwh']:.0f}"
              f" sun {r['window_sun_kwh']:.0f} kWh, {r['seconds']:.1f} s", flush=True)
    tops = np.array([t for _, t in cases])
    areas = room_areas(tops, np.zeros(len(cases), dtype=bool))
    sky = load_solar_sky()
    vec = patch_vectors()
    masks = np.ones((len(cases), 146))
    normals = [(math.sin(math.radians(a)), math.cos(math.radians(a))) for a, _ in cases]
    t0 = time.perf_counter()
    win_sun, op_sun = window_sun(masks, normals, tops, sky, vec, areas)
    res = simulate(**areas, window_sun_w=win_sun, opaque_sun_w=op_sun)
    fast_s = time.perf_counter() - t0
    table = []
    for i, ((a, top), r) in enumerate(zip(cases, ref, strict=True)):
        table.append({"facing": a, "top": top, "ep_heat": r["heating_kwh"],
                      "fast_heat": float(res["heating_kwh"][i]), "ep_cool": r["cooling_kwh"],
                      "fast_cool": float(res["cooling_kwh"][i]), "ep_sun": r["window_sun_kwh"],
                      "fast_sun": float(win_sun[i].sum() / 1000.0),
                      "ep_over": r["over_hours"], "fast_over": float(res["over_hours"][i])})
    def err(k):
        e = [t[f"fast_{k}"] - t[f"ep_{k}"] for t in table]
        base = np.mean([t[f"ep_{k}"] for t in table])
        return {"mean_abs": float(np.abs(e).mean()), "bias": float(np.mean(e)),
                "mean_abs_share": float(np.abs(e).mean() / base)}
    worst = {k: max(abs(t[f"fast_{k}"] - t[f"ep_{k}"]) / t[f"ep_{k}"] for t in table)
             for k in ("heat", "cool", "over")}
    total_ep = [t["ep_heat"] + t["ep_cool"] for t in table]
    total_fast = [t["fast_heat"] + t["fast_cool"] for t in table]
    out = {"adapter_version": ADAPTER_VERSION, "fingerprint": reference_fingerprint("energy"), "worst_room": worst, "cases": table, "ep_seconds_each": float(np.mean([r["seconds"] for r in ref])),
           "fast_seconds_all": fast_s, "heating": err("heat"), "cooling": err("cool"),
           "sun": err("sun"), "overheating": err("over"),
           "rank_corr_total": float(np.corrcoef(np.argsort(np.argsort(total_ep)),
                                                np.argsort(np.argsort(total_fast)))[0, 1]),
           "envelope": ENVELOPE, "limit_summer_c": float(np.nanmax(adaptive_limit(np.full(8760, 25.0))))}
    (ROOT / "evals" / "energy_bench.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: v for k, v in out.items() if k not in ("cases", "envelope")}, indent=1))
    for t in table:
        print({k: (round(v) if isinstance(v, float) else v) for k, v in t.items()})


if __name__ == "__main__":
    main()
