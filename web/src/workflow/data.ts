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
      { id: 'map', label: 'Dark city map of candidate lots', mode: 'interactive', status: 'built',
        detail: '585 vacant R6 and R7 lots of 5,000 sq ft or more across the five boroughs, on an OpenFreeMap basemap.' },
      { id: 'filter', label: 'Filter: borough, district, size, owner, search', mode: 'interactive', status: 'built',
        detail: 'Narrow the city to candidate lots, live on the map and in the list.' },
      { id: 'pick', label: 'Pick a lot', mode: 'interactive', status: 'built',
        detail: 'The first pick downloads the lots and buildings around it (site pack) and records where they came from.' },
      { id: 'record', label: 'Lot record and street widths', mode: 'rules', status: 'built',
        detail: 'MapPLUTO record; street frontages and widths measured from the lot polygons (no lot behind an edge = street).' },
      { id: 'context', label: 'Neighbour buildings and heights', mode: 'rules', status: 'built',
        detail: 'NYC building footprints with roof heights within about 250 m.' },
    ],
  },
  {
    id: 'rules',
    title: 'Rules',
    question: 'What may be built?',
    output: 'Zoning envelope and maximum floor area',
    steps: [
      { id: 'ruleset', label: 'FAR, base and max height, setbacks, rear yard, coverage', mode: 'rules', status: 'built',
        detail: 'R6 and R7 districts from the Zoning Resolution as amended by City of Yes (Dec 2024), each value with its section.' },
      { id: 'wide', label: 'Wide and narrow streets, 100 ft portions', mode: 'automatic', status: 'built',
        detail: 'Portions within 100 ft of a wide street get the higher limits, as the text says.' },
      { id: 'envelope', label: 'Build the 3D zoning envelope', mode: 'automatic', status: 'built',
        detail: 'Lot minus rear yard, up to the base height, set back 10 or 15 ft per street wall, capped at the maximum height.' },
      { id: 'track', label: 'Standard or affordable (UAP) limits', mode: 'interactive', status: 'built',
        detail: 'Switch between the two columns of the tables; the brief and checks follow.' },
      { id: 'notencoded', label: 'What is not encoded, listed', mode: 'check', status: 'built',
        detail: 'Street wall location, towers, through-lot yards, overlays and special districts are listed as not encoded.' },
    ],
  },
  {
    id: 'brief',
    title: 'Brief',
    question: 'What do you want?',
    output: 'Target floor area and programme',
    steps: [
      { id: 'target', label: 'Target floor area under the maximum', mode: 'interactive', status: 'built',
        detail: 'A slider from zero to the zoning maximum, with homes and footprint it implies.' },
      { id: 'programme', label: 'Home size, floor height, depth, court width', mode: 'interactive', status: 'built',
        detail: 'Values the rules read, each with a note of where it came from.' },
      { id: 'target-drive', label: 'Fill the envelope to the target', mode: 'automatic', status: 'built',
        detail: 'Starts from the zoning envelope, thins the wings to open the court, uses the allowed height, then trims to the target; never over the zoning maximum.' },
    ],
  },
  {
    id: 'design',
    title: 'Design',
    question: 'What shape?',
    output: 'Design options (masses)',
    steps: [
      { id: 'viewport', label: 'Rhino-like viewport', mode: 'interactive', status: 'built',
        detail: 'Four views, Rhino navigation, window and crossing selection, gumball, snaps, a command line.' },
      { id: 'draw', label: 'Draw masses: Box, Outline', mode: 'interactive', status: 'built',
        detail: 'Every hand edit is saved as an option and goes through every study.' },
      { id: 'verbs', label: 'Spatial verbs: add, displace, subtract, aggregate', mode: 'interactive', status: 'built',
        detail: 'Ten verbs from Operative Design that keep straight extrusions: extrude, merge, lift, shift, rotate, notch, carve, puncture, stepped taper, array.' },
      { id: 'recipes', label: 'Recipes and search', mode: 'automatic', status: 'partial',
        detail: 'Court, bar and fill recipes, seeded exploration and repair. Edits are kept as steps and play again on any recipe change.' },
      { id: 'hard', label: 'Envelope, lot, overlap and lock checks', mode: 'check', status: 'built',
        detail: 'Checked band by band in height, so stacked and lifted masses are measured correctly.' },
    ],
  },
  {
    id: 'evaluate',
    title: 'Evaluate',
    question: 'How does it perform?',
    output: 'Climate diagrams, daylight, energy, comfort, facade and structure',
    steps: [
      { id: 'climate', label: 'Climate: weather file, sun on ground', mode: 'automatic', status: 'built',
        detail: 'NREL TMY3 for JFK: degree days, daily range, cool nights, ventilation hours, wind; clear-sky sun on open ground.' },
      { id: 'facade', label: 'Facade: wall sun by facing, shading, glazing', mode: 'automatic', status: 'built',
        detail: 'Direct sun on walls with neighbours; overhangs, fins, Trombe wall and glazing rules.' },
      { id: 'structure', label: 'Structure: spans, depth, clear height, cores', mode: 'automatic', status: 'built',
        detail: 'Rules of thumb for concrete, CLT and steel; flags cantilevers made by lifting or stacking.' },
      { id: 'graph', label: 'Rerun only what changed', mode: 'check', status: 'built',
        detail: 'Five studies, each keyed on exactly what it reads.' },
      { id: 'diagrams', label: 'Climate diagrams: sun path, wind rose, year maps, psychrometric chart', mode: 'automatic', status: 'built',
        detail: 'From the weather file, with the sun worked out for the lot. UTCI and comfort zones from pythermalcomfort.' },
      { id: 'daylight', label: 'Annual daylight on assumed rooms', mode: 'automatic', status: 'built',
        detail: 'A room table worked out once with Radiance, a sky mask per window, the year sky. Seconds, on a laptop; checked against a strict Radiance run.' },
      { id: 'energy', label: 'Heating, cooling and overheating', mode: 'automatic', status: 'built',
        detail: 'ISO 13790 hourly room model, shaded by the same sky masks; checked against EnergyPlus on eight rooms.' },
      { id: 'wind', label: 'Wind around the building', mode: 'automatic', status: 'planned',
        detail: 'Not modelled yet. This is where a trained AI model would earn its keep: see docs/SIMULATION_RESEARCH.md.' },
    ],
  },
  {
    id: 'decide',
    title: 'Decide',
    question: 'Which option, handed over how?',
    output: 'The building as an object',
    steps: [
      { id: 'compare', label: 'Compare options side by side', mode: 'interactive', status: 'built',
        detail: 'Same lot, same brief, the same numbers and failing checks.' },
      { id: 'sheet', label: 'Decision sheet', mode: 'automatic', status: 'built',
        detail: 'One printable page per option: plan, numbers, checks, unknowns, sources, alternatives.' },
      { id: 'rhino', label: 'Bake into Rhino (dockable panel)', mode: 'interactive', status: 'partial',
        detail: 'The same app inside Rhino 8; bake writes solids on named layers.',
        today: 'Rebuilt plugin needs a retest after a Rhino restart.' },
      { id: 'export', label: 'Export .3dm and .glb', mode: 'automatic', status: 'built',
        detail: 'Written in the browser (rhino3dm.js, three.js): metres, layers, storeys as user text. No Rhino needed to hand over.' },
    ],
  },
]

// Loops back into an earlier stage. Drawn under the chart.
export const LOOPS: { from: string; to: string; label: string }[] = [
  { from: 'evaluate', to: 'design', label: 'edit: affected studies rerun' },
  { from: 'decide', to: 'design', label: 'repair: the smallest change' },
]
