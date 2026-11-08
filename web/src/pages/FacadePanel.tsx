// The facade system, window frame and glass, saved in the brief. Their U-values, g-value and light
// transmittance go into the daylight, energy and comfort study for every option. The panel shows
// the working: U-values by ISO 6946, ISO 10077-1 or ISO 12631, and the ISO 13788 surface checks for
// the coldest month, each with where its numbers came from.
import type { EnvelopeInfo } from '../api'
import type { Brief, Envelope } from '../contract/types'
import { Seg } from '../ui'

const SYSTEMS: [Envelope['system'], string][] = [['rainscreen', 'Rainscreen'], ['curtain_wall', 'Curtain wall'], ['masonry_cavity', 'Masonry cavity'], ['precast', 'Precast']]
const FRAMES: [Envelope['frame'], string][] = [['aluminium', 'Aluminium'], ['pvc', 'PVC-U'], ['timber', 'Timber'], ['steel', 'Steel']]
const GLASSES: [Envelope['glass'], string][] = [['double_solar', 'Double, solar'], ['double_low_e', 'Double, low-e'], ['triple', 'Triple']]
export const DEFAULT_ENVELOPE: Envelope = { system: 'rainscreen', frame: 'aluminium', glass: 'double_solar' }
const u = (v: number | undefined) => (v === undefined ? '–' : `${v.toFixed(2)} W/m²K`)

export function FacadePanel({ brief, info, busy, apply }: { brief: Brief; info: EnvelopeInfo | null; busy: boolean; apply: (b: Brief) => void }) {
  const ev = brief.envelope ?? DEFAULT_ENVELOPE
  const set = (next: Partial<Envelope>) => { if (!busy) apply({ ...brief, envelope: { ...ev, ...next } }) }
  const cw = ev.system === 'curtain_wall'
  const surf = info?.surface
  return (
    <div className="facade-panel" data-envelope>
      <h2>Wall and windows</h2>
      <div className="row2"><span>System</span><Seg value={ev.system} options={SYSTEMS} onChange={(system) => set({ system })} /></div>
      {cw ? null : <div className="row2"><span>Frame</span><Seg value={ev.frame} options={FRAMES} onChange={(frame) => set({ frame })} /></div>}
      <div className="row2"><span>Glass</span><Seg value={ev.glass} options={GLASSES} onChange={(glass) => set({ glass })} /></div>
      {info ? (
        <>
          <table className="grid">
            <tbody>
              {cw ? (
                <>
                  <tr><td>Curtain wall, whole (ISO 12631)</td><td>{u(info.curtain_wall?.u)}</td></tr>
                  <tr><td>Vision part</td><td>{u(info.facade.u_window)}</td></tr>
                  <tr><td>Spandrel part</td><td>{u(info.facade.u_wall)}</td></tr>
                </>
              ) : (
                <>
                  <tr><td>Wall (ISO 6946)</td><td>{u(info.wall?.u)}</td></tr>
                  <tr><td className="dim">of which ties and fixings</td><td className="dim">{u(info.wall?.du_fixings)}</td></tr>
                  <tr><td>Window (ISO 10077-1)</td><td>{u(info.window?.u)}</td></tr>
                  <tr><td className="dim">glass share of the opening</td><td className="dim">{Math.round((info.window?.glass_share ?? 0) * 100)}%</td></tr>
                </>
              )}
              <tr><td>Facade average at {Math.round(info.wwr * 100)}% glass</td><td><b>{u(info.facade.u_mean)}</b></td></tr>
              <tr><td>Glass g-value / light</td><td>{info.facade.g_glass} / {Math.round(info.facade.vt * 100)}%</td></tr>
            </tbody>
          </table>
          {surf ? (
            <>
              <h2>Cold surfaces, coldest month ({surf.outside_c.toFixed(1)} °C outside)</h2>
              <table className="grid surface">
                <thead><tr><th>Part</th><th>fRsi</th><th>Needs</th><th /></tr></thead>
                <tbody>
                  {surf.parts.map((p) => (
                    <tr key={p.part} title={p.source}>
                      <td>{p.part}</td>
                      <td>{p.f_rsi === null ? '–' : p.f_rsi.toFixed(2)}</td>
                      <td>{p.need.toFixed(2)} {p.criterion === 'mould' ? 'mould' : 'dew'}</td>
                      <td>{p.ok === null ? <span className="dim">not assessed</span> : p.ok ? <span className="ok">pass</span> : <span className="bad">fail</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="note">ISO 13788 at {surf.inside_c} °C and {Math.round(surf.inside_rh * 100)}% inside (dew point {surf.dew_point_c.toFixed(1)} °C, as in the ABECE checks). Walls must keep their surface under 80% humidity (mould); glass, frames and junctions above the dew point. Junction factors come from the ABECE THERM models, so other frames are not assessed.</p>
            </>
          ) : null}
          <details className="more"><summary>Where the values come from</summary>
            {Object.entries(info.sources).filter(([, v]) => v).map(([k, v]) => <p key={k} className="note"><b>{k}</b>: {v}</p>)}
          </details>
        </>
      ) : <p className="note">Working out the facade…</p>}
    </div>
  )
}
