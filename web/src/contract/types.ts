/* Generated from backend/multitude/contracts.py via scripts/export_schema.py. Do not edit. */

/**
 * Generated from backend/multitude/contracts.py (multitude.contracts/0.1)
 */
export interface Contracts {
  appraisal: SiteAppraisal;
  brief: Brief;
  option: DesignOption;
  params: DesignParams;
  project: Project;
  refresh: RefreshInfo;
  run: StudyRun;
  site: SiteSummary;
}
/**
 * Site comparison row. Capacity is permitted under declared inputs, not achieved design.
 *
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "SiteAppraisal".
 */
export interface SiteAppraisal {
  bbl: string;
  checks: Check[];
  metrics: Metric[];
  unknowns: string[];
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "Check".
 */
export interface Check {
  assessment: "pass" | "fail" | "unassessed" | "not_applicable";
  basis: string;
  explanation: string;
  key: string;
  kind: "geometric" | "declared" | "rule_of_thumb" | "calculated" | "source";
  label: string;
  threshold: number | null;
  unit: string;
  value: number | null;
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "Metric".
 */
export interface Metric {
  key: string;
  kind: "geometric" | "declared" | "rule_of_thumb" | "calculated" | "source";
  label: string;
  note: string;
  unit: string;
  value: number | null;
}
/**
 * Programme and planning assumptions. Everything here is declared, not computed.
 *
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "Brief".
 */
export interface Brief {
  avg_unit_gia_m2: Declared;
  envelope: Envelope;
  floor_to_floor_m: number;
  glazing: Glazing;
  housing_track: "standard" | "qualifying_affordable";
  max_floorplate_depth_m: Declared1;
  max_height_m: Declared2;
  min_bar_spacing_ratio: Declared3;
  min_clear_height_m: Declared4;
  min_court_width_m: Declared5;
  net_to_gross: Declared6;
  planning_far_cap: Declared7;
  services_zone_m: Declared8;
  structural_system: "concrete_flat_slab" | "clt" | "steel_composite";
  target_floor_area_m2: Declared9;
  use: "residential";
}
/**
 * A number the designer (or a default) declares, with where it came from.
 */
export interface Declared {
  source: string;
  unit: string;
  value: number | null;
  verified: boolean;
}
/**
 * The facade system, window frame and glass (envelope.py): their U-values, g-value and light
 * transmittance go into the room study.
 */
export interface Envelope {
  frame: "aluminium" | "pvc" | "timber" | "steel";
  glass: "double_solar" | "double_low_e" | "triple";
  system: "rainscreen" | "curtain_wall" | "masonry_cavity" | "precast";
}
/**
 * Windows on the outside walls, for the daylight, energy and comfort study (windows.py).
 * `wwr` is glass opening over the facade, one storey high; a facing in `wwr_by_facing` (N, E,
 * S, W) takes its own value instead.
 */
export interface Glazing {
  layout: "punched" | "ribbon" | "floor_to_ceiling" | "paired";
  wwr: number;
  wwr_by_facing: {
    [k: string]: number;
  };
}
/**
 * A number the designer (or a default) declares, with where it came from.
 */
export interface Declared1 {
  source: string;
  unit: string;
  value: number | null;
  verified: boolean;
}
/**
 * A number the designer (or a default) declares, with where it came from.
 */
export interface Declared2 {
  source: string;
  unit: string;
  value: number | null;
  verified: boolean;
}
/**
 * A number the designer (or a default) declares, with where it came from.
 */
export interface Declared3 {
  source: string;
  unit: string;
  value: number | null;
  verified: boolean;
}
/**
 * A number the designer (or a default) declares, with where it came from.
 */
export interface Declared4 {
  source: string;
  unit: string;
  value: number | null;
  verified: boolean;
}
/**
 * A number the designer (or a default) declares, with where it came from.
 */
export interface Declared5 {
  source: string;
  unit: string;
  value: number | null;
  verified: boolean;
}
/**
 * A number the designer (or a default) declares, with where it came from.
 */
export interface Declared6 {
  source: string;
  unit: string;
  value: number | null;
  verified: boolean;
}
/**
 * A number the designer (or a default) declares, with where it came from.
 */
export interface Declared7 {
  source: string;
  unit: string;
  value: number | null;
  verified: boolean;
}
/**
 * A number the designer (or a default) declares, with where it came from.
 */
export interface Declared8 {
  source: string;
  unit: string;
  value: number | null;
  verified: boolean;
}
/**
 * A number the designer (or a default) declares, with where it came from.
 */
export interface Declared9 {
  source: string;
  unit: string;
  value: number | null;
  verified: boolean;
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "DesignOption".
 */
export interface DesignOption {
  base_curves: Curve[];
  base_masses: Mass[];
  curves: Curve[];
  edits: Edit[];
  family: "court" | "bars" | "fill" | "manual";
  generated: boolean;
  geometry_hash: string;
  id: string;
  locks: string[];
  masses: Mass[];
  method_version: string;
  params: DesignParams;
  parent_id: string | null;
  site_bbl: string;
  trace: OperationRecord[];
}
/**
 * A curve kept in the model, as in Rhino (v1.0.1). Line, Polyline, Rectangle and Circle make
 * curves; ExtrudeCrv makes a mass from a closed one. Points are in metres in the local frame
 * (x east, y north, z up). A closed curve does not repeat its first point. Studies ignore curves:
 * they are drawing aids and inputs to commands, not building.
 *
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "Curve".
 */
export interface Curve {
  circle: [unknown, unknown, unknown, unknown] | null;
  closed: boolean;
  created_by: string;
  id: string;
  points: [unknown, unknown, unknown][];
}
/**
 * One building volume with a stable identifier. Usually a plan pushed straight up (footprint,
 * base, height). With `solid`, any closed shape: then footprint is its outline seen from above
 * and height runs from its lowest to its highest point (solid.py).
 *
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "Mass".
 */
export interface Mass {
  base_m: number;
  created_by: string;
  floors: number;
  footprint: [unknown, unknown][][];
  height_m: number;
  id: string;
  locked: boolean;
  role: "wing" | "bar" | "connector" | "manual";
  solid: SolidMesh | null;
}
/**
 * A closed triangle mesh in metres, local frame (solid.py). Only for masses that are not a plan
 * pushed straight up: sloped, twisted, bent (v1.0.1).
 *
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "SolidMesh".
 */
export interface SolidMesh {
  triangles: [unknown, unknown, unknown][];
  vertices: [unknown, unknown, unknown][];
}
/**
 * One change made by the designer, kept as a step rather than as its result.
 *
 * An option is its recipe plus its edits, played in order. So changing the recipe or the floor
 * height plays the same edits again on the new base, instead of throwing them away. Heights in
 * edits are in storeys, so they follow the floor height.
 *
 * kind and params:
 *   verb        verb, then that verb's own parameters (verbs.py)
 *   add         mass_id, footprint, floors, base_storeys
 *   move        dx, dy, dstoreys
 *   copy        dx, dy, dstoreys, new_ids (one per target)
 *   rotate      angle (degrees, anticlockwise), ox, oy (centre; omitted = each mass's centroid)
 *   scale       fu, fv, ox, oy, angle (the axes u and v are turned this many degrees from x and y)
 *   mirror      ax, ay, bx, by (a line in plan), copy (bool), new_ids
 *   storeys     floors (set), or delta (add)
 *   wall        mx, my (middle of the wall), nx, ny (its outward normal), distance
 *   outline     footprint (replaces the plan)
 *   difference  cutters (ids removed from the targets where their heights overlap)
 *   delete      nothing
 *   curve       curve_id, points [[x, y, z], ...], closed, circle [cx, cy, cz, r] (v1.0.1)
 *   extrude     targets are closed flat curves: floors, new_ids, delete_input (ExtrudeCrv);
 *               an upright curve goes along its plane's normal by distance (metres)
 *   twist, taper, shear, bend, union, split, and difference with exact: solid_edits.py
 *   array       nx, ny, nz, x and y (plan unit directions), sx, sy, sz (metres): edits._array
 *
 * move, copy, rotate, scale, mirror and delete act on curves as well as masses.
 *
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "Edit".
 */
export interface Edit {
  enabled: boolean;
  id: string;
  kind:
    | "verb"
    | "add"
    | "move"
    | "copy"
    | "rotate"
    | "scale"
    | "mirror"
    | "storeys"
    | "wall"
    | "outline"
    | "difference"
    | "delete"
    | "curve"
    | "extrude"
    | "twist"
    | "taper"
    | "shear"
    | "bend"
    | "union"
    | "split"
    | "array";
  note: string;
  params: {
    [k: string]: unknown;
  };
  targets: string[];
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "DesignParams".
 */
export interface DesignParams {
  bar_axis: "east_west" | "north_south" | "site_long";
  connector: boolean;
  depth_m: number;
  edge_offset_m: number;
  family: "court" | "bars" | "fill" | "manual";
  floors: number;
  passage_sides: ("N" | "E" | "S" | "W")[];
  passage_width_m: number;
  step_floors: number;
  step_sides: ("N" | "E" | "S" | "W")[];
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "OperationRecord".
 */
export interface OperationRecord {
  applied: boolean;
  masses_out: string[];
  op: string;
  params: {
    [k: string]: unknown;
  };
  reason: string;
}
/**
 * A saved study: everything needed to reload and check it.
 *
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "Project".
 */
export interface Project {
  brief: Brief1;
  compare: string[];
  created_utc: string;
  data_sources: {
    [k: string]: unknown;
  }[];
  history: StudyRun[];
  id: string;
  log: string[];
  name: string;
  options: {
    [k: string]: DesignOption;
  };
  run_hashes: {
    [k: string]: {
      [k: string]: {
        [k: string]: string;
      };
    };
  };
  runs: {
    [k: string]: {
      [k: string]: StudyRun;
    };
  };
  schema_version: string;
  selected: string | null;
  site_bbl: string;
  zoning: ZoningAnalysis | null;
}
/**
 * Programme and planning assumptions. Everything here is declared, not computed.
 */
export interface Brief1 {
  avg_unit_gia_m2: Declared;
  envelope: Envelope;
  floor_to_floor_m: number;
  glazing: Glazing;
  housing_track: "standard" | "qualifying_affordable";
  max_floorplate_depth_m: Declared1;
  max_height_m: Declared2;
  min_bar_spacing_ratio: Declared3;
  min_clear_height_m: Declared4;
  min_court_width_m: Declared5;
  net_to_gross: Declared6;
  planning_far_cap: Declared7;
  services_zone_m: Declared8;
  structural_system: "concrete_flat_slab" | "clt" | "steel_composite";
  target_floor_area_m2: Declared9;
  use: "residential";
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "StudyRun".
 */
export interface StudyRun {
  adapter_version: string;
  assumptions: string[];
  checks: Check[];
  data: {
    [k: string]: unknown;
  };
  error: string | null;
  exec_state: "ok" | "error";
  findings: Finding[];
  freshness: "current" | "stale";
  input_hash: string;
  metrics: Metric[];
  option_id: string;
  runtime_ms: number;
  study: "metrics" | "solar" | "strategies" | "structure" | "performance";
}
/**
 * A passive design or external wall system strategy suggestion.
 *
 * Explanatory chain: conditions -> action -> mechanism -> required check.
 *
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "Finding".
 */
export interface Finding {
  action: string;
  applies: "pass" | "fail" | "unassessed" | "not_applicable";
  calculated: string;
  conditions: string[];
  mechanism: string;
  missing_inputs: string[];
  next_check: string;
  rule_id: string;
  rule_version: string;
  source: string;
  target: string;
  title: string;
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "ZoningAnalysis".
 */
export interface ZoningAnalysis {
  adapter_version: string;
  as_of: string;
  bbl: string;
  complete: boolean;
  coverage_portions: {
    [k: string]: unknown;
  }[];
  district: string | null;
  envelope: EnvelopeTier[];
  envelope_volume_m3: number | null;
  height_portions: {
    [k: string]: unknown;
  }[];
  limits: ZoningLimit[];
  lot_area_m2: number;
  lot_kind: "interior" | "corner" | "through" | "unknown";
  max_floor_area_m2: number | null;
  not_encoded: string[];
  notes: string[];
  optimistic: boolean;
  permissive: ZoningAnalysis | null;
  portions: {
    [k: string]: unknown;
  }[];
  streets: StreetEdge[];
  supported: boolean;
  track: "standard" | "qualifying_affordable";
}
/**
 * One prism of the zoning envelope: a plan extruded between two heights.
 *
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "EnvelopeTier".
 */
export interface EnvelopeTier {
  base_m: number;
  footprint: [unknown, unknown][][];
  rules: string;
  top_m: number;
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "ZoningLimit".
 */
export interface ZoningLimit {
  applies: "applied" | "not_applicable" | "not_encoded";
  key: string;
  label: string;
  note: string;
  portion: string;
  section: string;
  unit: string;
  value: number | null;
}
/**
 * A lot edge that faces a street, measured from the lot polygons.
 *
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "StreetEdge".
 */
export interface StreetEdge {
  /**
   * @minItems 2
   * @maxItems 2
   */
  a: [unknown, unknown];
  /**
   * @minItems 2
   * @maxItems 2
   */
  b: [unknown, unknown];
  length_m: number;
  /**
   * @minItems 2
   * @maxItems 2
   */
  normal: [unknown, unknown];
  wide: boolean | null;
  width_m: number | null;
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "RefreshInfo".
 */
export interface RefreshInfo {
  option_id: string;
  rerun: {
    [k: string]: string[];
  };
  reused: string[];
}
/**
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "SiteSummary".
 */
export interface SiteSummary {
  address: string | null;
  bbl: string;
  footprint: [unknown, unknown][][];
  land_use: string | null;
  owner_name: string | null;
  pluto_lot_area_m2: number | null;
  pluto_resid_far: number | null;
  pluto_version: string | null;
  shape_note: string;
  site_area_m2: number;
  zone_dist1: string | null;
}
/**
 * A number the designer (or a default) declares, with where it came from.
 *
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "Declared".
 */
export interface Declared10 {
  source: string;
  unit: string;
  value: number | null;
  verified: boolean;
}
/**
 * The facade system, window frame and glass (envelope.py): their U-values, g-value and light
 * transmittance go into the room study.
 *
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "Envelope".
 */
export interface Envelope1 {
  frame: "aluminium" | "pvc" | "timber" | "steel";
  glass: "double_solar" | "double_low_e" | "triple";
  system: "rainscreen" | "curtain_wall" | "masonry_cavity" | "precast";
}
/**
 * Windows on the outside walls, for the daylight, energy and comfort study (windows.py).
 * `wwr` is glass opening over the facade, one storey high; a facing in `wwr_by_facing` (N, E,
 * S, W) takes its own value instead.
 *
 * This interface was referenced by `Contracts`'s JSON-Schema
 * via the `definition` "Glazing".
 */
export interface Glazing1 {
  layout: "punched" | "ribbon" | "floor_to_ceiling" | "paired";
  wwr: number;
  wwr_by_facing: {
    [k: string]: number;
  };
}
