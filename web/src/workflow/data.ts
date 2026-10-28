// The macro workflow: lot and brief in, a building as an object out.
// One stage per page of the app. Each step says who acts (you or a script), and whether it
// exists today. Update `status` here as work lands; the diagram reads nothing else.

export type Mode = 'interactive' | 'automatic' | 'rules' | 'check'
export type Status = 'built' | 'partial' | 'planned'

export interface Step {
  id: string
  label: string
  mode: Mode
  status: Status
  detail: string
  today?: string
}

export interface Stage {
  id: string
  title: string
  question: string
  output: string
  steps: Step[]
}

export const MODES: Record<Mode, { label: string; color: string; hint: string }> = {
  interactive: { label: 'You decide', color: '#ec4f8a', hint: 'The designer acts: picks, draws, edits, locks.' },
  automatic: { label: 'Script runs', color: '#95d13c', hint: 'Code runs on its own and is repeatable.' },
  rules: { label: 'Data and rules', color: '#3fb6e8', hint: 'Outside sources: city data, zoning text, weather.' },
  check: { label: 'Check', color: '#b46ee8', hint: 'Says pass, fail or not assessed. Never hides an unknown.' },
}

export const STATUS_LABEL: Record<Status, string> = {
  built: 'working now',
  partial: 'partly there',
  planned: 'planned',
}

