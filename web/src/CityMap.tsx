// Dark citywide map for finding a lot, after the Senseable City Lab maps: a near-black city of
// thin streets, with the data glowing on top. Basemap: OpenFreeMap vector tiles (free, no key,
// OpenStreetMap data). Lots: vacant R6/R7 lots from MapPLUTO.
import maplibregl, { type Map as MlMap } from 'maplibre-gl'
import { useEffect, useMemo, useRef } from 'react'
import type { Fc } from './api'

export const FAMILY_COLOR: Record<string, string> = { R6: '#8b6cff', R7: '#ff3d8b' }
export const familyOf = (zone: string) => (zone.startsWith('R7') ? 'R7' : 'R6')

const STYLE: maplibregl.StyleSpecification = {
  version: 8,
  glyphs: 'https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf',
  sources: { omt: { type: 'vector', url: 'https://tiles.openfreemap.org/planet' } },
  layers: [
    { id: 'bg', type: 'background', paint: { 'background-color': '#0a0a0b' } },
    { id: 'water', type: 'fill', source: 'omt', 'source-layer': 'water', paint: { 'fill-color': '#111317' } },
    { id: 'park', type: 'fill', source: 'omt', 'source-layer': 'park', paint: { 'fill-color': '#0d100d' } },
    { id: 'building', type: 'fill', source: 'omt', 'source-layer': 'building', minzoom: 14,
      paint: { 'fill-color': '#161618' } },
    { id: 'minor', type: 'line', source: 'omt', 'source-layer': 'transportation',
      filter: ['in', ['get', 'class'], ['literal', ['minor', 'service', 'tertiary']]],
      paint: { 'line-color': '#26262a', 'line-width': ['interpolate', ['linear'], ['zoom'], 11, 0.3, 16, 1.5] } },
    { id: 'major', type: 'line', source: 'omt', 'source-layer': 'transportation',
      filter: ['in', ['get', 'class'], ['literal', ['primary', 'secondary', 'trunk', 'motorway']]],
      paint: { 'line-color': '#3a3a40', 'line-width': ['interpolate', ['linear'], ['zoom'], 10, 0.5, 16, 3] } },
    { id: 'place', type: 'symbol', source: 'omt', 'source-layer': 'place',
      filter: ['in', ['get', 'class'], ['literal', ['suburb', 'neighbourhood', 'city']]],
      layout: { 'text-field': ['get', 'name'], 'text-font': ['Noto Sans Regular'], 'text-size': 10,
        'text-transform': 'uppercase', 'text-letter-spacing': 0.15 },
      paint: { 'text-color': '#6c6c72', 'text-halo-color': '#0a0a0b', 'text-halo-width': 1 } },
  ],
}

const NYC: [[number, number], [number, number]] = [[-74.26, 40.49], [-73.70, 40.92]]

function centroid(g: GeoJSON.Geometry): [number, number] {
  const ring = g.type === 'Polygon' ? g.coordinates[0] : g.type === 'MultiPolygon' ? g.coordinates[0][0] : []
  let x = 0, y = 0
  for (const [a, b] of ring) { x += a; y += b }
  return ring.length ? [x / ring.length, y / ring.length] : [0, 0]
}

interface Props {
  lots: Fc
  visible: Set<string>
  selected: string | null
  onSelect: (bbl: string) => void
}

export function CityMap({ lots, visible, selected, onSelect }: Props) {
  const el = useRef<HTMLDivElement>(null)
  const map = useRef<MlMap | null>(null)
  const ready = useRef(false)
  const pick = useRef(onSelect)
  pick.current = onSelect

  // Points for the citywide view (polygons are too small to see below street zoom).
  const points = useMemo<Fc>(() => ({
    type: 'FeatureCollection',
    features: lots.features.map((f) => ({
      type: 'Feature', geometry: { type: 'Point', coordinates: centroid(f.geometry) },
      properties: { ...f.properties, family: familyOf(String(f.properties?.ZoneDist1 ?? '')) },
    })),
  }), [lots])

  useEffect(() => {
    if (!el.current) return
    const m = new maplibregl.Map({ container: el.current, style: STYLE, bounds: NYC, attributionControl: false })
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'bottom-right')
    m.addControl(new maplibregl.AttributionControl({
      compact: true, customAttribution: 'OpenFreeMap · © OpenStreetMap contributors · NYC DCP MapPLUTO 26v2',
    }))
    m.on('load', () => {
      m.addSource('pts', { type: 'geojson', data: points })
      m.addSource('lots', { type: 'geojson', data: lots })
      const color = ['match', ['get', 'family'], 'R7', FAMILY_COLOR.R7, FAMILY_COLOR.R6] as never
      m.addLayer({ id: 'glow', type: 'circle', source: 'pts', paint: {
        'circle-color': color, 'circle-blur': 1, 'circle-opacity': 0.35,
        'circle-radius': ['interpolate', ['linear'], ['zoom'], 10, 6, 15, 22],
      } })
      m.addLayer({ id: 'dot', type: 'circle', source: 'pts', paint: {
        'circle-color': color, 'circle-radius': ['interpolate', ['linear'], ['zoom'], 10, 1.6, 15, 4],
        'circle-stroke-color': '#fff', 'circle-stroke-width': ['case', ['==', ['get', 'bbl'], ''], 2, 0],
      } })
      m.addLayer({ id: 'lot-fill', type: 'fill', source: 'lots', minzoom: 14, paint: {
        'fill-color': ['match', ['slice', ['get', 'ZoneDist1'], 0, 2], 'R7', FAMILY_COLOR.R7, FAMILY_COLOR.R6] as never,
        'fill-opacity': 0.35,
      } })
      m.addLayer({ id: 'lot-sel', type: 'line', source: 'lots', filter: ['==', ['get', 'bbl'], ''],
        paint: { 'line-color': '#ffffff', 'line-width': 2 } })
      for (const id of ['dot', 'lot-fill']) {
        m.on('click', id, (e) => { const b = e.features?.[0]?.properties?.bbl; if (b) pick.current(String(b)) })
        m.on('mouseenter', id, () => { m.getCanvas().style.cursor = 'pointer' })
        m.on('mouseleave', id, () => { m.getCanvas().style.cursor = '' })
      }
      ready.current = true
      m.fire('multitude:ready')
    })
    map.current = m
    return () => { m.remove(); map.current = null; ready.current = false }
  }, [lots, points])

  function whenReady(fn: (m: MlMap) => void) {
    const m = map.current
    if (!m) return
    if (ready.current) fn(m)
    else m.once('multitude:ready', () => fn(m))
  }

  useEffect(() => {
    whenReady((m) => {
      const f = ['in', ['get', 'bbl'], ['literal', [...visible]]] as never
      for (const id of ['glow', 'dot', 'lot-fill']) m.setFilter(id, f)
    })
  }, [visible])

  useEffect(() => {
    whenReady((m) => {
      m.setFilter('lot-sel', ['==', ['get', 'bbl'], selected ?? ''])
      m.setPaintProperty('dot', 'circle-stroke-width', ['case', ['==', ['get', 'bbl'], selected ?? ''], 2, 0])
      const f = selected ? lots.features.find((x) => x.properties?.bbl === selected) : null
      if (f) m.flyTo({ center: centroid(f.geometry), zoom: Math.max(m.getZoom(), 16), duration: 900 })
    })
  }, [selected, lots])

  return <div ref={el} className="map" />
}
