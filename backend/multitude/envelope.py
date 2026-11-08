"""The envelope: facade systems, window types and what they let through.

Four facade systems (after *Modern Construction Envelopes*, Watts, chapters noted), each a generic
build-up of layers, outside to inside; four window frames and three glazings. From them:

- **Wall U-value** by ISO 6946: layer resistances plus surface resistances. A well-ventilated
  cavity and everything outside it are left out, and the outside surface taken as still air
  (ISO 6946 5.3.4). Ties and fixings through the insulation add a correction (ISO 6946 Annex D).
- **Window U-value** by ISO 10077-1: glass, frame and the glass edge (spacer) weighed by area and
  length, Uw = (Ag Ug + Af Uf + lg psi_g) / Aw, for each window the layout draws.
- **Curtain wall U-value** by ISO 12631 (EN 13947), component method: vision glass, spandrel panels,
  mullions, transoms and the joints between them, with the values from the user's ABECE course
  (Politecnico di Milano, 2021: a Schueco FW 60+ facade modelled in THERM).
- **Condensation and mould at the coldest junctions** by ISO 13788: the temperature factor fRsi of
  each junction against the factor the coldest month needs. Junction factors come from the same
  THERM work, so they exist only for the aluminium window and the curtain wall; other junctions
  are "not assessed", not passed.

Values are declared starting points with their sources, not a product's data sheet.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from .windows import CLEAR_M, STOREY_M, WIDTH_M, windows

ENVELOPE_VERSION = "envelope/0.1.0"

System = Literal["rainscreen", "curtain_wall", "masonry_cavity", "precast"]
Frame = Literal["aluminium", "pvc", "timber", "steel"]
Glass = Literal["double_solar", "double_low_e", "triple"]

R_SI, R_SE = 0.13, 0.04  # ISO 6946 Table 1, horizontal heat flow
R_SI_MOULD = 0.25  # ISO 13788: inside surface resistance for opaque parts, mould and condensation
R_SI_MOULD_GLASS = 0.13


@dataclass(frozen=True)
class Layer:
    name: str
    d_m: float
    lam: float | None  # W/mK; None: a resistance is given instead
    r: float | None = None  # m2K/W, for air layers
    vented: bool = False  # outside a well-ventilated cavity: not counted (ISO 6946 5.3.4)
    hatch: str = "solid"


# Design conductivities: ISO 10456 Table 3 and CIBSE Guide A Table 3.38 typical values; the
# insulation panel (0.035) is the value used in the ABECE THERM models.
L = {
    "aluminium": 160.0,
    "steel": 50.0,
    "stainless": 17.0,
    "concrete": 2.3,  # reinforced, 2% steel (ISO 10456)
    "block": 0.51,  # medium-weight concrete block, 1400 kg/m3 (CIBSE)
    "brick": 0.77,  # outer leaf, exposed (CIBSE)
    "mineral_wool": 0.035,
    "pir": 0.022,
    "xps": 0.034,
    "plaster": 0.57,  # gypsum plaster, 1300 kg/m3 (ISO 10456)
    "plasterboard": 0.25,
}


@dataclass(frozen=True)
class Fixing:
    """Fasteners through the insulation layer (ISO 6946 Annex D)."""

    what: str
    per_m2: float
    diameter_m: float
    lam: float
    through: str  # the insulation layer they cross


@dataclass(frozen=True)
class SystemSpec:
    label: str
    source: str
    layers: tuple[Layer, ...]
    fixing: Fixing | None = None
    extra_du: float = 0.0  # declared point bridges not covered by Annex D (brackets)
    extra_du_note: str = ""


SYSTEMS: dict[str, SystemSpec] = {
    "rainscreen": SystemSpec(
        "Rainscreen",
        "Metal or terracotta rainscreen on brackets over insulation and a concrete backing wall "
        "(Modern Construction Envelopes 1.4 Metal rainscreens, 4.5 Terracotta rainscreens).",
        (
            Layer("Rainscreen panel, 4 mm aluminium", 0.004, L["aluminium"], vented=True,
                  hatch="metal"),
            Layer("Ventilated cavity", 0.05, None, r=0.0, vented=True, hatch="air"),
            Layer("Mineral wool", 0.16, L["mineral_wool"], hatch="wool"),
            Layer("Reinforced concrete wall", 0.2, L["concrete"], hatch="concrete"),
            Layer("Gypsum plaster", 0.015, L["plaster"], hatch="plaster"),
        ),
        extra_du=0.06,
        extra_du_note="Aluminium brackets with isolating pads, about 2 a square metre at about "
        "0.03 W/K each: a declared allowance, typical of published bracket point values.",
    ),
    "curtain_wall": SystemSpec(
        "Curtain wall",
        "Unitised or stick aluminium curtain wall, vision glass and insulated spandrel panels "
        "(Modern Construction Envelopes 2.1 Stick glazing, 2.2 Unitised glazing); values from "
        "the ABECE THERM model of a Schueco FW 60+ facade.",
        (
            Layer("Spandrel: glass or metal skin", 0.008, 1.0, hatch="glass"),
            Layer("Insulated spandrel panel", 0.045, L["mineral_wool"], hatch="wool"),
            Layer("Aluminium back pan", 0.002, L["aluminium"], hatch="metal"),
        ),
    ),
    "masonry_cavity": SystemSpec(
        "Masonry cavity",
        "Brick outer leaf, residual cavity, rigid insulation on a block inner leaf "
        "(Modern Construction Envelopes 4.2 Masonry cavity walls: brick).",
        (
            Layer("Brick outer leaf", 0.1025, L["brick"], hatch="brick"),
            Layer("Residual cavity (weep holes only)", 0.05, None, r=0.18, hatch="air"),
            Layer("PIR insulation", 0.1, L["pir"], hatch="foam"),
            Layer("Concrete block inner leaf", 0.14, L["block"], hatch="block"),
            Layer("Gypsum plaster", 0.013, L["plaster"], hatch="plaster"),
        ),
        # Ties at 450 mm across and 900 mm up, as the book shows: about 2.5 a square metre.
        fixing=Fixing("stainless steel wall ties, 4 mm", 2.5, 0.004, L["stainless"],
                      "PIR insulation"),
    ),
    "precast": SystemSpec(
        "Precast concrete",
        "Storey-height insulated sandwich panel: concrete facing, insulation, structural "
        "concrete inside (Modern Construction Envelopes 3.2 Storey height precast panels).",
        (
            Layer("Concrete facing", 0.07, L["concrete"], hatch="concrete"),
            Layer("XPS insulation", 0.14, L["xps"], hatch="foam"),
            Layer("Structural concrete", 0.15, L["concrete"], hatch="concrete"),
        ),
        fixing=Fixing("stainless steel panel connectors, 8 mm", 4.0, 0.008, L["stainless"],
                      "XPS insulation"),
    ),
}


@dataclass(frozen=True)
class FrameSpec:
    label: str
    uf: float
    psi_g: float
    width_m: float  # projected frame width around the glass
    source: str


FRAMES: dict[str, FrameSpec] = {
    "aluminium": FrameSpec(
        "Aluminium, thermally broken", 2.1, 0.106, 0.12,
        "ABECE THERM model of a Schueco AWS 70.HI window: frame Uf 1.95 to 2.43 (mean 2.1), "
        "frame-glass psi 0.104 to 0.107, projected frame 0.10 to 0.16 m.",
    ),
    "pvc": FrameSpec(
        "PVC-U, three chambers", 2.0, 0.06, 0.12,
        "ISO 10077-1 Table F.1 (three hollow chambers) and Table G.2 (thermally improved spacer, "
        "low-e glass).",
    ),
    "timber": FrameSpec(
        "Timber, softwood 68 mm", 1.6, 0.06, 0.12,
        "Declared: about where ISO 10077-1 Figure F.2 puts a 68 mm softwood frame; psi from "
        "Table G.2 (thermally improved spacer, low-e glass).",
    ),
    "steel": FrameSpec(
        "Steel, slim, no thermal break", 7.0, 0.05, 0.06,
        "ISO 10077-1 Annex H (metal without thermal break, Uf 7.0) and Table G.1 (low-e glass).",
    ),
}


@dataclass(frozen=True)
class GlassSpec:
    label: str
    ug: float
    g: float
    vt: float  # visible light transmittance
    source: str


GLASSES: dict[str, GlassSpec] = {
    "double_solar": GlassSpec(
        "Double, solar control", 1.0, 0.35, 0.70,
        "ABECE: Pilkington Suncool 70/35 outer, 16 mm argon, Optitherm inner (Ug 1.0 from the "
        "maker; 70/35 is its light and solar transmittance).",
    ),
    "double_low_e": GlassSpec(
        "Double, low-e", 1.1, 0.60, 0.78,
        "Declared typical: 4-16 argon-4 with one soft low-e coating.",
    ),
    "triple": GlassSpec(
        "Triple, low-e", 0.6, 0.50, 0.70,
        "Declared typical: 4-12 argon-4-12 argon-4 with two low-e coatings.",
    ),
}

# The ABECE curtain wall, one module of 4.176 m2 (THERM, Schueco FW 60+): areas and values as
# modelled. Ucw for that module came out at 1.91 W/m2K.
CW = {
    "module_m2": 4.176,
    "transom_m2": 0.216, "mullion_m2": 0.2088,
    "uf_transom": 2.0349, "uf_mullion": 3.01,
    "u_spandrel": 0.721662,
    # Joint psi values (glass-glass and glass-spandrel at transoms and mullions) and the screws,
    # in W/mK, with their lengths in the module in metres.
    "joints": [(1.14, 0.258156), (2.28, 0.37135), (2.36, 0.513202), (0.94, 0.341512),
               (3.6, 0.157), (3.48, 0.054138)],
    "vision_m2": 2.6904, "spandrel_m2": 1.0716,
}

# Coldest inside surface temperatures from the ABECE THERM runs at 20 C inside and 0 C outside,
# as temperature factors fRsi = (theta_si - theta_e) / (theta_i - theta_e).
JUNCTIONS = {
    "aluminium": [("Window sill to wall", 10.2), ("Window jamb to wall", 11.3),
                  ("Window head to wall", 11.5)],
    "curtain_wall": [("Mullion to wall", 11.7), ("Spandrel to spandrel", 15.2),
                     ("Glass to glass, mullion", 13.1), ("Spandrel to glass, transom", 11.2),
                     ("Glass to glass, transom", 13.0)],
}


def wall_u(system: str) -> dict:
    """U-value of the opaque wall by ISO 6946, with its working."""
    spec = SYSTEMS[system]
    counted = [la for la in spec.layers if not la.vented]
    rs = []
    for la in counted:
        r = la.r if la.lam is None else la.d_m / la.lam
        rs.append((la.name, r))
    vented = any(la.vented for la in spec.layers)
    r_se = R_SI if vented else R_SE  # still air outside a ventilated cavity (ISO 6946 5.3.4)
    r_t = R_SI + r_se + sum(r for _, r in rs)
    u = 1.0 / r_t
    du = 0.0
    if spec.fixing:
        f = spec.fixing
        ins = next(la for la in counted if la.name.startswith(f.through.split()[0]))
        r1 = ins.d_m / ins.lam
        area = math.pi * f.diameter_m ** 2 / 4
        # ISO 6946 Annex D: alpha 0.8 when the fastener crosses the whole insulation layer.
        du = 0.8 * f.lam * f.per_m2 * area / ins.d_m * (r1 / r_t) ** 2
    du += spec.extra_du
    return {"u": u + du, "u_layers": u, "du_fixings": du, "r_total": r_t, "r_se": r_se,
            "layers": rs}


def window_u(frame: str, glass: str, layout: str, wwr: float) -> dict:
    """Uw by ISO 10077-1 for the room's windows, and the share of the opening that is glass."""
    f, gl = FRAMES[frame], GLASSES[glass]
    a_w = a_g = l_g = 0.0
    for s0, s1, z0, z1 in windows(layout, wwr):
        w, h = s1 - s0, z1 - z0
        gw, gh = max(0.0, w - 2 * f.width_m), max(0.0, h - 2 * f.width_m)
        a_w += w * h
        a_g += gw * gh
        l_g += 2 * (gw + gh)
    a_f = a_w - a_g
    uw = (a_g * gl.ug + a_f * f.uf + l_g * f.psi_g) / a_w
    return {"u": uw, "glass_share": a_g / a_w, "a_w": a_w, "a_g": a_g, "a_f": a_f, "l_g": l_g}


