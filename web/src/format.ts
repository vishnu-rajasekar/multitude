import type { Metric } from './contract/types'

const PERCENT = new Set(['coverage', 'sun2h_mar21', 'sun2h_dec21', 'sun2h_jun21',
  'sun2h_empty_mar21', 'sun2h_empty_dec21', 'sun2h_empty_jun21'])

/** Format a value with its unit. null stays visibly unknown, never "0". */
export function fmt(value: number | null | undefined, unit: string, key = ''): string {
  if (value === null || value === undefined) return 'unknown'
  if (PERCENT.has(key)) return `${Math.round(value * 100)}%`
  if (unit === 'ratio') return value.toFixed(2)
  if (unit === 'count') return value.toFixed(0)
  if (unit === 'm2') return `${Math.round(value).toLocaleString('en-GB')} m²`
  if (unit === 'm') return `${value.toFixed(1)} m`
  if (unit === 'h') return `${value.toFixed(1)} h`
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
