import maplibregl, { type GeoJSONSource, type Map as MlMap } from 'maplibre-gl'
import { useEffect, useRef } from 'react'
import type { Fc, SiteContext } from './api'
import { SUN_SCALE } from './format'

// Blank white style: no basemap tiles, only the project's own data.
const STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: {},
  layers: [{ id: 'bg', type: 'background', paint: { 'background-color': '#ffffff' } }],
}

const EMPTY: Fc = { type: 'FeatureCollection', features: [] }


interface Props {
  context: SiteContext
  siteBbl: string
  masses?: Fc | null
  sun?: Fc | null
  envelope?: Fc | null
  streets?: Fc | null
  selectedMass?: string | null
  onSelectMass?: (id: string | null) => void
}

function bboxOf(fc: Fc): [number, number, number, number] {
  let [a, b, c, d] = [180, 90, -180, -90]
  for (const f of fc.features) {
    const g = f.geometry
    if (g.type !== 'Polygon') continue
    for (const [x, y] of g.coordinates[0]) {
      a = Math.min(a, x); b = Math.min(b, y); c = Math.max(c, x); d = Math.max(d, y)
    }
  }
  return [a, b, c, d]
}

export function MapView({ context, siteBbl, masses = null, sun = null, envelope = null, streets = null,
  selectedMass = null, onSelectMass = () => undefined }: Props) {
  const el = useRef<HTMLDivElement>(null)
  const map = useRef<MlMap | null>(null)
  const ready = useRef(false)
  const pick = useRef(onSelectMass)
  pick.current = onSelectMass

  useEffect(() => {
    if (!el.current) return
    const m = new maplibregl.Map({
      container: el.current, style: STYLE, center: [-73.8755, 40.6565], zoom: 17.2,
      pitch: 55, bearing: -28, attributionControl: false, maxPitch: 75,
    })
    m.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), 'top-right')
    m.addControl(new maplibregl.AttributionControl({
      compact: true, customAttribution: 'NYC DCP MapPLUTO 26v2 · NYC OTI building footprints',
    }))
    m.on('load', () => {
      m.addSource('lots', { type: 'geojson', data: context.lots })
      m.addSource('buildings', { type: 'geojson', data: context.buildings })
      m.addSource('envelope', { type: 'geojson', data: EMPTY })
      m.addSource('streets', { type: 'geojson', data: EMPTY })
      m.addSource('site', { type: 'geojson', data: EMPTY })
      m.addSource('masses', { type: 'geojson', data: EMPTY, promoteId: 'id' })
      m.addSource('sun', { type: 'geojson', data: EMPTY })
      m.addLayer({ id: 'lots', type: 'line', source: 'lots',
        paint: { 'line-color': '#d6d6d6', 'line-width': 0.5 } })
      m.addLayer({ id: 'candidates', type: 'line', source: 'lots', filter: ['==', ['get', 'candidate'], true],
        paint: { 'line-color': '#000', 'line-width': 1, 'line-dasharray': [2, 2] } })
      m.addLayer({ id: 'site-fill', type: 'fill', source: 'site', paint: { 'fill-color': '#f4f4f4' } })
      m.addLayer({ id: 'sun', type: 'circle', source: 'sun', paint: {
        'circle-radius': ['interpolate', ['exponential', 2], ['zoom'], 16, 1.2, 19, 6],
        'circle-color': ['interpolate', ['linear'], ['get', 'h'], ...SUN_SCALE.flat()] as never,
      } })
      m.addLayer({ id: 'site', type: 'line', source: 'site', paint: { 'line-color': '#000', 'line-width': 2 } })
      m.addLayer({ id: 'buildings', type: 'fill-extrusion', source: 'buildings', paint: {
        'fill-extrusion-color': '#eeeeee', 'fill-extrusion-height': ['coalesce', ['get', 'height_m'], 0],
        'fill-extrusion-opacity': 0.85,
      } })
      m.addLayer({ id: 'streets', type: 'line', source: 'streets', paint: {
        'line-color': '#1f5fbf', 'line-width': ['case', ['==', ['get', 'wide'], true], 4, 2],
      } })
      m.addLayer({ id: 'envelope', type: 'fill-extrusion', source: 'envelope', paint: {
        'fill-extrusion-color': '#1f5fbf', 'fill-extrusion-height': ['get', 'top_m'],
        'fill-extrusion-base': ['get', 'base_m'], 'fill-extrusion-opacity': 0.18,
      } })
      m.addLayer({ id: 'masses', type: 'fill-extrusion', source: 'masses', paint: {
        'fill-extrusion-color': ['case',
          ['boolean', ['feature-state', 'selected'], false], '#ff5a1f',
          ['get', 'locked'], '#4a4a4a', '#c9c9c9'],
        // Top above ground is base + height (review round 4: raised masses drew too short).
        'fill-extrusion-height': ['+', ['get', 'base_m'], ['get', 'height_m']],
        'fill-extrusion-base': ['get', 'base_m'],
        'fill-extrusion-opacity': 0.95,
      } })
      m.on('click', 'masses', (e) => pick.current(String(e.features?.[0]?.properties?.id ?? '')))
      m.on('click', (e) => {
        if (!m.queryRenderedFeatures(e.point, { layers: ['masses'] }).length) pick.current(null)
      })
      m.on('mouseenter', 'masses', () => { m.getCanvas().style.cursor = 'pointer' })
      m.on('mouseleave', 'masses', () => { m.getCanvas().style.cursor = '' })
      ready.current = true
      m.fire('multitude:ready')
    })
    map.current = m
    return () => { m.remove(); map.current = null; ready.current = false }
  }, [context])

  // Each data update waits for the style if the map is still loading.
  function whenReady(fn: (m: MlMap) => void) {
    const m = map.current
    if (!m) return
    if (ready.current) fn(m)
    else m.once('multitude:ready', () => fn(m))
  }

  useEffect(() => {
    whenReady((m) => {
      const site: Fc = { type: 'FeatureCollection',
        features: context.lots.features.filter((f: GeoJSON.Feature) => f.properties?.bbl === siteBbl) }
      ;(m.getSource('site') as GeoJSONSource).setData(site)
      const [a, b, c, d] = bboxOf(site)
      if (a < c) m.fitBounds([[a, b], [c, d]], { padding: 220, pitch: 55, bearing: -28, duration: 600 })
    })
  }, [context, siteBbl])

  useEffect(() => {
    whenReady((m) => {
      (m.getSource('envelope') as GeoJSONSource).setData(envelope ?? EMPTY)
      ;(m.getSource('streets') as GeoJSONSource).setData(streets ?? EMPTY)
    })
  }, [envelope, streets])

  useEffect(() => {
    whenReady((m) => (m.getSource('masses') as GeoJSONSource).setData(masses ?? EMPTY))
  }, [masses])

  useEffect(() => {
    whenReady((m) => (m.getSource('sun') as GeoJSONSource).setData(sun ?? EMPTY))
  }, [sun])

  useEffect(() => {
    whenReady((m) => {
      m.removeFeatureState({ source: 'masses' })
      if (selectedMass) m.setFeatureState({ source: 'masses', id: selectedMass }, { selected: true })
    })
  }, [selectedMass, masses])

  return <div ref={el} className="map" />
}