def curtain_wall_u(glass: str, wwr: float) -> dict:
    """Ucw by ISO 12631 component method for the ABECE module, with the vision share set to the
    room's WWR (the rest spandrel) and the chosen glass. Returns the vision and spandrel parts
    separately for the energy model, frames and joints shared between them by area."""
    gl = GLASSES[glass]
    m = CW
    frame_m2 = m["transom_m2"] + m["mullion_m2"]
    infill = m["module_m2"] - frame_m2
    a_g = min(infill, wwr * m["module_m2"])
    a_p = infill - a_g
    q_frame = m["transom_m2"] * m["uf_transom"] + m["mullion_m2"] * m["uf_mullion"]
    q_joint = sum(length * psi for length, psi in m["joints"])
    ucw = (a_g * gl.ug + a_p * m["u_spandrel"] + q_frame + q_joint) / m["module_m2"]
    share_g = a_g / max(1e-9, a_g + a_p)
    # Vision part: glass plus its share of frames and joints; spandrel the same.
    u_vision = (a_g * gl.ug + share_g * (q_frame + q_joint)) / max(1e-9, a_g + share_g * frame_m2)
    u_spandrel = (a_p * m["u_spandrel"] + (1 - share_g) * (q_frame + q_joint)) / max(
        1e-9, a_p + (1 - share_g) * frame_m2)
    return {"u": ucw, "u_vision": u_vision, "u_spandrel": u_spandrel,
            "glass_share": a_g / max(1e-9, a_g + share_g * frame_m2),
            "reference_ucw": 1.906}


