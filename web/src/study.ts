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
import type { Brief, Check, DesignParams, Edit, Mass, Metric, RefreshInfo } from './contract/types'

export const DEFAULT_PARAMS: DesignParams = {
  family: 'court', floors: 5, depth_m: 10, edge_offset_m: 0, passage_sides: [], passage_width_m: 6,
  step_sides: [], step_floors: 2, bar_axis: 'east_west', connector: false,
}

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

/** In the undo history: no option at all, so the first drawing can be undone too (review round 9). */
const EMPTY_LOT = ''

const sameParams = (a: DesignParams, b: DesignParams) =>
  (Object.keys(a) as (keyof DesignParams)[]).every((k) => JSON.stringify(a[k]) === JSON.stringify(b[k]))

/** The server's reason, without the request details around it. */
function friendly(e: unknown): string {
  const m = (e as Error).message
  const j = m.match(/\{"detail":"(.*)"\}$/)
  return j ? j[1] : m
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
  // Masses and quick numbers while a slider moves, before anything is saved.
  const [draft, setDraft] = useState<{ masses: Mass[]; metrics?: Metric[]; checks?: Check[] } | null>(null)
  // Recipe settings on show but not yet kept: the model previews them until Regenerate. An edit in
  // the viewport or leaving the page keeps them too, so what the designer sees is never lost.
  const unsaved = useRef<DesignParams | null>(null)
  const [previewing, setPreviewing] = useState(false)
  // Bumped when the server refuses an edit, so the viewport puts back what it showed too early.
  const [resync, setResync] = useState(0)
  const [undoState, setUndoState] = useState({ past: 0, future: 0 })
  const [saving, setSaving] = useState(false)
  const [pid, setPid] = useState<string | null>(null)
  const [brief, setBrief] = useState<Brief | null>(null)
  const [savedBrief, setSavedBrief] = useState('')
  const [params, setParams] = useState<DesignParams>(DEFAULT_PARAMS)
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
  // Each opening of a project is its own session, known to the render that made a callback. A and
  // then A again are different sessions, so old work cannot come back to life (review round 10).
  const session = useRef(0)
  const [openSession, setOpenSession] = useState(0)
  const current = (p: string) => live.current === p && session.current === openSession
  // Bumped either side of a brief change. A studies answer asked for before the bump describes the
  // old brief, even if it arrives after, so it is dropped (review round 10).
  const briefRev = useRef(0)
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
  const locksWaiting = useRef(0)
  const locksRef = useRef<string[]>([])
  useEffect(() => { locksRef.current = locks }, [locks])
  const compareRef = useRef<OptionView[]>([])
  useEffect(() => { compareRef.current = compare }, [compare])
  /** Show an option. The revision advances here, synchronously, not in an effect after React
   * renders, so a brief refresh started earlier can always tell it has been overtaken
   * (review round 6). */
  const install = (v: OptionView | null) => { rev.current++; viewRef.current = v; setView(v) }
  const track = async <T,>(p: Promise<T>): Promise<T> => {
    pending.current++
    try { return await p } finally { pending.current-- }
  }

  // Undo walks the options as they were shown: each is kept whole, so stepping back is exact and
  // covers everything alike, whether a slider, a verb or a drag made the change.
  const past = useRef<string[]>([])
  const future = useRef<string[]>([])
  const syncUndo = () => setUndoState({ past: past.current.length, future: future.current.length })

  // Edits run one at a time, each on the result of the one before. Otherwise two quick moves would
  // both start from the same option and the second would lose the first.
  const queue = useRef<Promise<unknown>>(Promise.resolve())
  const inQueue = useRef(0)
  const queueRound = useRef(0)
  const enqueue = (fn: () => Promise<void>): Promise<void> => {
    inQueue.current++
    setSaving(true)
    // Work queued for a project the designer has since left is dropped, not run against the new
    // one (review round 9: it sent project A's edit with project B's option).
    const owner = session.current
    const guarded = () => (session.current === owner ? fn() : Promise.resolve())
    const next = queue.current.then(guarded, guarded)
    const round = queueRound.current
    const done = () => {
      if (round !== queueRound.current) return // from a queue given up on
      inQueue.current--
      if (!inQueue.current) setSaving(false)
    }
    queue.current = next.then(done, done)
    return next
  }

  // The slow studies follow an edit: they start once the designer pauses, one run at a time, for
  // the option then on show. Modelling never waits for them.
  const studyTimer = useRef(0)
  const previewWanted = useRef<DesignParams | null>(null)
  const previewRunning = useRef(false)
  const previewTicket = useRef(0)
  const studyRunning = useRef(false)
  const studySoon = (delay = 500) => {
    window.clearTimeout(studyTimer.current)
    studyTimer.current = window.setTimeout(runStudies, delay)
  }
  const runStudies = async () => {
    // Everything here reads refs, not this render's values: a timer or a late reply can outlive the
    // project it was started for, and must neither answer for nor reschedule the next one
    // (review round 11: a late reply from A cancelled B's studies, which then never ran).
    const p = pidRef.current, shown = viewRef.current, opened = session.current, rev = briefRev.current
    if (!p || !shown?.pending?.length) return
    if (studyRunning.current || inQueue.current) { studySoon(300); return }
    const stillOpen = () => session.current === opened && live.current === p
    studyRunning.current = true
    try {
      const v = await api.studies(p, shown.option.id)
      if (!stillOpen()) return
      if (rev !== briefRev.current) { studySoon(); return }
      if (viewRef.current?.option.id === shown.option.id) {
        viewRef.current = v
        setView(v)
      }
      setCompare((cs) => cs.map((c) => (c.option.id === v.option.id ? v : c)))
    } catch (e) {
      if (stillOpen()) setError(`studies: ${(e as Error).message}`)
      return
    } finally {
      studyRunning.current = false
    }
    if (viewRef.current?.pending?.length && viewRef.current.option.id !== shown.option.id) studySoon()
  }

  /** Show the result of a change: it joins the undo history and its slow studies get scheduled. */
  const adopt = (v: OptionView, history = true) => {
    const prev = viewRef.current?.option.id ?? EMPTY_LOT
    if (history && prev !== v.option.id) { past.current.push(prev); future.current = []; syncUndo() }
    install(v); setRepair(null)
    // A lock still waiting its turn outranks this answer, which was asked for before it. Showing the
    // answer's locks would let the next request save them, undoing the lock (review round 13).
    if (!locksWaiting.current) setLocks(v.option.locks)
    // Settings moved since this was asked for stay on show, still waiting for Regenerate.
    if (!unsaved.current) { setDraft(null); setParams(v.option.params) }
    setCompare((cs) => cs.map((c) => (c.option.id === v.option.id ? v : c)))
    studySoon()
  }

  const keepRef = useRef<() => boolean>(() => false)
  // A preview kept on leaving the page is a promise: opening another project waits for it, since
  // that drops whatever is still queued for this one. A slow save is waited for (review 13); one
  // that never answers must not stop every later opening, so after a minute the designer is told
  // the settings may not be saved, and the project opens (review 14).
  const leaving = useRef<Promise<unknown> | null>(null)
  const go = useCallback((p: Page) => {
    if (keepRef.current()) leaving.current = queue.current
    setPageState(p); writeUrl(p, pidRef.current)
  }, [])
  const afterLeaving = async () => {
    // Every opening waits on the same save, so a second one cannot slip past it (review round 15).
    const wait = leaving.current
    if (!wait) return
    const timedOut = await Promise.race([
      wait.then(() => false, () => false),
      new Promise<boolean>((ok) => window.setTimeout(() => ok(true), 60000)),
    ])
    // Only the first to finish waiting acts on it: a later timeout belongs to the past and must not
    // reset the queue of whichever project is open by then (review round 16).
    const first = leaving.current === wait
    if (first) leaving.current = null
    if (!timedOut || !first) return
    setError('The last project was still saving after a minute. Its latest settings may not be saved.')
    // The next project's work must not queue behind a request that never answers.
    queueRound.current++
    queue.current = Promise.resolve()
    inQueue.current = 0
    setSaving(false)
  }

  const run = useCallback(async (label: string, fn: () => Promise<void>) => {
    setBusy(label); setError(null)
    try { await fn() } catch (e) { setError(`${label}: ${(e as Error).message}`) } finally { setBusy(null) }
  }, [])

  const resetStudy = () => {
    install(null); setCompare([]); setLocks([]); setExplore(null); setRepair(null); setDraft(null)
    setBriefRefresh(null); setSelectedMass(null); setParams(DEFAULT_PARAMS)
    past.current = []; future.current = []; syncUndo()
    window.clearTimeout(studyTimer.current)
    previewTicket.current++
    previewWanted.current = null
    unsaved.current = null
    locksWaiting.current = 0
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
    await afterLeaving()
    if (ticket !== latest.current) return
    live.current = null; session.current++; setPid(null); resetStudy()
    const s = previewSite?.site.bbl === bbl ? previewSite : await api.prepare(bbl)
    const p = await api.createProject(`Study · ${s.site.address ?? bbl}`, bbl)
    if (ticket !== latest.current) return
    const loc = await api.local(bbl)
    if (ticket !== latest.current) return
    live.current = p.id; setOpenSession(session.current); setPid(p.id); setSite(s); setZoning(s.zoning); setLocal(loc)
    setBrief(p.brief); setSavedBrief(JSON.stringify(p.brief))
    setPageState('rules'); writeUrl('rules', p.id)
  }), [run, previewSite])

  const openProject = useCallback((id: string, toPage?: Page) => run('opening study', async () => {
    const ticket = ++latest.current
    await afterLeaving()
    if (ticket !== latest.current) return
    live.current = null; session.current++; setPid(null); resetStudy()
    const pv = await api.project(id)
    const p = pv.project
    const [s, views, sel] = await Promise.all([
      api.prepare(p.site_bbl),
      Promise.all(p.compare.map((o) => api.option(id, o))),
      p.selected ? api.option(id, p.selected) : Promise.resolve(null),
    ])
    const [z, loc] = await Promise.all([api.zoning(p.site_bbl, p.brief.housing_track), api.local(p.site_bbl)])
    if (ticket !== latest.current) return
    live.current = id; setOpenSession(session.current); setPid(id); setSite(s); setZoning(z); setLocal(loc)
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

  /** Build from a recipe. `keepEdits` plays this option's edits on the new base; without it the
   * option starts clean, which is what a pick from Explore means. */
  const generate = (p: DesignParams = params, keepEdits = true) => {
    unsaved.current = null
    previewTicket.current++
    previewWanted.current = null
    return buildNext(p, keepEdits)
  }
  // The locks are those of the moment this was asked for: a lock chosen after a preview applies to
  // what that preview becomes, so it must not be copied from the option before it (review round 12).
  const buildNext = (p: DesignParams, keepEdits: boolean, held = locksRef.current) => pid && enqueue(async () => {
    const ticket = ++choice.current
    const shown = viewRef.current
    const keep = keepEdits && shown ? shown : null
    try {
      const v = await track(api.generate(pid, p, keep ? held : [], keep ? keep.option.id : null, keep ? keep.option.edits ?? [] : []))
      if (!current(pid) || ticket !== choice.current) return
      setSelectedMass(null)
      adopt(v)
    } catch (e) { if (current(pid)) { setError(`building: ${(e as Error).message}`); setDraft(null) } }
  })

  // Any recipe setting: the masses and quick numbers follow at once, nothing is kept until
  // Regenerate.
  const previewParams = (p: DesignParams) => {
    setParams(p)
    unsaved.current = p
    if (!pid) return
    previewWanted.current = p
    if (previewRunning.current) return
    previewRunning.current = true
    setPreviewing(true)
    const loop = async () => {
      try {
        while (previewWanted.current && current(pid)) {
          const next = previewWanted.current
          previewWanted.current = null
          const ticket = previewTicket.current
          const shown = viewRef.current
          const r = await api.preview(pid, next, shown ? locksRef.current : [], shown?.option.id ?? null, shown?.option.edits ?? [])
          if (ticket === previewTicket.current && current(pid)) setDraft({ masses: r.masses, metrics: r.metrics, checks: r.checks })
        }
      } catch (e) { if (current(pid)) setError(`preview: ${(e as Error).message}`) } finally {
        previewRunning.current = false
        setPreviewing(false)
      }
    }
    void loop()
  }
  /** Keep the settings on show. */
  const commitParams = (p: DesignParams = params) => generate(p, true)
  /** Back to the settings of the option that is kept. */
  const revertParams = () => {
    unsaved.current = null
    previewTicket.current++
    previewWanted.current = null
    setDraft(null)
    setParams(viewRef.current?.option.params ?? DEFAULT_PARAMS)
  }
  // Modelling works on what is on show, so settings still waiting are kept first, in queue order.
  const keepShown = () => {
    if (!unsaved.current) return false
    void generate(unsaved.current, true)
    return true
  }
  useEffect(() => { keepRef.current = keepShown })

  /** One new edit from the viewport. */
  const addEdit = (edit: Edit, done?: (accepted: boolean) => void) => pid && (keepShown(), enqueue(async () => {
    const ticket = ++choice.current
    try {
      const v = await track(api.addEdit(pid, viewRef.current?.option.id ?? null, edit, locksRef.current))
      if (!current(pid) || ticket !== choice.current) { done?.(false); return }
      adopt(v)
      done?.(true)
    } catch (e) {
      done?.(false)
      if (!current(pid)) return
      setError(friendly(e))
      setResync((n) => n + 1)
    }
  }))

  /** Change the list of edits itself: switch one off, change a value, take one out, reorder.
   * Given as a change, not a finished list, and applied when its turn in the queue comes, so an
   * edit still on its way is kept (review round 9: a queued list replaced it). */
  const setEdits = (change: (edits: Edit[]) => Edit[]) => pid && (keepShown(), enqueue(async () => {
    const shown = viewRef.current
    if (!shown) return
    const ticket = ++choice.current
    try {
      const v = await track(api.generate(pid, shown.option.params, locksRef.current, shown.option.id, change(shown.option.edits ?? [])))
      if (!current(pid) || ticket !== choice.current) return
      adopt(v)
    } catch (e) { if (current(pid)) { setError(friendly(e)); setResync((n) => n + 1) } }
  }))

  const stepTo = async (oid: string) => {
    if (!pid) return
    const ticket = ++choice.current
    if (oid === EMPTY_LOT) {
      await api.select(pid, null)
      if (!current(pid) || ticket !== choice.current) return
      install(null); setDraft(null); setLocks([]); setRepair(null)
      return
    }
    const v = await track(api.optionNow(pid, oid))
    await api.select(pid, oid)
    if (!current(pid) || ticket !== choice.current) return
    adopt(v, false)
  }
  const undo = () => {
    if (unsaved.current) { revertParams(); return }
    return stepBack()
  }
  const stepBack = () => pid && enqueue(async () => {
    const prev = past.current.pop()
    if (prev === undefined) { setError('Nothing to undo'); return }
    future.current.push(viewRef.current?.option.id ?? EMPTY_LOT)
    syncUndo()
    await stepTo(prev)
  })
  const redo = () => pid && enqueue(async () => {
    const next = future.current.pop()
    if (next === undefined) { setError('Nothing to redo'); return }
    past.current.push(viewRef.current?.option.id ?? EMPTY_LOT)
    syncUndo()
    await stepTo(next)
  })

  const applyBrief = (next: Brief = brief!) => pid && run('updating brief', () => enqueue(async () => {
    briefRev.current++
    const info = await api.updateBrief(pid, next)
    briefRev.current++
    const pv = await api.project(pid)
    const z = site ? await api.zoning(site.site.bbl, pv.project.brief.housing_track) : null
    if (!current(pid)) return
    setBrief(pv.project.brief); setSavedBrief(JSON.stringify(pv.project.brief)); setBriefRefresh(info)
    if (z) setZoning(z)
    // The recipe and edits read the brief, so the shown option is rebuilt from them if it changed.
    // Options in the comparison stay as they were and say they are out of date.
    const shown = viewRef.current
    if (shown) {
      const fresh = await api.optionNow(pid, shown.option.id)
      const v = fresh.freshness.geometry === 'stale' ? await track(api.rebuild(pid, shown.option.id)) : fresh
      if (current(pid) && shown.option.id === viewRef.current?.option.id) adopt(v)
    }
    const cs = await Promise.all(compareRef.current.map((c) => api.optionNow(pid, c.option.id)))
    if (current(pid)) setCompare(cs)
  }))

  /** Floor height from the Design page: the model follows the hand, the brief changes on release. */
  const previewFloorHeight = (ftf: number) => {
    if (!brief) return
    setBrief({ ...brief, floor_to_floor_m: ftf })
    const shown = viewRef.current
    if (!shown) return
    setDraft((d) => ({
      masses: (d?.masses ?? shown.option.masses).map((m) => {
        if (m.locked || !m.floors) return m
        const old = m.height_m / m.floors
        return { ...m, height_m: m.floors * ftf, base_m: (m.base_m / old) * ftf }
      }),
    }))
  }

  const setTrack = (t: Track) => brief && applyBrief({ ...brief, housing_track: t })

  /** Locks are part of the option: saved at once, so they are there after a reload, and undoable. */
  const saveLocks = (next: string[]) => {
    keepShown()
    setLocks(next)
    locksRef.current = next
    if (!pid) return
    locksWaiting.current++
    // The count belongs to this opening of the project: a late reply must not touch the next one's
    // (review round 14: it went to -1 there, and a lock on show was lost).
    const owner = session.current
    const settled = () => { if (session.current === owner) locksWaiting.current-- }
    void enqueue(async () => {
      const shown = viewRef.current
      if (!shown) { settled(); return }
      const ticket = ++choice.current
      try {
        const v = await track(api.generate(pid, shown.option.params, next, shown.option.id, shown.option.edits ?? []))
        settled()
        if (!current(pid) || ticket !== choice.current) return
        adopt(v)
      } catch (e) {
        settled()
        if (current(pid)) {
          setError(friendly(e)); setResync((n) => n + 1)
          if (!locksWaiting.current) setLocks(viewRef.current?.option.locks ?? [])
        }
      }
    })
  }
  const toggleLock = (id: string) => {
    const ls = locksRef.current
    saveLocks(ls.includes(id) ? ls.filter((x) => x !== id) : [...ls, id])
  }
  const lockMasses = (ids: string[] | 'all', locked: boolean) => {
    const ls = locksRef.current
    if (ids === 'all') saveLocks(locked ? ls : [])
    else saveLocks(locked ? [...new Set([...ls, ...ids])] : ls.filter((x) => !ids.includes(x)))
  }

  const saveCompare = (next: OptionView[]) => pid && run('saving', async () => {
    setCompare(next)
    await api.compare(pid, next.map((c) => c.option.id))
  })

  // The comparison shows every study, so an option joins it with its studies finished.
  const pin = () => view && pid && run('adding to comparison', async () => {
    const rev = briefRev.current
    const full = await api.option(pid, view.option.id)
    if (!current(pid) || rev !== briefRev.current) return
    const next = [...compare.filter((c) => c.option.id !== view.option.id), full].slice(-4)
    setCompare(next)
    if (viewRef.current?.option.id === full.option.id) { viewRef.current = full; setView(full) }
    await api.compare(pid, next.map((c) => c.option.id))
  })

  const openOption = (id: string) => pid && enqueue(async () => {
    const ticket = ++choice.current
    try {
      const v = await track(api.optionNow(pid, id))
      if (!current(pid) || ticket !== choice.current) return
      await track(api.select(pid, id))
      if (!current(pid) || ticket !== choice.current) return
      adopt(v)
    } catch (e) { setError(`opening option: ${(e as Error).message}`) }
  })

  /** Fill the zoning envelope to the brief's target floor area (server recipe). */
  const fillEnvelope = () => pid && run('filling the envelope', () => enqueue(async () => {
    const ticket = ++choice.current
    const v = await track(api.fill(pid))
    if (!current(pid) || ticket !== choice.current) return
    adopt(v)
  }))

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
    view, locks, draft, resync, undo, redo, undoState, saving, addEdit, setEdits, previewParams, commitParams, revertParams, keepShown, previewing, sameParams, previewFloorHeight, lockMasses, selectedMass, setSelectedMass, explore, compare, repair, briefRefresh,
    busy, error, setError, preview, startStudy, openProject, generate, applyBrief, setTrack, toggleLock,
    saveCompare, pin, openOption, fillEnvelope, verbs, climate, local, runExplore, runRepair, rhino, sheet, rhinoHost,
  }
}

export type Study = ReturnType<typeof useStudy>
