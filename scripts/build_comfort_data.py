"""One-off: outdoor comfort (UTCI) for each hour of the weather file and the indoor comfort zones of
the psychrometric chart, both from pythermalcomfort (MIT), stored for the app.

The library's compiled dependency has no current build for Intel Macs, so this runs in a side
environment and the app reads the stored result:

  uv run --no-project --python 3.12 --with pythermalcomfort --with numba==0.61.2 \
      --with llvmlite==0.44.0 python scripts/build_comfort_data.py

Writes data/climate/comfort_jfk.json.
"""

import csv
import json
from pathlib import Path

import numpy as np
import pythermalcomfort
from pythermalcomfort.models import pmv_ppd_ashrae, utci

ROOT = Path(__file__).resolve().parents[1]
EPW = ROOT / "data/climate/USA_NY_New.York-J.F.Kennedy.Intl.AP.744860_TMY3.epw"

rows = list(csv.reader(EPW.open()))[8:]
t = np.array([float(r[6]) for r in rows])
rh = np.array([float(r[8]) for r in rows])
wind = np.clip(np.array([float(r[21]) for r in rows]), 0.5, 17.0)
# In the shade: radiant temperature equal to air temperature. UTCI reads wind at 10 m, as the file does.
out = utci(tdb=t, tr=t, v=wind, rh=rh, limit_inputs=False)
values = np.asarray(out["utci"] if isinstance(out, dict) else out.utci, dtype=float)


def pmv(tdb, rh_, clo):
    r = pmv_ppd_ashrae(tdb=tdb, tr=tdb, vr=0.1, rh=rh_, met=1.1, clo=clo, limit_inputs=False)
    return float(r["pmv"] if isinstance(r, dict) else r.pmv)


def edge(rh_, clo, target):
    lo, hi = 5.0, 40.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if pmv(mid, rh_, clo) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


zones = {}
for name, clo in (("summer", 0.5), ("winter", 1.0)):
    lines = {"rh": [], "cold_c": [], "warm_c": []}
    for rh_ in (10, 20, 30, 40, 50, 60, 70, 80, 90):
        lines["rh"].append(rh_)
        lines["cold_c"].append(round(edge(rh_, clo, -0.5), 2))
        lines["warm_c"].append(round(edge(rh_, clo, 0.5), 2))
    zones[name] = {"clo": clo, **lines}

(ROOT / "data/climate/comfort_jfk.json").write_text(json.dumps({
    "tool": f"pythermalcomfort {pythermalcomfort.__version__}",
    "utci_shade_c": [round(float(x), 1) for x in values],
    "pmv_zones": zones,
    "pmv_settings": "PMV -0.5 to +0.5, metabolic rate 1.1 met, air speed 0.1 m/s, radiant = air",
}))
print(values.min(), values.max(), zones["summer"]["warm_c"], zones["winter"]["cold_c"])
