import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, type ExploreResult, type OptionView, type RepairResult, type StudyArea } from './api'
import { rhinoHost, sendToHost } from './bridge'
import type { Brief, DesignParams, RefreshInfo, SiteAppraisal } from './contract/types'
import { MapView } from './MapView'
import { BriefPanel, CompareTray, DesignPanel, OptionPanel, SitePanel } from './panels'

const DEFAULT_PARAMS: DesignParams = {
  family: 'court', floors: 5, depth_m: 10, edge_offset_m: 0, passage_side: null, passage_width_m: 6,
  step_side: null, step_floors: 2, bar_axis: 'east_west', connector: false,
}

export default function App() {
  const [area, setArea] = useState<StudyArea | null>(null)
  const [appraisal, setAppraisal] = useState<SiteAppraisal[]>([])
  const [siteBbl, setSiteBbl] = useState<string>('')
  const [pid, setPid] = useState<string | null>(null)
  const [brief, setBrief] = useState<Brief | null>(null)
  const [savedBrief, setSavedBrief] = useState<string>('')
  const [params, setParams] = useState<DesignParams>(DEFAULT_PARAMS)
  const [mode, setMode] = useState<'explore' | 'develop'>('explore')
  const [view, setView] = useState<OptionView | null>(null)
  const [locks, setLocks] = useState<string[]>([])
  const [selectedMass, setSelectedMass] = useState<string | null>(null)
  const [solarDay, setSolarDay] = useState('mar21')
  const [explore, setExplore] = useState<ExploreResult | null>(null)
  const [compare, setCompare] = useState<OptionView[]>([])
  const [repair, setRepair] = useState<RepairResult | null>(null)
  const [briefRefresh, setBriefRefresh] = useState<RefreshInfo[] | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const run = useCallback(async (label: string, fn: () => Promise<void>) => {
    setBusy(true); setError(null)
    try { await fn() } catch (e) { setError(`${label}: ${(e as Error).message}`) } finally { setBusy(false) }
  }, [])

  useEffect(() => {
    run('load', async () => {
      const [a, ap] = await Promise.all([api.studyArea(), api.appraisal()])
      setArea(a); setAppraisal(ap); setSiteBbl(a.candidates[0].bbl)
    })
  }, [run])

  // A new project per site keeps every option comparable under the same site and brief.
  useEffect(() => {
    if (!siteBbl || !area) return
    const site = area.candidates.find((c) => c.bbl === siteBbl)
    run('project', async () => {
      const p = await api.createProject(`Study · ${site?.address ?? siteBbl}`, siteBbl)
      setPid(p.id); setBrief(p.brief!); setSavedBrief(JSON.stringify(p.brief))
      setView(null); setCompare([]); setLocks([]); setExplore(null); setRepair(null); setMode('explore'); setBriefRefresh(null)
    })
  }, [siteBbl, area, run])

  const generate = (p: DesignParams = params, forceDevelop = false) => pid && run('generate', async () => {
    const develop = (forceDevelop || mode === 'develop') && view
    const v = await api.generate(pid, p, develop ? locks : [], develop ? view.option.id : null)
    setView(v); setSelectedMass(null); setRepair(null)
    setLocks(v.option.masses.filter((m) => m.locked).map((m) => m.id))
    setCompare((cs) => cs.map((c) => (c.option.id === v.option.id ? v : c)))
  })

  const applyBrief = () => pid && brief && run('brief', async () => {
    const info = await api.updateBrief(pid, brief)
    setSavedBrief(JSON.stringify(brief)); setBriefRefresh(info)
    if (view) setView(await api.option(pid, view.option.id))
    setCompare(await Promise.all(compare.map((c) => api.option(pid, c.option.id))))
  })

  const toggleLock = (id: string) => {
    setLocks((ls) => (ls.includes(id) ? ls.filter((x) => x !== id) : [...ls, id]))
    setMode('develop')
  }

  const pin = () => pid && view && run('compare', async () => {
    const next = [...compare.filter((c) => c.option.id !== view.option.id), view].slice(-4)
    setCompare(next)
    await api.compare(pid, next.map((c) => c.option.id))
  })

  const unpin = (id: string) => pid && run('compare', async () => {
    const next = compare.filter((c) => c.option.id !== id)
    setCompare(next)
    await api.compare(pid, next.map((c) => c.option.id))
  })

  const openOption = (id: string) => pid && run('open', async () => {
    const v = await api.option(pid, id)
    setView(v); setParams(v.option.params); setLocks(v.option.locks)
  })

  const rhino = () => pid && view && run('rhino', async () => {
    if (rhinoHost) { sendToHost('bake', { pid, oid: view.option.id }); return }
    const payload = await api.rhino(pid, view.option.id)
    const url = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 1)], { type: 'application/json' }))
    const a = document.createElement('a'); a.href = url; a.download = `${view.option.id}.rhino.json`; a.click()
    URL.revokeObjectURL(url)
  })

  const sun = useMemo(() => view?.solar_points?.[solarDay] ?? null, [view, solarDay])
  const site = area?.candidates.find((c) => c.bbl === siteBbl)

  return (
    <div className={`app ${rhinoHost ? 'in-rhino' : ''}`}>
      <header>
        <b>MULTITUDE</b>
        <span className="dim">site → brief → concept → studies</span>
        <span className="dim">{area?.study_area.name}</span>
        <span className="spacer" />
        {busy ? <span className="busy">working…</span> : null}
        {pid ? <span className="dim">{pid} · autosaved</span> : null}
      </header>
      {error ? <div className="error" onClick={() => setError(null)}>{error}</div> : null}
      <aside className="left">
        {area ? <SitePanel sites={area.candidates} appraisal={appraisal} selected={siteBbl} onSelect={setSiteBbl} /> : null}
        {brief ? <BriefPanel brief={brief} onChange={setBrief} onApply={applyBrief}
          dirty={JSON.stringify(brief) !== savedBrief} refresh={briefRefresh} /> : null}
        <DesignPanel params={params} onParams={setParams} mode={mode} onMode={setMode} current={view}
          locks={locks} onToggleLock={toggleLock} selectedMass={selectedMass} onSelectMass={setSelectedMass}
          onGenerate={() => generate()} busy={busy || !pid}
          onExplore={() => pid && run('explore', async () => setExplore(await api.explore(pid, 40, 1)))}
          explore={explore} onPickExplore={(p) => { setParams(p); setMode('explore'); generate(p) }} />
      </aside>
      <main>
        {area && siteBbl ? <MapView area={area} siteBbl={siteBbl} masses={view?.geojson ?? null} sun={sun}
          selectedMass={selectedMass} onSelectMass={setSelectedMass} /> : null}
        {site ? <div className="map-label">{site.address} · BBL {site.bbl} · {site.zone_dist1} · EPSG:32118 metres</div> : null}
      </main>
      <aside className="right">
        <OptionPanel view={view} solarDay={solarDay} onSolarDay={setSolarDay} onPin={pin}
          repair={repair} busy={busy}
          onRepair={() => pid && view && run('repair', async () => setRepair(await api.repair(pid, view.option.id, locks)))}
          onPickRepair={(p) => { setParams(p); setMode('develop'); generate(p, true) }}
          pinned={!!view && compare.some((c) => c.option.id === view.option.id)} onRhino={rhino} rhinoHost={rhinoHost} />
      </aside>
      <footer>
        <CompareTray views={compare} onOpen={openOption} onRemove={unpin} currentId={view?.option.id ?? null} />
      </footer>
    </div>
  )
}
