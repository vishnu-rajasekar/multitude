"""Canonical data contract for Multitude.

These pydantic models are the single source of truth. JSON Schema is exported from them
(scripts/export_schema.py) and the web app's TypeScript types are generated from that schema.

Conventions (frozen for the pilot):
- Units: metres, square metres, degrees. Time is local civil time in America/New_York.
- Geometry: 2D polygons in local metres (EPSG:32118 minus StudyArea.local_origin).
  A ring is a list of [x, y] pairs; first ring is the exterior, the rest are holes.
- Heights: metres above local ground. Ground is treated as flat in the pilot.
- A missing value is None. It never silently becomes 0 or a pass.
- Execution state (did the code run) is separate from assessment (did the design pass).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel as _PydanticBase
from pydantic import ConfigDict, Field, field_validator, model_validator

SCHEMA_VERSION = "multitude.contracts/0.1"

Ring = list[tuple[float, float]]
PolygonRings = list[Ring]

# Assessment of a check or a strategy finding. Never a number, never just red/green.
Assessment = Literal["pass", "fail", "unassessed", "not_applicable"]
# Whether a stored result still matches its current inputs.
Freshness = Literal["current", "stale"]
# Whether the computation itself ran. A run can be "ok" while its checks "fail".
ExecState = Literal["ok", "error"]
# What kind of number this is. Keeps rules of thumb from posing as calculations.
ValueKind = Literal["geometric", "declared", "rule_of_thumb", "calculated", "source"]

# court, bars: authored grammar. fill: the zoning envelope filled to the target. manual: no recipe,
# only what was drawn or saved by hand.
Family = Literal["court", "bars", "fill", "manual"]
Facing = Literal["N", "E", "S", "W"]


class BaseModel(_PydanticBase):
    # Fields with defaults are always present in API responses, so the exported schema (and
    # the generated TypeScript) marks them as required.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)


class Declared(BaseModel):
    """A number the designer (or a default) declares, with where it came from."""

    value: float | None
    unit: str
    source: str
    verified: bool = False


class Glazing(BaseModel):
    """Windows on the outside walls, for the daylight, energy and comfort study (windows.py).
    `wwr` is glass opening over the facade, one storey high; a facing in `wwr_by_facing` (N, E,
    S, W) takes its own value instead."""

    layout: Literal["punched", "ribbon", "floor_to_ceiling", "paired"] = "punched"
    wwr: float = Field(0.4, ge=0.15, le=0.9)
    wwr_by_facing: dict[Literal["N", "E", "S", "W"], float] = {}

    @field_validator("wwr_by_facing")
    @classmethod
    def _ratios(cls, v):
        for f, x in v.items():
            if not 0.15 <= x <= 0.9:
                raise ValueError(f"wwr for {f} must be from 0.15 to 0.9")
        return v


class Envelope(BaseModel):
    """The facade system, window frame and glass (envelope.py): their U-values, g-value and light
    transmittance go into the room study."""

    system: Literal["rainscreen", "curtain_wall", "masonry_cavity", "precast"] = "rainscreen"
    frame: Literal["aluminium", "pvc", "timber", "steel"] = "aluminium"
    glass: Literal["double_solar", "double_low_e", "triple"] = "double_solar"


class Brief(BaseModel):
    """Programme and planning assumptions. Everything here is declared, not computed."""

    use: Literal["residential"] = "residential"
    planning_far_cap: Declared = Declared(
        value=2.43, unit="ratio",
        source="PLUTO 26v2 ResidFAR for R6 (not checked against current ZR)",
    )
    max_height_m: Declared = Declared(
        value=None, unit="m", source="Not set. Zoning height limits are not encoded in the pilot."
    )
    floor_to_floor_m: float = 3.0
    # Which zoning column applies: standard residences, or qualifying affordable or senior housing
    # (Universal Affordability Preference). Changes the FAR and height limits.
    housing_track: Literal["standard", "qualifying_affordable"] = "standard"
    structural_system: Literal["concrete_flat_slab", "clt", "steel_composite"] = (
        "concrete_flat_slab"
    )
    services_zone_m: Declared = Declared(
        value=0.25, unit="m", source="Rule of thumb: ceiling void for ducts and pipes in housing"
    )
    min_clear_height_m: Declared = Declared(
        value=2.44, unit="m",
        source="Designer assumption: 8 ft clear in homes, usual NYC practice (check the NYC "
               "Building Code and Housing Maintenance Code for the room types)",
    )
    target_floor_area_m2: Declared = Declared(
        value=None, unit="m2", source="Not set. Pick a target up to the zoning maximum."
    )
    avg_unit_gia_m2: Declared = Declared(
        value=70.0, unit="m2", source="Designer assumption: mixed 1 to 3 bed average"
    )
    net_to_gross: Declared = Declared(
        value=0.80, unit="ratio", source="Rule of thumb for residential with central cores"
    )
    max_floorplate_depth_m: Declared = Declared(
        value=14.0, unit="m",
        source="Rule of thumb: dual-aspect naturally ventilated housing, about 12 to 14 m",
    )
    min_court_width_m: Declared = Declared(
        value=12.0, unit="m", source="Designer assumption for a usable shared court"
    )
    min_bar_spacing_ratio: Declared = Declared(
        value=1.0, unit="gap / height", source="Designer assumption for daylight between bars"
    )
    # Read only by the room study (daylight, energy, comfort); the same for every option.
    glazing: Glazing = Glazing()
    envelope: Envelope = Envelope()

    @model_validator(mode="after")
    def _physical(self):
        """Reject values that make no physical sense. None (not set) is always allowed."""
        if self.floor_to_floor_m <= 0 or self.floor_to_floor_m > 10:
            raise ValueError("floor_to_floor_m must be between 0 and 10 m")
        positive = {"avg_unit_gia_m2": self.avg_unit_gia_m2, "max_height_m": self.max_height_m,
                    "target_floor_area_m2": self.target_floor_area_m2,
                    "min_clear_height_m": self.min_clear_height_m,
                    "max_floorplate_depth_m": self.max_floorplate_depth_m,
                    "planning_far_cap": self.planning_far_cap}
        for name, d in positive.items():
            if d.value is not None and d.value <= 0:
                raise ValueError(f"{name} must be positive when set")
        for name, d in {"services_zone_m": self.services_zone_m,
                        "min_court_width_m": self.min_court_width_m,
                        "min_bar_spacing_ratio": self.min_bar_spacing_ratio}.items():
            if d.value is not None and d.value < 0:
                raise ValueError(f"{name} must not be negative")
        n2g = self.net_to_gross.value
        if n2g is not None and not 0 < n2g <= 1:
            raise ValueError("net_to_gross must be in (0, 1]")
        return self


class DesignParams(BaseModel):
    family: Family = "court"
    floors: int = Field(6, ge=1, le=40)
    depth_m: float = Field(12.0, gt=3, le=30)
    edge_offset_m: float = Field(0.0, ge=0, le=15)
    # court family
    passage_sides: list[Facing] = []
    passage_width_m: float = Field(6.0, gt=1, le=20)
    step_sides: list[Facing] = []
    step_floors: int = Field(2, ge=1, le=20)
    # bars family
    bar_axis: Literal["east_west", "north_south", "site_long"] = "east_west"
    connector: bool = False

    @model_validator(mode="before")
    @classmethod
    def _one_side_became_many(cls, data):
        """Projects saved when a recipe allowed one side still load."""
        if not isinstance(data, dict):
            return data
        data = dict(data)
        for old, new in (("passage_side", "passage_sides"), ("step_side", "step_sides")):
            if old in data:
                side = data.pop(old)
                data.setdefault(new, [side] if side else [])
        return data

    @field_validator("passage_sides", "step_sides")
    @classmethod
    def _sides_in_order(cls, v: list[str]) -> list[str]:
        """The same sides are the same recipe, whatever order they were clicked in."""
        return [s for s in ("N", "E", "S", "W") if s in v]


class SolidMesh(BaseModel):
    """A closed triangle mesh in metres, local frame (solid.py). Only for masses that are not a plan
    pushed straight up: sloped, twisted, bent (v1.0.1)."""

    vertices: list[tuple[float, float, float]]
    triangles: list[tuple[int, int, int]]


class Mass(BaseModel):
    """One building volume with a stable identifier. Usually a plan pushed straight up (footprint,
    base, height). With `solid`, any closed shape: then footprint is its outline seen from above
    and height runs from its lowest to its highest point (solid.py)."""

    id: str
    role: Literal["wing", "bar", "connector", "manual"]
    footprint: PolygonRings
    base_m: float = 0.0
    floors: int
    height_m: float
    locked: bool = False
    created_by: str  # operation id that made it, or "lock" if carried from a parent
    solid: SolidMesh | None = None  # v1.0.1: set only when the mass is not a straight extrusion


class Curve(BaseModel):
    """A curve kept in the model, as in Rhino (v1.0.1). Line, Polyline, Rectangle and Circle make
    curves; ExtrudeCrv makes a mass from a closed one. Points are in metres in the local frame
    (x east, y north, z up). A closed curve does not repeat its first point. Studies ignore curves:
    they are drawing aids and inputs to commands, not building."""

    id: str
    points: list[tuple[float, float, float]]
    closed: bool = False
    # Centre x, y, z and radius while the curve is still a circle drawn flat (Cen and Quad snaps).
    # Any change that would make it an ellipse turns it into a plain closed polyline.
    circle: tuple[float, float, float, float] | None = None
    created_by: str = "curve"


class OperationRecord(BaseModel):
    op: str
    params: dict
    applied: bool
    reason: str
    masses_out: list[str] = []


class Edit(BaseModel):
    """One change made by the designer, kept as a step rather than as its result.

    An option is its recipe plus its edits, played in order. So changing the recipe or the floor
    height plays the same edits again on the new base, instead of throwing them away. Heights in
    edits are in storeys, so they follow the floor height.

    kind and params:
      verb        verb, then that verb's own parameters (verbs.py)
      add         mass_id, footprint, floors, base_storeys
      move        dx, dy, dstoreys
      copy        dx, dy, dstoreys, new_ids (one per target)
      rotate      angle (degrees, anticlockwise), ox, oy (centre; omitted = each mass's centroid)
      scale       fu, fv, ox, oy, angle (the axes u and v are turned this many degrees from x and y)
      mirror      ax, ay, bx, by (a line in plan), copy (bool), new_ids
      storeys     floors (set), or delta (add)
      wall        mx, my (middle of the wall), nx, ny (its outward normal), distance
      outline     footprint (replaces the plan)
      difference  cutters (ids removed from the targets where their heights overlap)
      delete      nothing
      curve       curve_id, points [[x, y, z], ...], closed, circle [cx, cy, cz, r] (v1.0.1)
      extrude     targets are closed flat curves: floors, new_ids, delete_input (ExtrudeCrv);
                  an upright curve goes along its plane's normal by distance (metres)
      twist, taper, shear, bend, union, split, and difference with exact: solid_edits.py
      array       nx, ny, nz, x and y (plan unit directions), sx, sy, sz (metres): edits._array

    move, copy, rotate, scale, mirror and delete act on curves as well as masses.
    """

    id: str
    kind: Literal["verb", "add", "move", "copy", "rotate", "scale", "mirror", "storeys", "wall",
                  "outline", "difference", "delete", "curve", "extrude", "twist", "taper",
                  "shear", "bend", "union", "split", "array"]
    targets: list[str] = []
    params: dict = {}
    note: str = ""
    enabled: bool = True


class DesignOption(BaseModel):
    id: str
    site_bbl: str
    parent_id: str | None = None
    family: Family
    params: DesignParams
    locks: list[str] = []
    method_version: str
    masses: list[Mass]
    trace: list[OperationRecord]
    geometry_hash: str
    generated: bool  # False when the grammar could not produce a valid option
    edits: list[Edit] = []  # played in order on the recipe's masses to give `masses`
    base_masses: list[Mass] = []  # family "manual" only: what the edits start from
    curves: list[Curve] = []  # curves in the model (v1.0.1)
    base_curves: list[Curve] = []  # family "manual" only: curves the edits start from


class Metric(BaseModel):
    key: str
    label: str
    value: float | None
    unit: str
    kind: ValueKind
    note: str = ""


class Check(BaseModel):
    key: str
    label: str
    assessment: Assessment
    value: float | None = None
    threshold: float | None = None
    unit: str = ""
    kind: ValueKind
    basis: str
    explanation: str


class Finding(BaseModel):
    """A passive design or external wall system strategy suggestion.

    Explanatory chain: conditions -> action -> mechanism -> required check.
    """

    rule_id: str
    rule_version: str
    title: str
    applies: Assessment
    target: str  # e.g. "S facades", "court", "whole option"
    conditions: list[str]
    missing_inputs: list[str]
    action: str
    mechanism: str
    calculated: str  # what Multitude actually computed to support this
    next_check: str
    source: str


class StudyRun(BaseModel):
    study: Literal["metrics", "solar", "strategies", "structure", "performance"]
    adapter_version: str
    option_id: str
    input_hash: str
    exec_state: ExecState
    freshness: Freshness = "current"
    runtime_ms: float
    error: str | None = None
    metrics: list[Metric] = []
    checks: list[Check] = []
    findings: list[Finding] = []
    assumptions: list[str] = []
    data: dict = {}  # study-specific payload, e.g. solar grid


class StreetEdge(BaseModel):
    """A lot edge that faces a street, measured from the lot polygons."""

    a: tuple[float, float]
    b: tuple[float, float]
    length_m: float
    normal: tuple[float, float]  # outward unit normal
    width_m: float | None  # distance across to the next lot; None if none found
    wide: bool | None  # 75 ft or more; None when the width is unknown


class ZoningLimit(BaseModel):
    key: str
    label: str
    value: float | None
    unit: str
    section: str  # Zoning Resolution section the value comes from
    portion: str = ""  # which part of the lot the value applies to (e.g. R6-wide), if split
    note: str = ""
    applies: Literal["applied", "not_applicable", "not_encoded"] = "applied"


class EnvelopeTier(BaseModel):
    """One prism of the zoning envelope: a plan extruded between two heights."""

    footprint: PolygonRings
    base_m: float
    top_m: float
    rules: str


class ZoningAnalysis(BaseModel):
    bbl: str
    district: str | None
    track: Literal["standard", "qualifying_affordable"]
    supported: bool
    lot_kind: Literal["interior", "corner", "through", "unknown"]
    lot_area_m2: float
    streets: list[StreetEdge]
    portions: list[dict]
    limits: list[ZoningLimit]
    envelope: list[EnvelopeTier]
    max_floor_area_m2: float | None
    envelope_volume_m3: float | None = None
    notes: list[str] = []
    not_encoded: list[str] = []
    # False when some rule could not be applied (unconfirmed frontage, through lot, corner lot
    # remainder...). The envelope is then only an outer bound: a pass is not conclusive.
    complete: bool = False  # saved before 29 Oct (no field): never assume complete
    optimistic: bool = False  # True for the permissive reading of uncertain data
    # Plans of the lot portions with their own base heights (for setbacks), and coverage
    # portions each with its own limit (corner portion 100%, the rest 80%).
    height_portions: list[dict] = []
    coverage_portions: list[dict] = []
    # The most permissive plausible reading, kept when this analysis is incomplete: a check
    # that fails here too is a definite failure; one that fails only the strict reading is not.
    permissive: ZoningAnalysis | None = None
    adapter_version: str
    as_of: str


class SiteSummary(BaseModel):
    bbl: str
    address: str | None
    zone_dist1: str | None
    owner_name: str | None
    land_use: str | None
    site_area_m2: float
    pluto_lot_area_m2: float | None
    pluto_resid_far: float | None
    pluto_version: str | None
    footprint: PolygonRings
    shape_note: str


class SiteAppraisal(BaseModel):
    """Site comparison row. Capacity is permitted under declared inputs, not achieved design."""

    bbl: str
    metrics: list[Metric]
    checks: list[Check]
    unknowns: list[str]


class RefreshInfo(BaseModel):
    option_id: str
    rerun: dict[str, list[str]]
    reused: list[str]


class Project(BaseModel):
    """A saved study: everything needed to reload and check it."""

    schema_version: str = SCHEMA_VERSION
    id: str
    name: str
    created_utc: str
    site_bbl: str
    brief: Brief = Brief()
    options: dict[str, DesignOption] = {}
    runs: dict[str, dict[str, StudyRun]] = {}  # option id -> study -> current run
    run_hashes: dict[str, dict[str, dict[str, str]]] = {}  # option id -> study -> input hashes
    history: list[StudyRun] = []  # superseded runs, labelled stale
    compare: list[str] = []
    selected: str | None = None
    zoning: ZoningAnalysis | None = None  # for the site and the brief's housing track
    data_sources: list[dict] = []
    log: list[str] = []
