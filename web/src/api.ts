// Typed client for the Multitude API. Types come from the generated contract.
import type {
  Brief, DesignOption, DesignParams, Edit, Mass, Metric, Check, Project, RefreshInfo, SiteAppraisal, SiteSummary, StudyRun,
  ZoningAnalysis,
} from './contract/types'

export type Fc = GeoJSON.FeatureCollection
export type Freshness = Record<string, 'current' | 'stale' | 'missing'>

export interface StudyArea {
  study_area: { name: string }
  crs: string
  local_origin: { x: number; y: number }
  sources: { file: string; url: string; retrieved_utc: string; sha256: string }[]
  notes: string[]
  candidates: SiteSummary[]
  candidates_geojson: Fc
  context: { buildings: Fc; lots: Fc }
}

export interface SiteContext { buildings: Fc; lots: Fc }

export interface ZoningView {
  analysis: ZoningAnalysis
  envelope_geojson: Fc
  streets_geojson: Fc
}

export interface PreparedSite {
  site: SiteSummary
  context: SiteContext
  zoning: ZoningView
}

export type Track = 'standard' | 'qualifying_affordable'

export interface ClimateSummary {
  station: string
  source: { url: string; sha256: string; description: string }
  annual_mean_c: number
  monthly: { month: string; mean_c: number; mean_max_c: number; mean_min_c: number }[]
  summer_daily_range_k: number
  heating_degree_days_18: number
  cooling_degree_days_18: number
  hours_above_26c: number
  ventilation_hours: number
  ventilation_share: number
  summer_cool_night_share: number
  wind_summer: { prevailing: string; mean_speed_ms: number | null }
  wind_winter: { prevailing: string; mean_speed_ms: number | null }
  annual_ghi_kwh_m2: number
}

export interface ClimateCharts {
  lat: number
  lon: number
  station: string
  /** azimuth, altitude, temperature, month, day, hour, sun on the ground */
  sun_hours: number[][]
  arcs: { month: string; points: number[][] }[]
  analemmas: { hour: number; points: number[][] }[]
  wind: {
    speed_edges: number[]
    sectors: string[]
    year: WindSeason
    summer: WindSeason
    winter: WindSeason
  }
  year: { temperature_c: number[]; humidity_pct: number[]; solar_w_m2: number[]; wind_ms: number[]; utci_shade_c: number[] }
  psychro: {
    points: number[][]
    rh_lines: { rh: number; points: number[][] }[]
    zones: { summer: { clo: number; polygon: number[][] }; winter: { clo: number; polygon: number[][] } }
    settings: string
    tool: string
  }
}
export interface WindSeason { sectors: number[][]; calm: number; hours: number }

/** One assumed room behind a wall of the massing, and how it performs. */
export interface RoomResult {
  x: number; y: number; z: number; nx: number; ny: number; dx: number; dy: number
  storey: number; facing: string; wall_m2: number; h: number; top: boolean; bottom: boolean; soffit: boolean
  sda: number; sky: number; heat: number; cool: number; over: number
  /** Width of wall the room stands for (rooms tile the wall side by side). */
  w?: number
  /** Wall-to-window ratio of this room's wall (from the brief's glazing and the room's facing). */
  wwr?: number
  /** EN 17037 level reached (0 none, 1 minimum, 2 medium, 3 high) and share of floor at 300 lux. */
  en?: number
  en300?: number
  /** Hours over the EN 16798-1 Category II adaptive limit. */
  over_en?: number
  /** EN 17037 view out: level (0 to 3), horizontal sight angle, distance to what blocks it (null
   * if nothing within 200 m) and layers seen (sky, landscape, ground). */
  view?: number; view_deg?: number; view_m?: number | null; layers?: number
  /** EN 17037 sunlight: hours of sun at the window on 21 March, and the level reached. */
  sun_h?: number; sun?: number
  /** EN 17037 glare: level reached, and share of 8:00 to 18:00 with the probability over 0.45. */
  glare?: number; glare_share?: number
  /** Daylight autonomy at each point of the floor grid: rows from the window inward, along (dx, dy). */
  pts?: number[][]
}

export interface VerbSpec {
  name: string
  group: 'add' | 'displace' | 'subtract' | 'aggregate'
  multi: boolean
  summary: string
  params: Record<string, { default: number | string; help: string }>
}

export interface EnvelopeLayer { name: string; d_m: number; lam: number | null; vented: boolean; hatch: string }
export interface SurfacePart { part: string; f_rsi: number | null; source: string; criterion: 'mould' | 'condensation'; need: number; ok: boolean | null }
/** The facade's build-up, U-values and surface checks (backend envelope.py). */
export interface EnvelopeInfo {
  system: string; label: string; frame: string; glass: string; layout: string; wwr: number; sill_m: number; head_m: number
  layers: EnvelopeLayer[]
  facade: { u_wall: number; u_window: number; g_glass: number; frame_factor: number; vt: number; u_mean: number }
  wall?: { u: number; u_layers: number; du_fixings: number; r_total: number }
  window?: { u: number; glass_share: number }
  curtain_wall?: { u: number; u_vision: number; u_spandrel: number; glass_share: number }
  surface: { outside_c: number; inside_c: number; inside_rh: number; dew_point_c: number; t80_c: number; parts: SurfacePart[] }
  sources: Record<string, string>
}

export interface LocalSite {
  crs: string
  local_origin: { x: number; y: number }
  site: [number, number][][]
  /** Used for neighbours whose height the city data does not hold, and marked wherever it is. */
  unknown_height_m: number
  context: { footprint: [number, number][][]; height_m: number | null }[]
}

