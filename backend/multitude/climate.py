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
from functools import lru_cache
from statistics import mean

from .data.nyc import ROOT

CLIMATE_DIR = ROOT / "data" / "climate"
EPW = CLIMATE_DIR / "USA_NY_New.York-J.F.Kennedy.Intl.AP.744860_TMY3.epw"
ADAPTER_VERSION = "climate/0.2.0"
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
                        "ghi": float(row[13]), "wdir": float(row[20]), "wspd": float(row[21])})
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
