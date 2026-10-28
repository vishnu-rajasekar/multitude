import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, type ExploreResult, type OptionView, type RepairResult, type StudyArea } from './api'
import { rhinoHost, sendToHost } from './bridge'
import type { Brief, DesignParams, RefreshInfo, SiteAppraisal } from './contract/types'
import { MapView } from './MapView'
import { BriefPanel, CompareTray, DesignPanel, OptionPanel, SitePanel } from './panels'

const DEFAULT_PARAMS: DesignParams = {
  family: 'court', floors: 5, depth_m: 10, edge_offset_m: 0, passage_side: null, passage_width_m: 6,
  step_side: null, step_floors: 2, bar_axis: 'east_west', connector: false,
}

type Intent = 'explore' | 'develop'

/** Keep the active project in the URL so a reload (or a shared link) restores the study. */
function setUrlProject(pid: string | null) {
  const q = new URLSearchParams(window.location.search)
  if (pid) q.set('pid', pid)
  else q.delete('pid')
  window.history.replaceState(null, '', `${window.location.pathname}?${q.toString()}`)
}

export default function App() {
  const [area, setArea] = useState<StudyArea | null>(null)
  const [appraisal, setAppraisal] = useState<SiteAppraisal[]>([])
  const [saved, setSaved] = useState<{ id: string; name: string; options: number }[]>([])
  const [siteBbl, setSiteBbl] = useState<string>('')
  const [pid, setPid] = useState<string | null>(null)
  const [brief, setBrief] = useState<Brief | null>(null)
  const [savedBrief, setSavedBrief] = useState<string>('')
  const [params, setParams] = useState<DesignParams>(DEFAULT_PARAMS)
  const [mode, setMode] = useState<Intent>('explore')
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

  // The project that responses are allowed to update. A response for any other project (for
  // example one that finished after the user switched sites) is dropped.
  const live = useRef<string | null>(null)
  const current = (p: string) => live.current === p
  // Project create/load requests are numbered; only the newest one may install its result.
  const latest = useRef(0)
  // Same for choosing which option is shown: only the newest choice is saved and displayed.
  const choice = useRef(0)

  const run = useCallback(async (label: string, fn: () => Promise<void>) => {
    setBusy(true); setError(null)
    try { await fn() } catch (e) { setError(`${label}: ${(e as Error).message}`) } finally { setBusy(false) }
  }, [])

  const resetStudy = () => {
    setView(null); setCompare([]); setLocks([]); setExplore(null); setRepair(null)
    setMode('explore'); setBriefRefresh(null); setSelectedMass(null)
  }

  // A new project per site keeps every option comparable under the same site and brief.
  const newProject = useCallback((bbl: string, a: StudyArea) => run('project', async () => {
    const ticket = ++latest.current
    live.current = null; setPid(null); resetStudy(); setSiteBbl(bbl)
    const site = a.candidates.find((c) => c.bbl === bbl)
    const p = await api.createProject(`Study · ${site?.address ?? bbl}`, bbl)
    if (ticket !== latest.current) return  // a newer site or project was chosen meanwhile
    live.current = p.id; setPid(p.id); setUrlProject(p.id)
    setBrief(p.brief); setSavedBrief(JSON.stringify(p.brief))
  }), [run])

  const openProject = useCallback((id: string) => run('open project', async () => {
    const ticket = ++latest.current
    live.current = null; setPid(null); resetStudy()
    const pv = await api.project(id)
    const p = pv.project
    const views = await Promise.all(p.compare.map((o) => api.option(id, o)))
    const sel = p.selected ? await api.option(id, p.selected) : null
    if (ticket !== latest.current) return  // a newer site or project was chosen meanwhile
    live.current = id; setPid(id); setUrlProject(id); setSiteBbl(p.site_bbl)
    setBrief(p.brief); setSavedBrief(JSON.stringify(p.brief)); setCompare(views)
    if (sel) { setView(sel); setParams(sel.option.params); setLocks(sel.option.locks) }
  }), [run])

  useEffect(() => {
    run('load', async () => {
      const [a, ap, sv] = await Promise.all([api.studyArea(), api.appraisal(), api.projects()])
      setArea(a); setAppraisal(ap); setSaved(sv)
      const fromUrl = new URLSearchParams(window.location.search).get('pid')
      if (fromUrl && sv.some((s) => s.id === fromUrl)) await openProject(fromUrl)
      else await newProject(a.candidates[0].bbl, a)
    })
  }, [run, newProject, openProject])

  const generate = (p: DesignParams = params, intent: Intent = mode) => pid && run('generate', async () => {
    const ticket = ++choice.current  // generating also selects (server side), so it supersedes pending opens
    const develop = intent === 'develop' && view
    const v = await api.generate(pid, p, develop ? locks : [], develop ? view.option.id : null)
    if (!current(pid) || ticket !== choice.current) return
    setView(v); setSelectedMass(null); setRepair(null)
    setLocks(v.option.masses.filter((m) => m.locked).map((m) => m.id))
    setCompare((cs) => cs.map((c) => (c.option.id === v.option.id ? v : c)))
  })

  const applyBrief = () => pid && brief && run('brief', async () => {
    const info = await api.updateBrief(pid, brief)
    const v = view ? await api.option(pid, view.option.id) : null
    const cs = await Promise.all(compare.map((c) => api.option(pid, c.option.id)))
    if (!current(pid)) return
    setSavedBrief(JSON.stringify(brief)); setBriefRefresh(info); setView(v); setCompare(cs)
  })

  const toggleLock = (id: string) => {
    setLocks((ls) => (ls.includes(id) ? ls.filter((x) => x !== id) : [...ls, id]))
    setMode('develop')
  }

  const saveCompare = (next: OptionView[]) => pid && run('compare', async () => {
    setCompare(next)
    await api.compare(pid, next.map((c) => c.option.id))
  })

  const openOption = (id: string) => pid && run('open', async () => {
    const ticket = ++choice.current
    const v = await api.option(pid, id)
    if (!current(pid) || ticket !== choice.current) return  // a newer choice was made meanwhile
    await api.select(pid, id)  // save only the choice that is actually shown
    if (!current(pid) || ticket !== choice.current) return
    setView(v); setParams(v.option.params); setLocks(v.option.locks)
  })

  const rhino = () => pid && view && run('rhino', async () => {
    if (rhinoHost) { sendToHost('bake', { pid, oid: view.option.id }); return }
    const payload = await api.rhino(pid, view.option.id)
    const url = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 1)], { type: 'application/json' }))
    const a = document.createElement('a'); a.href = url; a.download = `${view.option.id}.rhino.json`; a.click()
    URL.revokeObjectURL(url)
  })

  const sheet = () => pid && view && window.open(`/sheet.html?pid=${pid}&oid=${view.option.id}`, '_blank')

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
        {saved.length ? (
          <select className="saved" value="" onChange={(e) => e.target.value && openProject(e.target.value)}
            onFocus={() => api.projects().then(setSaved, () => undefined)}>
            <option value="">open saved study…</option>
            {saved.map((s) => <option key={s.id} value={s.id}>{s.name} · {s.options} options · {s.id}</option>)}
          </select>
        ) : null}
        {pid ? <span className="dim">{pid} · autosaved</span> : null}
      </header>
      {error ? <div className="error" onClick={() => setError(null)}>{error}</div> : null}
      <aside className="left">
        {area ? <SitePanel sites={area.candidates} appraisal={appraisal} selected={siteBbl}
          onSelect={(bbl) => bbl !== siteBbl && newProject(bbl, area)} /> : null}
        {brief ? <BriefPanel brief={brief} onChange={setBrief} onApply={applyBrief}
          dirty={JSON.stringify(brief) !== savedBrief} refresh={briefRefresh} /> : null}
        <DesignPanel params={params} onParams={setParams} mode={mode} onMode={setMode} current={view}
          locks={locks} onToggleLock={toggleLock} selectedMass={selectedMass} onSelectMass={setSelectedMass}
          onGenerate={() => generate()} busy={busy || !pid}
          onExplore={() => pid && run('explore', async () => {
            const r = await api.explore(pid, 40, 1)
            if (current(pid)) setExplore(r)
          })}
          explore={explore} onPickExplore={(p) => { setParams(p); setMode('explore'); generate(p, 'explore') }} />
      </aside>
      <main>
        {area && siteBbl ? <MapView area={area} siteBbl={siteBbl} masses={view?.geojson ?? null} sun={sun}
          selectedMass={selectedMass} onSelectMass={setSelectedMass} /> : null}
        {site ? <div className="map-label">{site.address} · BBL {site.bbl} · {site.zone_dist1} · EPSG:32118 metres</div> : null}
      </main>
      <aside className="right">
        <OptionPanel view={view} solarDay={solarDay} onSolarDay={setSolarDay}
          onPin={() => view && saveCompare([...compare.filter((c) => c.option.id !== view.option.id), view].slice(-4))}
          repair={repair} busy={busy} onSheet={sheet}
          onRepair={() => pid && view && run('repair', async () => {
            const r = await api.repair(pid, view.option.id, locks)
            if (current(pid)) setRepair(r)
          })}
          onPickRepair={(p) => { setParams(p); setMode('develop'); generate(p, 'develop') }}
          pinned={!!view && compare.some((c) => c.option.id === view.option.id)} onRhino={rhino} rhinoHost={rhinoHost} />
      </aside>
      <footer>
        <CompareTray views={compare} onOpen={openOption}
          onRemove={(id) => saveCompare(compare.filter((c) => c.option.id !== id))} currentId={view?.option.id ?? null} />
      </footer>
    </div>
  )
}
