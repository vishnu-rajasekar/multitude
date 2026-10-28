// Use case: find a lot. Dark citywide map, a few filters, a short list, and one lot card.
import { useMemo, useState } from 'react'
import { CityMap, FAMILY_COLOR, familyOf } from '../CityMap'
import { fmt } from '../format'
import type { Study } from '../study'

const BOROUGHS: [string, string][] = [['BK', 'Brooklyn'], ['BX', 'Bronx'], ['MN', 'Manhattan'], ['QN', 'Queens'], ['SI', 'Staten Is.']]
const SQFT = 0.09290304

export function SitePage({ s }: { s: Study }) {
  const [boroughs, setBoroughs] = useState<Set<string>>(new Set(BOROUGHS.map(([b]) => b)))
  const [family, setFamily] = useState<'all' | 'R6' | 'R7'>('all')
  const [minArea, setMinArea] = useState(1000)
  const [cityOwned, setCityOwned] = useState(false)
  const [query, setQuery] = useState('')
  const lots = s.city

  const shown = useMemo(() => (lots?.features ?? []).filter((f) => {
    const p = f.properties ?? {}
    return boroughs.has(p.Borough) && (family === 'all' || familyOf(p.ZoneDist1) === family)
      && p.LotArea * SQFT >= minArea && (!cityOwned || p.OwnerType === 'C')
      && (!query || `${p.Address} ${p.bbl}`.toLowerCase().includes(query.toLowerCase()))
  }), [lots, boroughs, family, minArea, cityOwned, query])
  const visible = useMemo(() => new Set(shown.map((f) => String(f.properties?.bbl))), [shown])
  const list = useMemo(() => [...shown].sort((a, b) => b.properties!.LotArea - a.properties!.LotArea).slice(0, 60), [shown])
  const sel = s.previewSite
  const za = sel?.zoning.analysis
  const lim = (k: string) => za?.limits.find((x) => x.key === k)
  const toggle = (b: string) => setBoroughs((cur) => { const n = new Set(cur); if (n.has(b)) n.delete(b); else n.add(b); return n })

  return (
    <div className="page page-site">
      <div className="canvas dark">
        {lots ? <CityMap lots={lots} visible={visible} selected={sel?.site.bbl ?? null} onSelect={s.preview} /> : null}
      </div>
      <aside className="float">
        <h1>Find a lot</h1>
        <p className="lead">Vacant lots in R6 and R7 districts, 5,000 sq ft or more. {shown.length} of {lots?.features.length ?? 0} shown.</p>
        <input className="search" type="search" placeholder="Search address or BBL" value={query} onChange={(e) => setQuery(e.target.value)} />
        <div className="chips">
          {BOROUGHS.map(([b, n]) => <button key={b} type="button" className={boroughs.has(b) ? 'on' : ''} onClick={() => toggle(b)}>{n}</button>)}
        </div>
        <div className="chips">
          {(['all', 'R6', 'R7'] as const).map((f) => (
            <button key={f} type="button" className={family === f ? 'on' : ''} onClick={() => setFamily(f)}>
              {f !== 'all' ? <i className="swatch" style={{ background: FAMILY_COLOR[f] }} /> : null}{f === 'all' ? 'All districts' : f}
            </button>
          ))}
          <button type="button" className={cityOwned ? 'on' : ''} onClick={() => setCityOwned(!cityOwned)}>City owned</button>
        </div>
        <label className="slider">
          <span>At least {minArea.toLocaleString('en-GB')} m²</span>
          <input type="range" min={460} max={10000} step={100} value={minArea} onChange={(e) => setMinArea(Number(e.target.value))} />
        </label>

        {sel ? (
          <div className="lot-card">
            <div className="lot-head"><b>{sel.site.address}</b><span>{sel.site.zone_dist1}</span></div>
            <div className="dim">BBL {sel.site.bbl} · {sel.site.owner_name || 'owner not listed'}</div>
            <dl className="facts">
              <dt>Lot area</dt><dd>{fmt(sel.site.site_area_m2, 'm2')}</dd>
              <dt>Lot type</dt><dd>{za?.lot_kind ?? '…'}</dd>
              {za?.supported ? (
                <>
                  <dt>Max floor area</dt><dd>{fmt(za.max_floor_area_m2, 'm2')}</dd>
                  <dt>Max FAR</dt><dd>{fmt((za.max_floor_area_m2 ?? 0) / za.lot_area_m2, 'ratio')}</dd>
                  <dt>Max height</dt><dd>{fmt(lim('max_height')?.value, 'm')}</dd>
                </>
              ) : <><dt>Zoning</dt><dd>not encoded</dd></>}
            </dl>
            <p className="note">Standard residences. Vacant in PLUTO does not mean available.</p>
            <button type="button" className="primary wide" disabled={!!s.busy} onClick={() => s.startStudy(sel.site.bbl)}>
              Study this lot →
            </button>
          </div>
        ) : <p className="note">Click a lot on the map or in the list.</p>}

        <ol className="lot-list">
          {list.map((f) => {
            const p = f.properties!
            return (
              <li key={p.bbl}>
                <button type="button" className={sel?.site.bbl === p.bbl ? 'on' : ''} onClick={() => s.preview(p.bbl)}>
                  <i className="swatch" style={{ background: FAMILY_COLOR[familyOf(p.ZoneDist1)] }} />
                  <span className="addr">{p.Address || `BBL ${p.bbl}`}</span>
                  <span className="dim">{p.Borough} · {p.ZoneDist1}</span>
                  <span className="num">{Math.round(p.LotArea * SQFT).toLocaleString('en-GB')} m²</span>
                </button>
              </li>
            )
          })}
        </ol>

        {s.saved.length ? (
          <details className="saved">
            <summary>Saved studies ({s.saved.length})</summary>
            {s.saved.slice(0, 12).map((x) => (
              <button key={x.id} type="button" className="link-row" onClick={() => s.openProject(x.id, 'design')}>
                {x.name} <span className="dim">{x.options} options</span>
              </button>
            ))}
          </details>
        ) : null}
      </aside>
    </div>
  )
}
