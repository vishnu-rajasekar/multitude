"""Passive design and external wall system (EWS) strategy catalogue.

Every rule is an inspectable record: conditions -> action -> mechanism -> required check.
A rule says what Multitude actually calculated and what it did not. "pass" here means "the
conditions for suggesting this strategy are met", never "this strategy performs".

Climate inputs are declared, not computed from a weather file in the pilot.
"""

from __future__ import annotations

import time
from datetime import datetime

from .contracts import Declared, DesignOption, Finding, StudyRun
from .solar import TZ, sun_position

ADAPTER_VERSION = "strategies/0.3.0"
RULES_VERSION = "rules/0.3.0"

CLIMATE = {
    "koppen": Declared(
        value=None, unit="class Cfa",
        source="Koppen-Geiger 1991-2020 (Beck et al. 2023) places coastal NYC in Cfa, near the "
               "Dfa boundary. Read from the published map, not from the raster in this pilot."),
    "iecc_zone": Declared(
        value=None, unit="zone 4A",
        source="IECC / ASHRAE 169 county list: Kings County, NY is climate zone 4A "
               "(mixed-humid). Not rechecked in this session."),
}

# Metric keys the rules read. The study graph hashes only these, so a change elsewhere in the
# metrics (for example the average home size) does not make strategies stale.
METRIC_KEYS = ("facade_N", "facade_E", "facade_S", "facade_W", "court_hw", "court_width",
               "coverage", "max_height")
CHECK_KEYS = ("depth",)
SOLAR_KEYS = ("sun2h_mar21", "sun2h_dec21", "facade_sun_S_jun21", "facade_sun_S_dec21",
              "facade_sun_E_jun21", "facade_sun_W_jun21")


def weather_used() -> dict:
    """The weather-file values the rules read (the study graph hashes exactly these)."""
    from .climate import summary

    c = summary()
    return {k: c[k] for k in ("ventilation_hours", "ventilation_share", "summer_daily_range_k",
                              "summer_cool_night_share", "heating_degree_days_18")} | {
        "wind_summer": c["wind_summer"]["prevailing"],
        "wind_summer_ms": c["wind_summer"]["mean_speed_ms"],
        "source_sha256": c["source"]["sha256"]}


def _noon_altitudes(lat: float, lon: float) -> dict[str, float]:
    out = {}
    for key, d in (("jun21", (6, 21)), ("dec21", (12, 21))):
        best = max(
            sun_position(datetime(2026, d[0], d[1], h, m, tzinfo=TZ), lat, lon)[1]
            for h in range(11, 14) for m in range(0, 60, 5))
        out[key] = best
    return out