export const STAGES: Stage[] = [
  {
    id: 'site',
    title: 'Site',
    question: 'Which lot?',
    output: 'Lot outline and lot record',
    steps: [
      { id: 'map', label: 'City map of lots and buildings', mode: 'interactive', status: 'partial',
        detail: 'A dark city map of every lot and building, coloured by what matters for the search (vacant, public, zoning, size).',
        today: 'A light map of one study area in East New York.' },
      { id: 'filter', label: 'Filter lots: size, use, owner, zoning', mode: 'interactive', status: 'planned',
        detail: 'Narrow the city to candidate lots with a few filters, live on the map.' },
      { id: 'pick', label: 'Pick a lot, or draw one', mode: 'interactive', status: 'partial',
        detail: 'Click a lot to start a project. Drawing an outline covers sites made of several lots.',
        today: 'Three preset vacant city-owned lots.' },
      { id: 'record', label: 'Lot record: area, frontage, depth, street width', mode: 'rules', status: 'partial',
        detail: 'Read from MapPLUTO and the city street map. Street width decides wide or narrow street rules.',
        today: 'Area and zoning from MapPLUTO 26v2; street width not read yet.' },
      { id: 'context', label: 'Neighbour buildings and heights', mode: 'rules', status: 'built',
        detail: 'NYC building footprints with roof heights, used for shade and context.' },
    ],
  },
  {
    id: 'rules',
    title: 'Rules',
    question: 'What may be built?',
    output: 'Zoning envelope and maximum floor area',
    steps: [
      { id: 'district', label: 'Zoning district and overlays', mode: 'rules', status: 'partial',
        detail: 'District, commercial overlay and special district from the city zoning map.',
        today: 'District name from MapPLUTO only.' },
      { id: 'ruleset', label: 'Rule set: FAR, coverage, yards, base height, setback, max height', mode: 'rules', status: 'planned',
        detail: 'Limits for the district from the Zoning Resolution as amended by City of Yes, each with its section number. Values stay "declared" until checked against the text.' },
      { id: 'envelope', label: 'Build the 3D zoning envelope', mode: 'automatic', status: 'planned',
        detail: 'Lot minus yards, raised to the base height, set back, capped at the maximum height. The shape every option must fit inside.' },
      { id: 'capacity', label: 'Maximum floor area, storeys, homes', mode: 'automatic', status: 'partial',
        detail: 'Lot area times FAR, and what the envelope can actually hold at a given floor height and depth.',
        today: 'Lot area times the PLUTO FAR figure only.' },
      { id: 'rulecheck', label: 'Each limit shown with its source', mode: 'check', status: 'planned',
        detail: 'Every number on the Rules page links to the section it came from, and says whether it was checked.' },
    ],
  },
  {
    id: 'brief',
    title: 'Brief',
    question: 'What do you want to build?',
    output: 'Target floor area and programme',
    steps: [
      { id: 'target', label: 'Pick a target floor area up to the maximum', mode: 'interactive', status: 'planned',
        detail: 'A slider from zero to the legal maximum, with what each point means in homes and storeys.' },
      { id: 'programme', label: 'Homes, average size, floor height, depth', mode: 'interactive', status: 'built',
        detail: 'Project values the designer sets. Validated so impossible values are refused.' },
      { id: 'derive', label: 'Storeys, footprint and homes needed', mode: 'automatic', status: 'planned',
        detail: 'Turns the target into the footprint and height the massing has to find.' },
      { id: 'briefcheck', label: 'Does the brief fit the envelope?', mode: 'check', status: 'planned',
        detail: 'Flags a brief that asks for more than the rules allow before any massing is made.' },
    ],
  },
  {
    id: 'massing',
    title: 'Massing',
    question: 'What shape?',
    output: 'Design options (masses)',
    steps: [
      { id: 'start', label: 'Start volume from the envelope', mode: 'automatic', status: 'planned',
        detail: 'The first block is cut from the zoning envelope, sized to the target floor area.' },
      { id: 'verbs', label: 'Spatial verbs: add, displace, subtract', mode: 'interactive', status: 'planned',
        detail: 'Operations from Operative Design (Di Mari and Yoo): Extrude, Lift, Shift, Overlap, Notch, Carve, Embed, Puncture and more. Each is a named, repeatable step.' },
      { id: 'scripts', label: 'Scripts chain verbs into options', mode: 'automatic', status: 'partial',
        detail: 'A recipe is a list of verbs with parameters. Scripts vary the parameters to make many options.',
        today: 'Two fixed families: court block and parallel bars.' },
      { id: 'viewport', label: '3D viewport: draw, move, lock masses', mode: 'interactive', status: 'planned',
        detail: 'A browser 3D view (three.js) where you add or push masses by hand, alongside the scripted ones.',
        today: 'Locks work from the 2D map.' },
      { id: 'hard', label: 'Inside envelope, no overlap, locks kept', mode: 'check', status: 'partial',
        detail: 'Hard rules every option must pass before it is studied.',
        today: 'Inside the lot, no overlap and locks are checked; the envelope is not built yet.' },
    ],
  },
  {
    id: 'studies',
    title: 'Studies',
    question: 'How does it perform?',
    output: 'Metrics, sun, strategies',
    steps: [
      { id: 'metrics', label: 'Floor area, FAR, coverage, facade', mode: 'automatic', status: 'built',
        detail: 'Measured from the masses, floor by floor.' },
      { id: 'sun', label: 'Sun on ground and walls, with neighbours', mode: 'automatic', status: 'built',
        detail: 'Clear-sky direct sun hours, checked against pvlib to 0.013 degrees.' },
      { id: 'strategies', label: 'Passive and external-wall strategies', mode: 'automatic', status: 'built',
        detail: 'Seven rules: overhangs, fins, court sun, cross ventilation, thermal mass, Trombe wall, glazing.' },
      { id: 'graph', label: 'Rerun only what changed', mode: 'check', status: 'built',
        detail: 'Each study is keyed on exactly what it reads, so results are never silently out of date.' },
    ],
  },
  {
    id: 'compare',
    title: 'Compare',
    question: 'Which option?',
    output: 'One chosen option',
    steps: [
      { id: 'explore', label: 'Explore many variants', mode: 'automatic', status: 'built',
        detail: 'A seeded search over the recipe parameters, kept as a baseline to beat.' },
      { id: 'repair', label: 'Repair a failing option with the smallest change', mode: 'automatic', status: 'built',
        detail: 'Searches nearby options that pass every check and ranks them by how much they change.' },
      { id: 'side', label: 'Compare side by side', mode: 'interactive', status: 'built',
        detail: 'Up to three options with the same metrics and checks in one tray.' },
      { id: 'lock', label: 'Lock what you like, regenerate the rest', mode: 'interactive', status: 'built',
        detail: 'Locked masses keep footprint, floors and height through every regeneration.' },
    ],
  },
  {
    id: 'object',
    title: 'Object',
    question: 'Hand over the building',
    output: 'The building as an object',
    steps: [
      { id: 'sheet', label: 'Decision sheet', mode: 'automatic', status: 'built',
        detail: 'One printable page per option: plan, numbers, checks, unknowns and sources.' },
      { id: 'rhino', label: 'Bake into Rhino (dockable panel)', mode: 'interactive', status: 'partial',
        detail: 'The same app inside Rhino 8. Bake writes solids on named layers, one undo per bake.',
        today: 'Works in live Rhino; the rebuilt plugin still needs a retest after a Rhino restart.' },
      { id: 'export', label: 'Export .3dm and .glb', mode: 'automatic', status: 'planned',
        detail: 'Files written in the browser with rhino3dm.js and three.js, so no Rhino is needed to hand over.' },
      { id: 'bundle', label: 'One file: masses, floors, rules, studies', mode: 'automatic', status: 'planned',
        detail: 'The option as a single record: geometry plus every number and where it came from.' },
    ],
  },
]

// Loops back into an earlier stage. Drawn under the chart.
export const LOOPS: { from: string; to: string; label: string }[] = [
  { from: 'studies', to: 'massing', label: 'edit: affected studies rerun' },
  { from: 'compare', to: 'massing', label: 'repair proposes the smallest change' },
]
