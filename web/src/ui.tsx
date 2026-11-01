import { useEffect, useState, type ReactNode } from 'react'
import type { Check, Finding, Metric } from './contract/types'
import { fmt, KIND_LABEL } from './format'

// Status never relies on colour alone: every state has a symbol and a word.
const STATE: Record<string, [string, string]> = {
  pass: ['✓', 'pass'], fail: ['✕', 'fail'], unassessed: ['?', 'unassessed'],
  not_applicable: ['–', 'n/a'], current: ['●', 'current'], stale: ['◌', 'stale'],
  missing: ['○', 'not run'], ok: ['●', 'ok'], error: ['!', 'error'], updating: ['◌', 'updating'],
}

/** The mark: a lowercase m drawn like a massing plan, with one leg in the accent colour. The drawing
 * lives in docs/brand; scripts/build_logo.py makes the other sizes from it. */
export function LogoMark({ size = 18 }: { size?: number }) {
  return (
    <svg className="logo-mark" viewBox="6 7 20 18" width={size * (20 / 18)} height={size} aria-hidden="true">
      <path d="M6 7h20v18h-4.5V11.5h-11V25H6z" fill="currentColor" />
      <rect x="13.75" y="11.5" width="4.5" height="13.5" fill="#ff5a1f" />
    </svg>
  )
}

/** State that survives a reload: how the designer left their trays. */
export function useStored<T>(key: string, initial: T): [T, (v: T | ((old: T) => T)) => void] {
  const [v, setV] = useState<T>(() => {
    try {
      const raw = localStorage.getItem(`multitude:${key}`)
      return raw === null ? initial : (JSON.parse(raw) as T)
    } catch { return initial }
  })
  useEffect(() => { try { localStorage.setItem(`multitude:${key}`, JSON.stringify(v)) } catch { /* private mode */ } }, [key, v])
  return [v, setV]
}

/** One section that folds away with one simple button. */
export function Tray({ id, title, aside, open: initial = true, children }: {
  id: string; title: ReactNode; aside?: ReactNode; open?: boolean; children: ReactNode
}) {
  const [open, setOpen] = useStored(`tray:${id}`, initial)
  return (
    <section className={`tray ${open ? 'open' : ''}`} data-tray={id}>
      <header>
        <button type="button" className="tray-head" aria-expanded={open} onClick={() => setOpen(!open)}>
          <i aria-hidden>{open ? '–' : '+'}</i><span>{title}</span>
        </button>
        {aside ? <span className="tray-aside">{aside}</span> : null}
      </header>
      {open ? <div className="tray-body">{children}</div> : null}
    </section>
  )
}

/** A page's side panel, which folds away with one simple button. */
export function SidePanel({ id, label, children }: { id: string; label: string; children: ReactNode }) {
  const [open, setOpen] = useStored(`panel:${id}`, true)
  if (!open) {
    return <button type="button" className="panel-open" title={`Show ${label}`} aria-label={`Show ${label}`} onClick={() => setOpen(true)}>‹</button>
  }
  return (
    <aside className="panel" aria-label={label}>
      <button type="button" className="panel-fold" title={`Hide ${label}`} aria-label={`Hide ${label}`} onClick={() => setOpen(false)}>›</button>
      {children}
    </aside>
  )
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

/** Any number of the four elevations. None lit means none. */
export function Sides<T extends string>({ value, label, onChange }: { value: T[]; label: string; onChange: (v: T[]) => void }) {
  return (
    <div className="seg" role="group" aria-label={label}>
      {(['N', 'E', 'S', 'W'] as T[]).map((x) => (
        <button key={x} type="button" className={value.includes(x) ? 'on' : ''} aria-pressed={value.includes(x)}
          onClick={() => onChange(value.includes(x) ? value.filter((k) => k !== x) : [...value, x])}>{x}</button>
      ))}
    </div>
  )
}

export function FindingCard({ f }: { f: Finding }) {
  return (
    <details className="finding">
      <summary><Chip state={f.applies} /> <span className="label">{f.title}</span> <span className="dim">{f.target}</span></summary>
      <dl>
        <dt>Conditions</dt><dd>{f.conditions.join(' · ')}</dd>
        <dt>Action</dt><dd>{f.action}</dd>
        <dt>Mechanism</dt><dd>{f.mechanism}</dd>
        <dt>Calculated</dt><dd>{f.calculated}</dd>
        <dt>Missing</dt><dd>{f.missing_inputs.join(' · ') || 'none'}</dd>
        <dt>Next check</dt><dd>{f.next_check}</dd>
        <dt>Source</dt><dd className="dim">{f.source} ({f.rule_id} {f.rule_version})</dd>
      </dl>
    </details>
  )
}
