import { useState } from 'react'
// Use case: compare and hand over. Options side by side, then the decision sheet or Rhino.
import { fmt, metric } from '../format'
import type { Study } from '../study'
import { export3dm, exportGlb } from '../viewport/export'
import { Empty } from './RulesPage'

const ROWS: [string, string, 'metrics' | 'solar' | 'performance'][] = [
  ['gfa', 'Floor area', 'metrics'], ['far', 'FAR', 'metrics'], ['units_est', 'Homes, about', 'metrics'],
  ['coverage', 'Lot coverage', 'metrics'], ['max_height', 'Height', 'metrics'], ['open_ground', 'Open ground', 'metrics'],
  ['sun2h_mar21', 'Open ground with 2 h sun, 21 Mar', 'solar'], ['facade_sun_S_dec21', 'Sun on south walls, 21 Dec', 'solar'],
  ['daylit_rooms', 'Rooms with enough daylight', 'performance'], ['heating', 'Heating', 'performance'],
  ['cooling', 'Cooling', 'performance'], ['overheating', 'Overheating, no cooling', 'performance'],
]

export function DecidePage({ s }: { s: Study }) {
  const [exportNote, setExportNote] = useState<string | null>(null)
  if (!s.site || !s.pid) return <Empty go={() => s.go('site')} />
  const handover = async (kind: '3dm' | 'glb') => {
    if (!s.view || !s.local) return
    const h = { optionId: s.view.option.id, masses: s.view.option.masses, local: s.local,
      origin: s.local.local_origin, crs: s.local.crs }
    setExportNote(`Writing .${kind}…`)
    try {
      await (kind === '3dm' ? export3dm(h) : exportGlb(h))
      setExportNote(kind === '3dm'
        ? `Saved ${h.optionId}.3dm: metres, local frame (${h.crs} minus ${h.origin.x}, ${h.origin.y}); masses as solids (courts as closed meshes) with storeys as user text; context and site on their own layers.`
        : `Saved ${h.optionId}.glb: metres, Y up as glTF expects; groups Masses (storeys in extras), Context and Site.`)
    } catch (e) { setExportNote(`Export failed: ${(e as Error).message}`) }
  }
  const views = s.compare.length ? s.compare : s.view ? [s.view] : []
  return (
    <div className="page page-decide">
      <div className="decide">
        <h1>Compare and hand over</h1>
        <p className="lead">Same lot{views.some((v) => v.freshness.geometry === 'stale') ? '. Some options below were built before the latest brief' : ', same brief'}. {s.compare.length ? `${s.compare.length} ${s.compare.length === 1 ? "option" : "options"} in the comparison.` : 'Add options from Design to compare them.'}</p>
        {views.length ? (
          <table className="compare">
            <thead>
              <tr>
                <th />
                {views.map((v) => (
                  <th key={v.option.id} className={v.option.id === s.view?.option.id ? 'on' : ''}>
                    <button type="button" className="link" onClick={() => s.openOption(v.option.id)}>{v.option.id}</button>
                    <div className="dim">{v.option.family} · {Math.max(0, ...v.option.masses.map((m) => m.floors))} st{v.option.locks.length ? ` · ${v.option.locks.length} locked` : ''}</div>
                    {s.compare.some((c) => c.option.id === v.option.id) ? (
                      <button type="button" className="link dim" onClick={() => s.saveCompare(s.compare.filter((c) => c.option.id !== v.option.id))}>remove</button>
                    ) : null}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {ROWS.map(([k, label, run]) => (
                <tr key={k}>
                  <td>{label}</td>
                  {views.map((v) => { const x = metric(v.runs[run]?.metrics, k); return <td key={v.option.id}>{x ? fmt(x.value, x.unit, k) : '–'}</td> })}
                </tr>
              ))}
              <tr>
                <td>Failing checks</td>
                {views.map((v) => {
                  const all = [...(v.runs.metrics?.checks ?? []), ...(v.runs.solar?.checks ?? []), ...(v.runs.structure?.checks ?? [])]
                  const f = all.filter((c) => c.assessment === 'fail')
                  const open = all.filter((c) => c.assessment === 'unassessed').length
                  return (
                    <td key={v.option.id} className={f.length ? 'bad' : open ? '' : 'good'}>
                      {f.length ? f.map((c) => c.label).join('; ') : 'none'}{open ? ` · ${open} not assessed` : ''}
                    </td>
                  )
                })}
              </tr>
              <tr>
                <td>These numbers</td>
                {views.map((v) => {
                  const failed = Object.values(v.runs).filter((r) => r?.exec_state === 'error').map((r) => r?.study)
                  const waiting = v.pending ?? []
                  const old = v.freshness.geometry === 'stale'
                  const words = [
                    old ? 'built before the latest brief' : null,
                    failed.length ? `did not run: ${failed.join(', ')}` : null,
                    waiting.length && !old ? `still working: ${waiting.join(', ')}` : null,
                  ].filter(Boolean)
                  return <td key={v.option.id} className={failed.length || old ? 'bad' : ''}>{words.length ? words.join('; ') : 'current'}</td>
                })}
              </tr>
            </tbody>
          </table>
        ) : null}
        {s.view ? (
          <div className="handover">
            <h2>Hand over {s.view.option.id}</h2>
            <div className="actions">
              <button type="button" className="primary" onClick={s.sheet}>Decision sheet</button>
              <button type="button" onClick={s.rhino}>{s.rhinoHost ? 'Bake into Rhino' : 'Rhino payload (JSON)'}</button>
              {s.local ? (
                <>
                  <button type="button" onClick={() => handover('3dm')}>Download .3dm</button>
                  <button type="button" onClick={() => handover('glb')}>Download .glb</button>
                </>
              ) : null}
            </div>
            {exportNote ? <p className="note">{exportNote}</p> : null}
            <p className="note">The decision sheet records the plan, numbers, checks, unknowns, sources and the alternatives considered. Daylight, heating, cooling and overheating describe assumed rooms behind the walls, not the whole building, and are not LEED, LM-83 or code results.</p>
          </div>
        ) : null}
      </div>
    </div>
  )
}
