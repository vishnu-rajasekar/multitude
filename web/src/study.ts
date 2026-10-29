// The study: one project (site + brief + options) and every action on it.
// All pages read and change the study through this hook, so the request ordering rules live in
// one place: responses for a project the user has left are dropped, and only the newest
// create/open request and the newest option choice may install their results.
import { useCallback, useEffect, useRef, useState } from 'react'
import {
  api, type ExploreResult, type Fc, type OptionView, type PreparedSite, type RepairResult, type Track,
  type ClimateSummary, type LocalSite, type VerbSpec, type ZoningView,
} from './api'
import { rhinoHost, sendToHost } from './bridge'
import type { Brief, DesignParams, Mass, RefreshInfo } from './contract/types'

export const DEFAULT_PARAMS: DesignParams = {
  family: 'court', floors: 5, depth_m: 10, edge_offset_m: 0, passage_side: null, passage_width_m: 6,
  step_side: null, step_floors: 2, bar_axis: 'east_west', connector: false,
}

export type Intent = 'explore' | 'develop'
export type Page = 'site' | 'rules' | 'brief' | 'design' | 'evaluate' | 'decide'
export const PAGES: { id: Page; label: string; use: string }[] = [
  { id: 'site', label: 'Site', use: 'Find a lot' },
  { id: 'rules', label: 'Rules', use: 'What may be built' },
  { id: 'brief', label: 'Brief', use: 'What you want' },
  { id: 'design', label: 'Design', use: 'Shape options' },
  { id: 'evaluate', label: 'Evaluate', use: 'Climate, facade, structure' },
  { id: 'decide', label: 'Decide', use: 'Compare and hand over' },
]

/** Page and project live in the URL, so a reload or a shared link restores both. */
function readUrl(): { page: Page; pid: string | null } {
  const q = new URLSearchParams(window.location.search)
  const page = (window.location.hash.replace('#', '') || 'site') as Page
  return { page: PAGES.some((p) => p.id === page) ? page : 'site', pid: q.get('pid') }
}

function writeUrl(page: Page, pid: string | null) {
  const q = new URLSearchParams(window.location.search)
  if (pid) q.set('pid', pid)
  else q.delete('pid')
  window.history.replaceState(null, '', `${window.location.pathname}?${q.toString()}#${page}`)
}

