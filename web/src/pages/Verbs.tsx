// Verb palette: Operative Design operations applied to the masses selected in the viewport.
import { useState } from 'react'
import type { VerbSpec } from '../api'

// Small plan or elevation pictograms: dashed = before, solid = after.
const ICON: Record<string, string> = {
  extrude: 'M6 6h20v14H6z M12 20h8v8h-8z',
  merge: 'M5 8h14v12H5z M15 12h14v12H15z',
  lift: 'M5 6h24v10H5z M13 16h8v12h-8z',
  shift: 'M5 8h12v12H5z M17 12h12v12H17z',
  rotate: 'M8 8h18v12H8z M10 22l14-16 6 5-14 16z',
  notch: 'M5 6h16v8h8v14H5z',
  carve: 'M5 12h10V6h14v22H5z',
  puncture: 'M5 6h24v22H5z M14 14h6v6h-6z',
  taper: 'M5 28h24v-6h-4v-6h-4v-6h-4v-4h-4v22',
  array: 'M3 10h7v14H3z M13 10h7v14h-7z M23 10h7v14h-7z',
}

const GROUPS: [VerbSpec['group'], string][] = [['add', 'Add'], ['displace', 'Displace'], ['subtract', 'Subtract'], ['aggregate', 'Aggregate']]

export function Verbs({ verbs, selected, busy, onApply }: {
  verbs: VerbSpec[]; selected: string[]; busy: boolean
  onApply: (verb: string, params: Record<string, number | string>) => void
}) {
  const [open, setOpen] = useState<string | null>(null)
  const [vals, setVals] = useState<Record<string, number | string>>({})
  const spec = verbs.find((v) => v.name === open)
  const pick = (v: VerbSpec) => {
    setOpen(open === v.name ? null : v.name)
    setVals(Object.fromEntries(Object.entries(v.params).map(([k, p]) => [k, p.default])))
  }
  const enough = spec ? (spec.multi ? selected.length >= 2 : selected.length >= 1) : false
  return (
    <div className="verbs">
      <h2>Spatial verbs</h2>
      {GROUPS.map(([g, label]) => (
        <div key={g} className="verb-group">
          <small>{label}</small>
          <div className="verb-row">
            {verbs.filter((v) => v.group === g).map((v) => (
              <button key={v.name} type="button" title={v.summary} className={open === v.name ? 'on' : ''} onClick={() => pick(v)}>
                <svg viewBox="0 0 34 34" width="30" height="30" aria-hidden><path d={ICON[v.name] ?? ''} /></svg>
                <span>{v.name}</span>
              </button>
            ))}
          </div>
        </div>
      ))}
      {spec ? (
        <div className="verb-form">
          <p className="note">{spec.summary}</p>
          {Object.entries(spec.params).filter(([k]) => k !== 'cplane_deg').map(([k, p]) => (
            <label key={k} className="row2">
              <span>{k.replace('_', ' ')}</span>
              <input value={vals[k] ?? ''} onChange={(e) => {
                const raw = e.target.value
                setVals({ ...vals, [k]: typeof p.default === 'number' && raw !== '' && !Number.isNaN(Number(raw)) ? Number(raw) : raw })
              }} />
              <small className="dim">{p.help}</small>
            </label>
          ))}
          <button type="button" className="primary" disabled={!enough || busy} onClick={() => onApply(spec.name, vals)}>
            {enough ? `${spec.name} ${selected.length} selected` : spec.multi ? 'Select two or more masses' : 'Select a mass in the model'}
          </button>
        </div>
      ) : <p className="note">Pick a verb, select masses in the model, then apply. Each application is a new option you can undo.</p>}
    </div>
  )
}
