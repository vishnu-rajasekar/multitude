// The history tray: the recipe, then each edit in order. Any edit can be switched off, changed,
// moved or taken out, and everything after it plays again.
import { useState } from 'react'
import type { OptionView, VerbSpec } from '../api'
import type { Edit } from '../contract/types'

const SKIP = new Set(['verb', 'new_ids', 'footprint', 'mass_id', 'points', 'curve_id', 'circle', 'closed', 'cutters', 'ox', 'oy', 'mx', 'my', 'nx', 'ny', 'ax', 'ay', 'bx', 'by', 'angle_axis'])
const NAME: Record<string, string> = { add: 'draw', storeys: 'storeys', wall: 'push wall', outline: 'redraw plan', difference: 'cut', extrude: 'ExtrudeCrv' }

function label(e: Edit) {
  if (e.kind === 'verb') return String((e.params as { verb?: string }).verb)
  if (e.kind === 'curve') {
    const p = e.params as { closed?: boolean; circle?: unknown }
    return p.circle ? 'circle' : p.closed ? 'closed curve' : 'curve'
  }
  return NAME[e.kind] ?? e.kind
}
const title = (x: string) => x[0].toUpperCase() + x.slice(1)

function short(ids: string[] | undefined) {
  if (!ids?.length) return ''
  const tail = (x: string) => x.replace(/^court\.wing\./, '').replace(/^bars\./, '').replace(/^fill\./, '')
  return ids.length > 2 ? `${tail(ids[0])} +${ids.length - 1}` : ids.map(tail).join(', ')
}

function recipeLine(v: OptionView) {
  const p = v.option.params
  if (v.option.family === 'court') return `Court · ${p.floors} st · ${p.depth_m} m deep`
  if (v.option.family === 'bars') return `Bars · ${p.floors} st · ${p.depth_m} m deep`
  if (v.option.family === 'fill') return 'Fill to the target'
  return v.option.base_masses?.length ? `Recipe set aside · ${v.option.base_masses.length} masses kept` : 'An empty lot'
}

export function EditList({ view, verbs, onChange }: { view: OptionView | null; verbs: VerbSpec[]; onChange: (change: (edits: Edit[]) => Edit[]) => void }) {
  const [open, setOpen] = useState<string | null>(null)
  if (!view) return <p className="note">Your edits will be listed here. Changing the recipe plays them again.</p>
  const edits = view.option.edits ?? []
  const status = new Map(view.option.trace.filter((t) => (t.params as { edit?: string }).edit).map((t) => [(t.params as { edit: string }).edit, t]))
  // Each change names its edit by id and runs on the list as it is when its turn comes.
  const patch = (id: string, f: (e: Edit) => Edit) => onChange((list) => list.map((x) => (x.id === id ? f(x) : x)))
  const move = (id: string, by: number) => onChange((list) => {
    const next = [...list]
    const i = next.findIndex((x) => x.id === id)
    if (i < 0 || i + by < 0 || i + by >= next.length) return list
    const [x] = next.splice(i, 1)
    next.splice(i + by, 0, x)
    return next
  })
  return (
    <ol className="edits">
      <li className="edit base"><span className="edit-name">{recipeLine(view)}</span></li>
      {edits.map((e, i) => {
        const st = status.get(e.id)
        const skipped = e.enabled !== false && st && !st.applied
        const spec = e.kind === 'verb' ? verbs.find((x) => x.name === (e.params as { verb?: string }).verb) : null
        const numbers = Object.entries(e.params as Record<string, unknown>).filter(([k, x]) => !SKIP.has(k) && (typeof x === 'number' || typeof x === 'string'))
        return (
          <li key={e.id} className={`edit ${e.enabled === false ? 'off' : ''} ${skipped ? 'skipped' : ''}`} data-edit={label(e)}>
            <div className="edit-row">
              <button type="button" className="edit-name" title={st?.reason} aria-expanded={open === e.id} onClick={() => setOpen(open === e.id ? null : e.id)}>
                {title(label(e))} <span className="dim">{short(e.targets)}</span>
              </button>
              <span className="edit-tools">
                <button type="button" disabled={i === 0} title="Earlier" aria-label={`Move ${label(e)} earlier`} onClick={() => move(e.id, -1)}>↑</button>
                <button type="button" disabled={i === edits.length - 1} title="Later" aria-label={`Move ${label(e)} later`} onClick={() => move(e.id, 1)}>↓</button>
                <button type="button" title={e.enabled === false ? 'Switch on' : 'Switch off'} aria-label={`Switch ${label(e)} ${e.enabled === false ? 'on' : 'off'}`} onClick={() => patch(e.id, (x) => ({ ...x, enabled: x.enabled === false }))}>{e.enabled === false ? '○' : '●'}</button>
                <button type="button" title="Take out" aria-label={`Take out ${label(e)}`} onClick={() => onChange((list) => list.filter((x) => x.id !== e.id))}>×</button>
              </span>
            </div>
            {skipped ? <p className="edit-why">{st.reason}</p> : null}
            {open === e.id ? (
              <div className="edit-form">
                {numbers.length ? numbers.map(([k, x]) => (
                  <label key={k}>
                    <span>{k.replace('_', ' ')}</span>
                    <input defaultValue={String(x)} key={`${e.id}${k}${String(x)}`} title={spec?.params[k]?.help}
                      onKeyDown={(ev) => { if (ev.key === 'Enter') ev.currentTarget.blur() }}
                      onBlur={(ev) => {
                        const raw = ev.target.value
                        const val = typeof x === 'number' && !Number.isNaN(Number(raw)) ? Number(raw) : raw
                        if (val !== x) patch(e.id, (z) => ({ ...z, params: { ...(z.params as object), [k]: val } }))
                      }} />
                  </label>
                )) : <p className="note">{st?.reason}</p>}
              </div>
            ) : null}
          </li>
        )
      })}
    </ol>
  )
}