export function useStudy() {
  const [page, setPageState] = useState<Page>(readUrl().page)
  const [city, setCity] = useState<Fc | null>(null)
  const [saved, setSaved] = useState<{ id: string; name: string; site_bbl: string; options: number }[]>([])
  // The lot being looked at on the Site page. Kept apart from the study's own site, so previewing
  // another lot never mixes two sites in one study (review round 4).
  const [previewSite, setPreviewSite] = useState<PreparedSite | null>(null)
  const [site, setSite] = useState<PreparedSite | null>(null)
  const [zoning, setZoning] = useState<ZoningView | null>(null)
  const [local, setLocal] = useState<LocalSite | null>(null)
  const [verbs, setVerbs] = useState<VerbSpec[]>([])
  const [climate, setClimate] = useState<ClimateSummary | null>(null)
  // Bumped when a different option is loaded (not on hand edits), so viewport undo restarts.
  const [epoch, setEpoch] = useState(0)
  const [pid, setPid] = useState<string | null>(null)
  const [brief, setBrief] = useState<Brief | null>(null)
  const [savedBrief, setSavedBrief] = useState('')
  const [params, setParams] = useState<DesignParams>(DEFAULT_PARAMS)
  const [mode, setMode] = useState<Intent>('explore')
  const [view, setView] = useState<OptionView | null>(null)
  const [locks, setLocks] = useState<string[]>([])
  const [selectedMass, setSelectedMass] = useState<string | null>(null)
  const [explore, setExplore] = useState<ExploreResult | null>(null)
  const [compare, setCompare] = useState<OptionView[]>([])
  const [repair, setRepair] = useState<RepairResult | null>(null)
  const [briefRefresh, setBriefRefresh] = useState<RefreshInfo[] | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const live = useRef<string | null>(null)
  const current = (p: string) => live.current === p
  const latest = useRef(0)
  const choice = useRef(0)
  const pidRef = useRef<string | null>(null)
  useEffect(() => { pidRef.current = pid }, [pid])
  const viewRef = useRef<OptionView | null>(null)
  // Revision of the shown option (bumped whenever it is replaced) and the number of option
  // requests still in flight. A brief refresh installs its result only if neither changed
  // (review round 5: a manual edit pending during a brief update could be replaced).
  const rev = useRef(0)
  const pending = useRef(0)
  useEffect(() => { viewRef.current = view }, [view])
  /** Show an option. The revision advances here, synchronously, not in an effect after React
   * renders, so a brief refresh started earlier can always tell it has been overtaken
   * (review round 6). */
  const install = (v: OptionView | null) => { rev.current++; viewRef.current = v; setView(v) }
  const track = async <T,>(p: Promise<T>): Promise<T> => {
    pending.current++
    try { return await p } finally { pending.current-- }
  }

  const go = useCallback((p: Page) => { setPageState(p); writeUrl(p, pidRef.current) }, [])

  const run = useCallback(async (label: string, fn: () => Promise<void>) => {
    setBusy(label); setError(null)
    try { await fn() } catch (e) { setError(`${label}: ${(e as Error).message}`) } finally { setBusy(null) }
  }, [])

  const resetStudy = () => {
    install(null); setCompare([]); setLocks([]); setExplore(null); setRepair(null)
    setMode('explore'); setBriefRefresh(null); setSelectedMass(null); setParams(DEFAULT_PARAMS)
  }

  /** Look at a lot before starting a study on it: fetches its surroundings and zoning. */
  const preview = useCallback((bbl: string) => run('loading lot', async () => {
    const ticket = ++latest.current
    const s = await api.prepare(bbl)
    if (ticket !== latest.current) return
    setPreviewSite(s)
  }), [run])

  const startStudy = useCallback((bbl: string) => run('starting study', async () => {
    const ticket = ++latest.current
    live.current = null; setPid(null); resetStudy()
    const s = previewSite?.site.bbl === bbl ? previewSite : await api.prepare(bbl)
    const p = await api.createProject(`Study · ${s.site.address ?? bbl}`, bbl)
    if (ticket !== latest.current) return
    const loc = await api.local(bbl)
    if (ticket !== latest.current) return
    live.current = p.id; setPid(p.id); setSite(s); setZoning(s.zoning); setLocal(loc)
    setBrief(p.brief); setSavedBrief(JSON.stringify(p.brief)); setEpoch((n) => n + 1)
    setPageState('rules'); writeUrl('rules', p.id)
  }), [run, previewSite])

  const openProject = useCallback((id: string, toPage?: Page) => run('opening study', async () => {
    const ticket = ++latest.current
    live.current = null; setPid(null); resetStudy()
    const pv = await api.project(id)
    const p = pv.project
    const [s, views, sel] = await Promise.all([
      api.prepare(p.site_bbl),
      Promise.all(p.compare.map((o) => api.option(id, o))),
      p.selected ? api.option(id, p.selected) : Promise.resolve(null),
    ])
    const [z, loc] = await Promise.all([api.zoning(p.site_bbl, p.brief.housing_track), api.local(p.site_bbl)])
    if (ticket !== latest.current) return
    live.current = id; setPid(id); setSite(s); setZoning(z); setLocal(loc); setEpoch((n) => n + 1)
    setBrief(p.brief); setSavedBrief(JSON.stringify(p.brief)); setCompare(views)
    if (sel) { install(sel); setParams(sel.option.params); setLocks(sel.option.locks) }
    const pg = toPage ?? readUrl().page
    setPageState(pg); writeUrl(pg, id)
  }), [run])

  useEffect(() => {
    run('loading', async () => {
      const [c, sv, vb, cl] = await Promise.all([api.city(), api.projects(), api.verbs(), api.climate()])
      setCity(c); setSaved(sv); setVerbs(vb); setClimate(cl)
      const { pid: fromUrl } = readUrl()
      if (fromUrl && sv.some((s) => s.id === fromUrl)) await openProject(fromUrl)
    })
  }, [run, openProject])

  const generate = (p: DesignParams = params, intent: Intent = mode) => pid && run('generating', async () => {
    const ticket = ++choice.current
    const develop = intent === 'develop' && view
    const v = await track(api.generate(pid, p, develop ? locks : [], develop ? view.option.id : null))
    if (!current(pid) || ticket !== choice.current) return
    install(v); setSelectedMass(null); setRepair(null); setParams(p); setEpoch((n) => n + 1)
    setLocks(v.option.masses.filter((m) => m.locked).map((m) => m.id))
    setCompare((cs) => cs.map((c) => (c.option.id === v.option.id ? v : c)))
  })

  const applyBrief = (next: Brief = brief!) => pid && run('updating brief', async () => {
    const info = await api.updateBrief(pid, next)
    const pv = await api.project(pid)
    // Refresh whatever option is shown when the response arrives, and install it only if no
    // newer choice or edit happened meanwhile (review round 4: an old brief response replaced
    // a newer hand edit).
    const ticket = choice.current
    const shown = viewRef.current
    const seen = rev.current
    const v = shown ? await api.option(pid, shown.option.id) : null
    const cs = await Promise.all(compare.map((c) => api.option(pid, c.option.id)))
    const z = site ? await api.zoning(site.site.bbl, pv.project.brief.housing_track) : null
    if (!current(pid)) return
    setBrief(pv.project.brief); setSavedBrief(JSON.stringify(pv.project.brief)); setBriefRefresh(info)
    if (z) setZoning(z)
    if (ticket !== choice.current || pending.current > 0 || seen !== rev.current) return
    install(v); setCompare(cs)
  })

  const setTrack = (t: Track) => brief && applyBrief({ ...brief, housing_track: t })

  const toggleLock = (id: string) => {
    setLocks((ls) => (ls.includes(id) ? ls.filter((x) => x !== id) : [...ls, id]))
    setMode('develop')
  }

  const saveCompare = (next: OptionView[]) => pid && run('saving', async () => {
    setCompare(next)
    await api.compare(pid, next.map((c) => c.option.id))
  })

  const pin = () => view && saveCompare([...compare.filter((c) => c.option.id !== view.option.id), view].slice(-4))

  const openOption = (id: string) => pid && run('opening option', async () => {
    const ticket = ++choice.current
    const v = await track(api.option(pid, id))
    if (!current(pid) || ticket !== choice.current) return
    await track(api.select(pid, id))
    if (!current(pid) || ticket !== choice.current) return
    install(v); setParams(v.option.params); setLocks(v.option.locks); setEpoch((n) => n + 1)
  })

  /** Save masses edited by hand in the viewport as a new option (studies rerun on the server). */
  const manualEdit = (masses: Mass[], note: string) => pid && run('saving edit', async () => {
    const ticket = ++choice.current
    const v = await track(api.manual(pid, masses, view?.option.id ?? null, note))
    if (!current(pid) || ticket !== choice.current) return
    install(v); setLocks(v.option.locks); setRepair(null); setMode('develop')
  })

  /** Apply a spatial verb to masses of the shown option; the result is a new option. */
  const applyVerb = (verb: string, targets: string[], params: Record<string, number | string>) => pid && view && run(verb, async () => {
    const ticket = ++choice.current
    const v = await track(api.applyVerb(pid, view.option.id, verb, targets, params, locks))
    if (!current(pid) || ticket !== choice.current) return
    install(v); setLocks(v.option.locks); setRepair(null); setMode('develop')
  })

  /** Fill the zoning envelope to the brief's target floor area (server recipe). */
  const fillEnvelope = () => pid && run('filling the envelope', async () => {
    const ticket = ++choice.current
    const v = await track(api.fill(pid))
    if (!current(pid) || ticket !== choice.current) return
    install(v); setLocks(v.option.locks); setRepair(null); setMode('develop'); setEpoch((n) => n + 1)
  })

  const runExplore = () => pid && run('exploring', async () => {
    const r = await api.explore(pid, 40, 1)
    if (current(pid)) setExplore(r)
  })

  const runRepair = () => pid && view && run('repairing', async () => {
    const r = await api.repair(pid, view.option.id, locks)
    if (current(pid)) setRepair(r)
  })

  const rhino = () => pid && view && run('rhino', async () => {
    if (rhinoHost) { sendToHost('bake', { pid, oid: view.option.id }); return }
    const payload = await api.rhino(pid, view.option.id)
    const url = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 1)], { type: 'application/json' }))
    const a = document.createElement('a'); a.href = url; a.download = `${view.option.id}.rhino.json`; a.click()
    URL.revokeObjectURL(url)
  })

  const sheet = () => pid && view && window.open(`/sheet.html?pid=${pid}&oid=${view.option.id}`, '_blank')

  const refreshSaved = () => api.projects().then(setSaved, () => undefined)

  return {
    page, go, city, saved, refreshSaved, previewSite, site, zoning, pid, brief, setBrief, savedBrief, params, setParams,
    mode, setMode, view, locks, selectedMass, setSelectedMass, explore, compare, repair, briefRefresh,
    busy, error, setError, preview, startStudy, openProject, generate, applyBrief, setTrack, toggleLock,
    saveCompare, pin, openOption, manualEdit, applyVerb, fillEnvelope, verbs, climate, local, epoch, runExplore, runRepair, rhino, sheet, rhinoHost,
  }
}

export type Study = ReturnType<typeof useStudy>
