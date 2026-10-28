import type { ReactNode } from 'react'
import type { Check, Metric } from './contract/types'
import { fmt, KIND_LABEL } from './format'

// Status never relies on colour alone: every state has a symbol and a word.
const STATE: Record<string, [string, string]> = {
  pass: ['✓', 'pass'], fail: ['✕', 'fail'], unassessed: ['?', 'unassessed'],
  not_applicable: ['–', 'n/a'], current: ['●', 'current'], stale: ['◌', 'stale'],
  missing: ['○', 'not run'], ok: ['●', 'ok'], error: ['!', 'error'],
}

export function Chip({ state }: { state: string }) {
  const [sym, word] = STATE[state] ?? ['·', state]
  return <span className={`chip chip-${state}`}>{sym} {word}</span>
}

export function Section({ title, aside, children }: { title: string; aside?: ReactNode; children: ReactNode }) {
  return (
    <section className="section">
      <h2>{title}{aside ? <span className="aside">{aside}</span> : null}</h2>
      {children}
    </section>
  )
}

export function MetricRow({ m }: { m: Metric }) {
  return (
    <div className="row" title={m.note || undefined}>
      <span className="label">{m.label}</span>
      <span className={`kind kind-${m.kind}`}>{KIND_LABEL[m.kind]}</span>
      <span className={`val ${m.value === null ? 'unknown' : ''}`}>{fmt(m.value, m.unit, m.key)}</span>
    </div>
  )
}

export function CheckRow({ c }: { c: Check }) {
  return (
    <details className="check">
      <summary>
        <Chip state={c.assessment} />
        <span className="label">{c.label}</span>
        <span className={`kind kind-${c.kind}`}>{KIND_LABEL[c.kind]}</span>
      </summary>
      <p>{c.explanation}</p>
      <p className="basis">Basis: {c.basis}</p>
    </details>
  )
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="field" title={hint}>
      <span>{label}</span>
      {children}
    </label>
  )
}

export function Seg<T extends string | null>({ value, options, onChange }: {
  value: T; options: [T, string][]; onChange: (v: T) => void
}) {
  return (
    <div className="seg">
      {options.map(([v, l]) => (
        <button key={String(v)} type="button" className={v === value ? 'on' : ''} onClick={() => onChange(v)}>{l}</button>
      ))}
    </div>
  )
}
