import type { Metric } from './contract/types'

// Values compared against centimetre thresholds need two decimals to read correctly.
const CM = new Set(['clear_height', 'structure_depth'])
const PERCENT = new Set(['coverage', 'core_area_share', 'sun2h_mar21', 'sun2h_dec21', 'sun2h_jun21',
  'sun2h_empty_mar21', 'sun2h_empty_dec21', 'sun2h_empty_jun21', 'daylit_rooms', 'daylight_sda', 'walls_assessed', 'overheated_rooms', 'en17037_rooms', 'en17037_minimum', 'en17037_medium', 'en17037_high', 'en17037_view', 'en17037_sun', 'en17037_glare',
  'daylit_N', 'daylit_E', 'daylit_S', 'daylit_W'])

/** Format a value with its unit. null stays visibly unknown, never "0". */
export function fmt(value: number | null | undefined, unit: string, key = ''): string {
  if (value === null || value === undefined) return 'unknown'
  if (PERCENT.has(key)) return `${Math.round(value * 100)}%`
  if (unit === 'ratio') return value.toFixed(2)
  if (unit === 'count') return value.toFixed(0)
  if (unit === 'm2') return `${Math.round(value).toLocaleString('en-GB')} m²`
  if (unit === 'm') return `${value.toFixed(CM.has(key) ? 2 : 1)} m`
  if (unit === 'h') return `${value >= 50 ? Math.round(value).toLocaleString('en-GB') : value.toFixed(1)} h`
  if (unit === 'kWh/m2') return `${value.toFixed(0)} kWh/m²`
  return `${value.toFixed(2)} ${unit}`
}

export function metric(ms: Metric[] | undefined, key: string): Metric | undefined {
  return ms?.find((m) => m.key === key)
}

export const KIND_LABEL: Record<string, string> = {
  geometric: 'geom',
  declared: 'decl',
  rule_of_thumb: 'rule',
  calculated: 'calc',
  source: 'src',
}

// One analytical scale: direct sun hours. Hue changes at the 2 h screening threshold.
export const SUN_SCALE: [number, string][] = [
  [0, '#dfe6f0'], [1.9, '#9db0cc'], [2, '#f3d27a'], [4, '#eba03c'], [6, '#d4581f'],
]

/** Colour for a sun-hours value, matching the map's interpolated scale at its stops. */
export function sunColor(h: number): string {
  let c = SUN_SCALE[0][1]
  for (const [v, col] of SUN_SCALE) if (h >= v) c = col
  return c
}