def facade(system: str, frame: str, glass: str, layout: str, wwr: float) -> dict:
    """Everything the energy and daylight studies need from the envelope, for one WWR."""
    gl = GLASSES[glass]
    if system == "curtain_wall":
        cw = curtain_wall_u(glass, wwr)
        return {"u_wall": cw["u_spandrel"], "u_window": cw["u_vision"], "g_glass": gl.g,
                "frame_factor": cw["glass_share"], "vt": gl.vt, "u_mean": cw["u"]}
    wall = wall_u(system)["u"]
    win = window_u(frame, glass, layout, wwr)
    opening = wwr * WIDTH_M * STOREY_M
    room_wall = WIDTH_M * CLEAR_M
    u_mean = (win["u"] * opening + wall * (room_wall - opening)) / room_wall
    return {"u_wall": wall, "u_window": win["u"], "g_glass": gl.g,
            "frame_factor": win["glass_share"], "vt": gl.vt, "u_mean": u_mean}


def dew_point(t_c: float, rh: float) -> float:
    """Magnus formula (ISO 13788 Annex E saturation pressure over water, above 0 C)."""
    a, b = 17.269, 237.3
    g = math.log(rh) + a * t_c / (b + t_c)
    return b * g / (a - g)


def surface_checks(system: str, frame: str, glass: str, coldest_month_c: float,
                   inside_c: float = 20.0, inside_rh: float = 0.5) -> dict:
    """ISO 13788 surface checks for the coldest month. Each part's temperature factor fRsi is held
    against the factor its criterion needs: an opaque wall must keep its surface under 80%
    humidity (mould); glass, frames and window or curtain wall junctions, which do not take up
    water, must stay above the dew point (condensation), as in the ABECE checks."""
    dp = dew_point(inside_c, inside_rh)
    t80 = dew_point(inside_c, min(1.0, inside_rh / 0.8))  # surface at 80% humidity
    span = inside_c - coldest_month_c
    need = {"mould": (t80 - coldest_month_c) / span, "condensation": (dp - coldest_month_c) / span}
    parts: list[tuple[str, float | None, str, str]] = []
    if system != "curtain_wall":
        u = wall_u(system)["u"]
        parts.append(("Wall, away from junctions", 1 - u * R_SI_MOULD, "ISO 13788, from U",
                      "mould"))
    ug = GLASSES[glass].ug
    parts.append(("Glass, centre", 1 - ug * R_SI_MOULD_GLASS, "ISO 13788, from Ug", "condensation"))
    key = "curtain_wall" if system == "curtain_wall" else frame
    if key in JUNCTIONS:
        # THERM ran at 20 C inside and 0 C outside, so fRsi = theta_si,min / 20.
        for name, t in JUNCTIONS[key]:
            parts.append((name, t / 20.0, "ABECE THERM model", "condensation"))
    else:
        parts.append((f"{FRAMES[frame].label} window to wall", None,
                      "no THERM model for this frame", "condensation"))
    rows = [{"part": n, "f_rsi": f, "source": src, "criterion": c, "need": need[c],
             "ok": None if f is None else f >= need[c]} for n, f, src, c in parts]
    return {"outside_c": coldest_month_c, "inside_c": inside_c, "inside_rh": inside_rh,
            "dew_point_c": dp, "t80_c": t80, "need": need, "parts": rows}


