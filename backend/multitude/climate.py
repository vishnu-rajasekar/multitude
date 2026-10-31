"""Climate summary from a typical-year weather file (EPW), for the climate-based strategy rules.

Source: NREL TMY3 for New York JFK airport (U.S. DOE EnergyPlus weather library), about 5 km
from the East New York lots. A typical year built from 1991-2005 observations: it describes the
usual climate, not extremes or the future. Every number here is calculated from that file.

Definitions (stated so the numbers can be checked):
  daily range          daily max minus daily min dry-bulb temperature, averaged over the days
  degree days          sum over days of max(0, 18 C - daily mean) (heating) and
                       max(0, daily mean - 18 C) (cooling)
  ventilation hours    hours with outdoor air between 18 and 26 C and dew point at or below 17 C:
                       air that is comfortable to bring indoors without heating, cooling or
                       drying. A screen, not a comfort model.
  cool night hours     June to August, 22:00 to 06:00, hours below 20 C: when night flushing
                       can take heat out of exposed thermal mass
"""

from __future__ import annotations

import csv
import json
import math
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from statistics import mean

from .data.nyc import ROOT

CLIMATE_DIR = ROOT / "data" / "climate"
EPW = CLIMATE_DIR / "USA_NY_New.York-J.F.Kennedy.Intl.AP.744860_TMY3.epw"
ADAPTER_VERSION = "climate/0.3.0"
SECTORS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW",
           "NW", "NNW"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _rows() -> list[dict]:
    out = []
    with EPW.open(newline="") as f:
        r = csv.reader(f)
        for i, row in enumerate(r):
            if i < 8:
                continue
            out.append({"month": int(row[1]), "day": int(row[2]), "hour": int(row[3]),
                        "t": float(row[6]), "dew": float(row[7]), "rh": float(row[8]),
                        "ghi": float(row[13]), "wdir": float(row[20]), "wspd": float(row[21]),
                        "p": float(row[9])})
    return out