export interface OptionView {
  option: DesignOption
  geojson: Fc
  runs: Partial<Record<'metrics' | 'solar' | 'strategies' | 'structure' | 'performance', StudyRun>>
  freshness: Freshness
  /** Studies an edit left for later. They follow on their own. */
  pending?: string[]
  solar_points?: Record<string, Fc>
  rooms?: RoomResult[]
  refresh?: RefreshInfo
}

export interface Preview {
  masses: Mass[]
  generated: boolean
  metrics?: Metric[]
  checks?: Check[]
  trace: DesignOption['trace']
}

export interface ProjectView {
  project: Omit<Project, 'runs' | 'history'>
  history: StudyRun[]
  freshness: Record<string, Freshness>
}

export interface ExploreRow {
  params: DesignParams
  option_id: string
  generated: boolean
  far: number | null
  coverage: number | null
  units_est: number | null
  fails: string[]
  signature: string
}

export interface RepairRow {
  params: DesignParams
  option_id: string
  disruption: number
  gfa: number
  gfa_change: number | null
  far: number
  changes: string[]
}

export interface RepairResult {
  method: string
  neighbourhood?: string
  size: number
  evaluated: number
  exhaustive: boolean
  passing: number
  runtime_ms?: number
  disruption?: string
  checks_used?: string
  statement: string
  results: RepairRow[]
}

export interface ExploreResult {
  method: string
  seed: number
  budget: number
  runtime_ms: number
  counts: { sampled: number; not_generated: number; failed_checks: number; acceptable: number }
  note: string
  shortlist: ExploreRow[]
  candidates: ExploreRow[]
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const r = await fetch(`/api${path}`, {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!r.ok) throw new Error(`${method} ${path}: ${r.status} ${await r.text()}`)
  return r.json() as Promise<T>
}

export const api = {
  studyArea: () => call<StudyArea>('GET', '/study-area'),
  city: () => call<Fc>('GET', '/city/candidates'),
  prepare: (bbl: string) => call<PreparedSite>('POST', `/sites/${bbl}/prepare`),
  climate: () => call<ClimateSummary>('GET', '/climate'),
  envelope: (q: { system: string; frame: string; glass: string; layout: string; wwr: number }) =>
    call<EnvelopeInfo>('GET', `/envelope?${new URLSearchParams(Object.entries(q).map(([k, v]) => [k, String(v)])).toString()}`),
  climateCharts: (bbl: string) => call<ClimateCharts>('GET', `/climate/charts?bbl=${encodeURIComponent(bbl)}`),
  verbs: () => call<VerbSpec[]>('GET', '/verbs'),
  fill: (pid: string) => call<OptionView>('POST', `/projects/${pid}/options/fill`, { defer: true }),
  addEdit: (pid: string, oid: string | null, edit: Edit, locks: string[]) =>
    call<OptionView>('POST', `/projects/${pid}/edits${oid ? `?oid=${oid}` : ''}`, { edit, locks, defer: true }),
  preview: (pid: string, params: DesignParams, locks: string[], parent_id: string | null, edits: Edit[], metrics = true) =>
    call<Preview>('POST', `/projects/${pid}/preview?metrics=${metrics}`, { params, locks, parent_id, edits }),
  rebuild: (pid: string, oid: string) => call<OptionView>('POST', `/projects/${pid}/options/${oid}/rebuild`, { defer: true }),
  studies: (pid: string, oid: string) => call<OptionView>('POST', `/projects/${pid}/options/${oid}/studies`),
  optionNow: (pid: string, oid: string) => call<OptionView>('GET', `/projects/${pid}/options/${oid}?lazy=true`),
  local: (bbl: string) => call<LocalSite>('GET', `/sites/${bbl}/local`),
  zoning: (bbl: string, track: Track) => call<ZoningView>('GET', `/sites/${bbl}/zoning?track=${track}`),
  appraisal: (brief?: Brief) => call<SiteAppraisal[]>('POST', '/sites/appraisal', brief),
  projects: () => call<{ id: string; name: string; site_bbl: string; options: number }[]>('GET', '/projects'),
  createProject: (name: string, site_bbl: string, brief?: Brief) =>
    call<Project>('POST', '/projects', { name, site_bbl, brief }),
  project: (pid: string) => call<ProjectView>('GET', `/projects/${pid}`),
  option: (pid: string, oid: string) => call<OptionView>('GET', `/projects/${pid}/options/${oid}`),
  generate: (pid: string, params: DesignParams, locks: string[], parent_id: string | null, edits: Edit[] = []) =>
    call<OptionView>('POST', `/projects/${pid}/options`, { params, locks, parent_id, edits, defer: true }),
  updateBrief: (pid: string, brief: Brief) => call<RefreshInfo[]>('PUT', `/projects/${pid}/brief`, brief),
  select: (pid: string, oid: string | null) => call<string | null>('PUT', `/projects/${pid}/selected`, { option_id: oid }),
  compare: (pid: string, ids: string[]) => call<string[]>('PUT', `/projects/${pid}/compare`, { option_ids: ids }),
  explore: (pid: string, budget: number, seed: number) =>
    call<ExploreResult>('POST', `/projects/${pid}/explore`, { budget, seed }),
  repair: (pid: string, oid: string, locks: string[]) =>
    call<RepairResult>('POST', `/projects/${pid}/options/${oid}/repair`, { locks }),
  rhino: (pid: string, oid: string) => call<unknown>('GET', `/projects/${pid}/options/${oid}/rhino`),
}