def describe(system: str, frame: str, glass: str, layout: str, wwr: float,
             coldest_month_c: float) -> dict:
    """Everything the Facade tab shows: the build-up for the section drawing, the U-values with
    their working, the surface checks, and where every value came from."""
    spec = SYSTEMS[system]
    ws = windows(layout, wwr)
    sill, head = min(w[2] for w in ws), max(w[3] for w in ws)
    out = {
        "system": system, "label": spec.label, "frame": frame, "glass": glass,
        "layout": layout, "wwr": wwr, "sill_m": sill, "head_m": head,
        "layers": [{"name": la.name, "d_m": la.d_m, "lam": la.lam, "vented": la.vented,
                    "hatch": la.hatch} for la in spec.layers],
        "facade": facade(system, frame, glass, layout, wwr),
        "surface": surface_checks(system, frame, glass, coldest_month_c),
        "sources": {"system": spec.source, "frame": FRAMES[frame].source,
                    "glass": GLASSES[glass].source,
                    "fixings": spec.extra_du_note or (
                        f"{spec.fixing.what}, {spec.fixing.per_m2:g} a square metre, through the "
                        f"{spec.fixing.through} (ISO 6946 Annex D)" if spec.fixing else "")},
        "version": ENVELOPE_VERSION,
    }
    if system == "curtain_wall":
        out["curtain_wall"] = curtain_wall_u(glass, wwr)
    else:
        out["wall"] = wall_u(system)
        out["window"] = window_u(frame, glass, layout, wwr)
    return out