def run_strategies(option: DesignOption, metrics: dict, checks: dict, solar: dict,
                   lat: float, lon: float, input_hash: str) -> StudyRun:
    t0 = time.perf_counter()
    f: list[Finding] = []
    noon = _noon_altitudes(lat, lon)
    fac = {k: metrics.get(f"facade_{k}") or 0.0 for k in "NESW"}
    total = sum(fac.values()) or 1.0

    def add(**kw):
        f.append(Finding(rule_version=RULES_VERSION, **kw))

    if not option.generated:
        return StudyRun(study="strategies", adapter_version=ADAPTER_VERSION, option_id=option.id,
                        input_hash=input_hash, exec_state="ok",
                        runtime_ms=(time.perf_counter() - t0) * 1000,
                        assumptions=["No option geometry, so no strategies were evaluated."])

    def hrs(key):
        v = solar.get(key)
        return "not calculated" if v is None else f"{v:.1f} h"

    # R1 South overhangs ---------------------------------------------------------------
    s_jun = solar.get("facade_sun_S_jun21")
    add(rule_id="R1-south-overhang", title="Horizontal shading on south facades",
        applies="not_applicable" if fac["S"] == 0 else ("unassessed" if s_jun is None else
                                                        ("pass" if s_jun >= 3 else "fail")),
        target="S facades",
        conditions=[f"South-facing facade area {fac['S']:.0f} m2 ({fac['S'] / total:.0%})",
                    f"Sun on south walls: {hrs('facade_sun_S_jun21')} on 21 Jun, "
                    f"{hrs('facade_sun_S_dec21')} on 21 Dec (calculated, with context). "
                    "Suggested when summer sun is at least 3 h.",
                    f"Noon sun altitude {noon['jun21']:.0f} deg on 21 Jun, "
                    f"{noon['dec21']:.0f} deg on 21 Dec (calculated)"],
        missing_inputs=["Overheating or cooling-load study"],
        action="Overhangs, balconies or canopies over south windows, sized so the summer noon "
               "sun is blocked and the winter sun reaches the room.",
        mechanism="High summer sun is intercepted by a horizontal projection; low winter sun "
                  "passes under it. A projection of depth D shades a window of height "
                  f"about D x tan({noon['jun21']:.0f} deg) at summer noon.",
        calculated="Sun altitudes at solar noon, south facade area, and direct sun hours on the "
                   "south walls with context.",
        next_check="An overheating check for south-facing homes.",
        source="Passive solar shading principle, e.g. yourhome.gov.au/passive-design/shading "
               "(southern hemisphere guide: read north as south).")

    # R2 East / west fins -----------------------------------------------------------
    ew = fac["E"] + fac["W"]
    ew_sun = [v for v in (solar.get("facade_sun_E_jun21"), solar.get("facade_sun_W_jun21"))
              if v is not None]
    add(rule_id="R2-east-west-screens", title="Vertical fins or adjustable screens east and west",
        applies="not_applicable" if ew <= 0.25 * total else (
            "unassessed" if not ew_sun else ("pass" if max(ew_sun) >= 3 else "fail")),
        target="E and W facades",
        conditions=[f"East + west facade area {ew:.0f} m2 ({ew / total:.0%} of facade)",
                    f"Sun on east walls {hrs('facade_sun_E_jun21')}, west walls "
                    f"{hrs('facade_sun_W_jun21')} on 21 Jun (calculated, with context). "
                    "Suggested when either gets at least 3 h.",
                    "Morning and afternoon sun is low, so horizontal overhangs do little"],
        missing_inputs=["Views and privacy requirements"],
        action="Vertical fins, deep reveals or operable external screens on east and west "
               "windows; keep glazing ratios moderate.",
        mechanism="Low-angle sun from the east or west is blocked by vertical elements angled "
                  "toward it; operable screens keep views when the sun is elsewhere.",
        calculated="Facade area by facing and direct sun hours on east and west walls.",
        next_check="Glare and overheating check for west-facing homes in summer.",
        source="Standard shading geometry; see IEA SHC Task 63 solar planning guidance.")

    # R3 Court as sunny shared space -----------------------------------------------
    if option.family == "court":
        s2 = solar.get("sun2h_mar21")
        hw = metrics.get("court_hw")
        ok = s2 is not None and s2 >= 0.5
        add(rule_id="R3-court-sun", title="Court as a sunny shared space",
            applies="unassessed" if s2 is None else ("pass" if ok else "fail"), target="court",
            conditions=[f"Open ground with 2 h+ sun on 21 Mar: "
                        f"{'unknown' if s2 is None else f'{s2:.0%}'} (calculated)",
                        f"Court height / width: {'open court' if hw is None else f'{hw:.2f}'}"],
            missing_inputs=["Wind and ventilation in the court", "Access and use of the court"],
            action="Keep the court as a planted shared space."
            if ok else "Lower the south wing (step roof) or open a passage on the south side, "
                       "then rerun the solar study.",
            mechanism="Sun reaching the court floor depends on the height of the wing to its "
                      "south and the court width.",
            calculated="Clear-sky direct sun hours on a 2 m grid with context.",
            next_check="Repeat for 21 Jun and 21 Dec; test plausible context height changes.",
            source="UK BRE 209 amenity guideline used as a screen; not an NYC rule.")

    # R4 Natural ventilation / dual aspect --------------------------------------------
    depth = checks.get("depth")
    w = weather_used()
    add(rule_id="R4-cross-ventilation", title="Dual-aspect homes with cross ventilation",
        applies="unassessed" if depth is None else depth, target="whole option",
        conditions=["Floorplate depth screen: "
                    f"{'not run' if depth is None else depth} (rule of thumb, 14 m)",
                    f"Outdoor air usable for ventilation {w['ventilation_hours']:.0f} h a year "
                    f"({w['ventilation_share']:.0%}): 18 to 26 C, dew point 17 C or less "
                    "(calculated from TMY3)",
                    f"Summer wind mostly from {w['wind_summer']}, "
                    f"{w['wind_summer_ms']:.1f} m/s mean at the airport (calculated)"],
        missing_inputs=["Street noise and air quality", "Window opening and security strategy",
                        "Wind at the site (the airport is open; streets slow the wind)"],
        action="Plan homes through the depth of the wing so most have two aspects; put larger "
               f"openings on the {w['wind_summer']}-facing side for summer breezes.",
        mechanism="Wind pressure difference across a shallow plan drives air through openings "
                  "on opposite facades.",
        calculated="Mass depth from geometry; ventilation hours and summer wind from the TMY3 "
                   "weather file.",
        next_check="Opening areas per home and a single-zone ventilation estimate.",
        source="Common rule of thumb for naturally ventilated housing (about 12 to 14 m); "
               "NREL TMY3 New York JFK.")

    # R5 Thermal mass -----------------------------------------------------------------
    rng, cool = w["summer_daily_range_k"], w["summer_cool_night_share"]
    ok = rng >= 6 and cool >= 0.3
    add(rule_id="R5-exposed-thermal-mass", title="Exposed thermal mass inside the insulation",
        applies="pass" if ok else "fail", target="floors and internal walls",
        conditions=[f"Summer daily temperature range {rng:.1f} K (calculated from TMY3). Mass "
                    "helps most above about 10 K, somewhat from 6 K.",
                    f"Summer night hours below 20 C: {cool:.0%} (calculated). Night flushing "
                    "needs cool nights; suggested when at least 30%."],
        missing_inputs=["Structural system (concrete or timber)", "Night ventilation openings",
                        "Internal heat gains"],
        action="Expose concrete soffits or masonry internal walls, with insulation outside the "
               "mass, and plan secure night ventilation." if ok else
               "Do not rely on passive night flushing: summer nights are mostly too warm. Mass "
               "can still steady temperatures if paired with mechanical night cooling or "
               "ceiling fans; check before choosing a heavy structure for this reason.",
        mechanism="Mass absorbs heat in the day and releases it at night, smoothing peaks. It "
                  "only helps if the stored heat can be flushed out at night.",
        calculated="Summer daily range and cool night hours from the NREL TMY3 JFK file.",
        next_check="A simple hourly model of one top-floor home with and without exposed mass.",
        source="Diurnal range rule of thumb (e.g. Givoni, Climate Considerations in Building "
               "and Urban Design, 1998); yourhome.gov.au/passive-design/thermal-mass")

    # R6 Trombe wall -----------------------------------------------------------------
    s_dec = solar.get("facade_sun_S_dec21")
    hdd = w["heating_degree_days_18"]
    add(rule_id="R6-trombe-wall", title="Trombe wall on south facade",
        applies="not_applicable" if fac["S"] == 0 else (
            "unassessed" if s_dec is None else ("pass" if hdd >= 2000 and s_dec >= 3 else "fail")),
        target="S facades",
        conditions=[f"Heating degree days (18 C) {hdd:.0f} (calculated from TMY3); "
                    "heating-led above about 2,000",
                    f"South facade area {fac['S']:.0f} m2",
                    f"Winter sun on south walls: {hrs('facade_sun_S_dec21')} on 21 Dec "
                    "(calculated, with context). Suggested when at least 3 h."],
        missing_inputs=["Heating demand of the homes behind the wall", "Summer overheating control",
                        "Conflict with windows of homes"],
        action="Worth testing on south walls with few windows (stair cores, gables), with "
               "summer venting and shading." if (hdd >= 2000 and (s_dec or 0) >= 3) else
               "Not suggested: winter sun on the south walls is too short, or heating need is low.",
        mechanism="Dark mass wall behind glazing stores winter solar gain and releases it to "
                  "the room later in the day.",
        calculated="South facade area and winter sun hours on south walls.",
        next_check="A heating-demand estimate from an NYC weather file.",
        source="IEA SHC Task 63 passive solar systems overview.")

    # R7 Glazing ratio starting points by facing (EWS) ---------------------------------
    wwr = {"N": 0.25, "E": 0.30, "S": 0.40, "W": 0.30}
    glaz = {k: fac[k] * wwr[k] for k in "NESW"}
    add(rule_id="R7-ews-glazing-by-facing", title="External wall: glazing ratio by facing",
        applies="pass", target="all facades",
        conditions=[f"{k}: {fac[k]:.0f} m2 facade x {wwr[k]:.0%} = {glaz[k]:.0f} m2 glazing"
                    for k in "NESW"],
        missing_inputs=["Daylight study", "Energy model", "Fire and acoustic requirements",
                        "Code compliance (NYC Energy Conservation Code) not assessed"],
        action="Start the external wall with an insulated rainscreen or masonry cavity wall, "
               "more glazing to the south with shading, less to the north.",
        mechanism="Balances winter solar gain, daylight and heat loss by orientation.",
        calculated="Facade areas by facing (geometric) x declared starting ratios.",
        next_check="Daylight and energy study per facade, then confirm against the energy code.",
        source="Designer rule of thumb for early concept; values are declared starting points.")

    return StudyRun(
        study="strategies", adapter_version=ADAPTER_VERSION, option_id=option.id,
        input_hash=input_hash, exec_state="ok", runtime_ms=(time.perf_counter() - t0) * 1000,
        findings=f,
        assumptions=[f"{k}: {v.unit}. {v.source}" for k, v in CLIMATE.items()],
    )