def _wind(rows: list[dict]) -> dict:
    counts = [0] * 16
    speeds = []
    for r in rows:
        if r["wspd"] > 0.5:
            counts[int(((r["wdir"] % 360) + 11.25) // 22.5) % 16] += 1
            speeds.append(r["wspd"])
    k = max(range(16), key=lambda i: counts[i])
    return {"prevailing": SECTORS[k], "share": counts[k] / max(1, sum(counts)),
            "mean_speed_ms": mean(speeds) if speeds else None}


@lru_cache(maxsize=1)
def summary() -> dict:
    rows = _rows()
    header = EPW.read_text().splitlines()[0].split(",")
    days: dict[tuple[int, int], list[float]] = {}
    for r in rows:
        days.setdefault((r["month"], r["day"]), []).append(r["t"])
    monthly = []
    for m in range(1, 13):
        ds = [v for (mm, _), v in days.items() if mm == m]
        monthly.append({"month": MONTHS[m - 1], "mean_c": mean(t for d in ds for t in d),
                        "mean_max_c": mean(max(d) for d in ds),
                        "mean_min_c": mean(min(d) for d in ds)})
    hdd = sum(max(0.0, 18 - mean(v)) for v in days.values())
    cdd = sum(max(0.0, mean(v) - 18) for v in days.values())
    summer = [v for (m, _), v in days.items() if m in (6, 7, 8)]
    vent = [r for r in rows if 18 <= r["t"] <= 26 and r["dew"] <= 17]
    # EPW hours are numbered by when they end (hour 1 is 00:00 to 01:00), so 22:00 to 06:00 is
    # hours 23, 24 and 1 to 6: eight hours a night (review round 4 found hour 22 counted too).
    nights = [r for r in rows if r["month"] in (6, 7, 8) and (r["hour"] >= 23 or r["hour"] <= 6)]
    return {
        "adapter_version": ADAPTER_VERSION,
        "station": f"{header[1]} ({header[4]}, WMO {header[5]})",
        "lat": float(header[6]), "lon": float(header[7]),
        "source": json.loads((CLIMATE_DIR / "sources.json").read_text())[0],
        "annual_mean_c": mean(r["t"] for r in rows),
        "monthly": monthly,
        "summer_daily_range_k": mean(max(d) - min(d) for d in summer),
        "heating_degree_days_18": hdd,
        "cooling_degree_days_18": cdd,
        "hours_above_26c": sum(1 for r in rows if r["t"] > 26),
        "hours_below_0c": sum(1 for r in rows if r["t"] < 0),
        "ventilation_hours": len(vent),
        "ventilation_share": len(vent) / len(rows),
        "summer_cool_night_share": sum(1 for r in nights if r["t"] < 20) / max(1, len(nights)),
        "wind_summer": _wind([r for r in rows if r["month"] in (6, 7, 8)]),
        "wind_winter": _wind([r for r in rows if r["month"] in (12, 1, 2)]),
        "annual_ghi_kwh_m2": sum(r["ghi"] for r in rows) / 1000,
    }


def _humidity_ratio(t_c: float, rh: float, p_pa: float) -> float:
    """Kilograms of water per kilogram of dry air (Magnus formula for saturation pressure)."""
    es = 610.94 * math.exp(17.625 * t_c / (t_c + 243.04))
    e = es * rh / 100.0
    return 0.622 * e / (p_pa - e)


@lru_cache(maxsize=8)
def charts(lat: float, lon: float) -> dict:
    """Everything the climate diagrams draw. Sun geometry is for the lot; weather is the file's.

    Times are local standard time, as in the weather file (no daylight saving), so each hour's sun
    dot sits at the middle of the hour the file's row describes.
    """
    from .solar import sun_position

    tz = timezone(timedelta(hours=-5))
    rows = _rows()
    comfort = json.loads((CLIMATE_DIR / "comfort_jfk.json").read_text())
    hours = []
    start = datetime(2026, 1, 1, tzinfo=tz)
    for i, r in enumerate(rows):
        az, alt = sun_position(start + timedelta(hours=i, minutes=30), lat, lon)
        if alt > 0:
            hours.append([round(az, 1), round(alt, 1), r["t"], r["month"], r["day"], r["hour"],
                          round(r["ghi"])])
    arcs = []
    for m in range(1, 13):
        pts = []
        for k in range(0, 24 * 6 + 1):
            at = datetime(2026, m, 21, tzinfo=tz) + timedelta(minutes=10 * k)
            az, alt = sun_position(at, lat, lon)
            if alt > -0.5:
                pts.append([round(az, 1), round(max(alt, 0.0), 1)])
        arcs.append({"month": MONTHS[m - 1], "points": pts})
    analemmas = []
    for clock in range(5, 20):
        pts = []
        for d in range(0, 366, 7):
            at = datetime(2026, 1, 1, clock, tzinfo=tz) + timedelta(days=d)
            az, alt = sun_position(at, lat, lon)
            pts.append([round(az, 1), round(alt, 1)])
        if any(p[1] > 0 for p in pts):
            analemmas.append({"hour": clock, "points": pts})
    speed_edges = [0.5, 2, 4, 6, 8, 100]
    def rose(sel):
        out = [[0] * (len(speed_edges) - 1) for _ in range(16)]
        calm = 0
        for r in sel:
            if r["wspd"] <= speed_edges[0]:
                calm += 1
                continue
            s = int(((r["wdir"] % 360) + 11.25) // 22.5) % 16
            b = next(i for i in range(len(speed_edges) - 1) if r["wspd"] <= speed_edges[i + 1])
            out[s][b] += 1
        return {"sectors": out, "calm": calm, "hours": len(sel)}
    return {
        "lat": lat, "lon": lon, "station": summary()["station"],
        "sun_hours": hours, "arcs": arcs, "analemmas": analemmas,
        "wind": {"speed_edges": speed_edges, "sectors": SECTORS,
                 "year": rose(rows),
                 "summer": rose([r for r in rows if r["month"] in (6, 7, 8)]),
                 "winter": rose([r for r in rows if r["month"] in (12, 1, 2)])},
        "year": {
            "temperature_c": [r["t"] for r in rows],
            "humidity_pct": [r["rh"] for r in rows],
            "solar_w_m2": [r["ghi"] for r in rows],
            "wind_ms": [r["wspd"] for r in rows],
            "utci_shade_c": comfort["utci_shade_c"],
        },
        "psychro": {
            "points": [[r["t"], round(_humidity_ratio(r["t"], r["rh"], r["p"]) * 1000, 2)]
                       for r in rows],
            "rh_lines": [{"rh": rh,
                          "points": [[t, round(_humidity_ratio(t, rh, 101325.0) * 1000, 2)]
                                               for t in range(-20, 41, 2)]}
                         for rh in (20, 40, 60, 80, 100)],
            "zones": {k: {"clo": z["clo"],
                          "polygon": [[c, round(_humidity_ratio(c, h, 101325.0) * 1000, 2)]
                                      for c, h in zip(z["cold_c"], z["rh"], strict=True)]
                          + [[c, round(_humidity_ratio(c, h, 101325.0) * 1000, 2)]
                             for c, h in reversed(list(zip(z["warm_c"], z["rh"], strict=True)))]}
                      for k, z in comfort["pmv_zones"].items()},
            "settings": comfort["pmv_settings"], "tool": comfort["tool"],
        },
    }
