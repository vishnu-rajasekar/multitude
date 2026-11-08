// A vertical section through one storey of the chosen facade, to scale: slab, wall layers outside to
// inside, and the window in the wall (or, for a curtain wall, the spandrel and vision glass in front
// of the slab). Layers are named with thickness and conductivity, and the U-values sit under it.
// Drawn from the same build-up the U-value is calculated from (envelope.py), so the two agree.
import type { EnvelopeInfo } from '../api'

const HATCH: Record<string, { fill: string; pattern?: string }> = {
  metal: { fill: '#9aa3ab' },
  air: { fill: '#ffffff' },
  wool: { fill: '#f3e6a8', pattern: 'wool' },
  foam: { fill: '#f6d7c3', pattern: 'foam' },
  concrete: { fill: '#c9c9c4', pattern: 'concrete' },
  block: { fill: '#d6d2c8', pattern: 'block' },
  brick: { fill: '#c98c6b', pattern: 'brick' },
  plaster: { fill: '#efeeea' },
  glass: { fill: '#bfe3e6' },
  solid: { fill: '#dddddd' },
}

const mm = (m: number) => `${Math.round(m * 1000)} mm`

export function FacadeSection({ info }: { info: EnvelopeInfo }) {
  const H = 3.0, SLAB = 0.25
  const cw = info.system === 'curtain_wall'
  const layers = info.layers
  const thick = layers.reduce((a, l) => a + l.d_m, 0)
  // Drawing units are metres; the view is wide enough for the wall, the slab edge and the labels.
  const x0 = 0.55, wallX = (i: number) => x0 + layers.slice(0, i).reduce((a, l) => a + l.d_m, 0)
  const inside = x0 + thick
  const sill = info.sill_m, head = info.head_m
  const frame = 0.07
  const W = 3.0, VH = H + 0.6
  const y = (z: number) => VH - 0.3 - z // z up from the lower slab's top
  const labelX = inside + 0.3
  return (
    <svg className="facade-section" viewBox={`0 0 ${W} ${VH}`} role="img"
      aria-label={`Section through the ${info.label} facade: ${layers.map((l) => l.name).join(', ')}`}>
      <defs>
        <pattern id="p-concrete" width="0.06" height="0.06" patternUnits="userSpaceOnUse">
          <rect width="0.06" height="0.06" fill={HATCH.concrete.fill} />
          <circle cx="0.015" cy="0.02" r="0.004" fill="#8f8f8a" /><circle cx="0.045" cy="0.045" r="0.003" fill="#8f8f8a" />
        </pattern>
        <pattern id="p-wool" width="0.04" height="0.04" patternUnits="userSpaceOnUse">
          <rect width="0.04" height="0.04" fill={HATCH.wool.fill} />
          <path d="M0 0.02 Q0.01 0 0.02 0.02 T0.04 0.02" stroke="#b9a35a" strokeWidth="0.003" fill="none" />
        </pattern>
        <pattern id="p-foam" width="0.03" height="0.03" patternUnits="userSpaceOnUse">
          <rect width="0.03" height="0.03" fill={HATCH.foam.fill} />
          <path d="M0 0.03 L0.03 0" stroke="#c99b7c" strokeWidth="0.003" />
        </pattern>
        <pattern id="p-brick" width="0.1" height="0.075" patternUnits="userSpaceOnUse">
          <rect width="0.1" height="0.075" fill={HATCH.brick.fill} />
          <path d="M0 0.0745 H0.1" stroke="#f1e4da" strokeWidth="0.01" />
        </pattern>
        <pattern id="p-block" width="0.2" height="0.2" patternUnits="userSpaceOnUse">
          <rect width="0.2" height="0.2" fill={HATCH.block.fill} />
          <path d="M0 0.199 H0.2" stroke="#efeeea" strokeWidth="0.01" />
        </pattern>
      </defs>
      {/* Slabs, below and above, running to the inside face of the wall. */}
      {[0, H].map((z) => (
        <rect key={z} x={cw ? x0 + 0.12 : inside} y={y(z)} width={W - (cw ? x0 + 0.12 : inside) - 0.05} height={SLAB}
          fill="url(#p-concrete)" stroke="#55555a" strokeWidth="0.006" />
      ))}
      {cw ? (
        <>
          {/* Curtain wall: spandrel panel across the slab edge, vision glass between. */}
          {[[-SLAB, sill], [head, H + SLAB]].map(([a, b], i) => (
            <g key={i}>
              {layers.map((l, k) => (
                <rect key={k} x={wallX(k)} y={y(b)} width={l.d_m} height={b - a}
                  fill={HATCH[l.hatch]?.pattern ? `url(#p-${HATCH[l.hatch].pattern})` : HATCH[l.hatch]?.fill ?? '#ddd'} stroke="#55555a" strokeWidth="0.004" />
              ))}
            </g>
          ))}
          <rect x={x0 + 0.01} y={y(head)} width={0.03} height={head - sill} fill={HATCH.glass.fill} stroke="#4b8fa3" strokeWidth="0.005" />
          {[sill, head].map((z) => <rect key={z} x={x0 - 0.02} y={y(z) - 0.03} width={0.12} height={0.06} fill="#7d868d" stroke="#3f4448" strokeWidth="0.004" />)}
          <rect x={x0 + 0.06} y={y(-SLAB + 0.02)} width={0.06} height={SLAB} fill="#e8b2a6" stroke="#55555a" strokeWidth="0.004" />
        </>
      ) : (
        <>
          {/* Wall layers below the sill and above the head; the window between, on the insulation line. */}
          {[[-SLAB, sill], [head, H + SLAB]].map(([a, b], i) => (
            <g key={i}>
              {layers.map((l, k) => (
                <rect key={k} x={wallX(k)} y={y(b)} width={l.d_m} height={b - a}
                  fill={HATCH[l.hatch]?.pattern ? `url(#p-${HATCH[l.hatch].pattern})` : HATCH[l.hatch]?.fill ?? '#ddd'} stroke="#55555a" strokeWidth="0.004" />
              ))}
            </g>
          ))}
          {(() => {
            const k = Math.max(0, layers.findIndex((l) => l.hatch === 'wool' || l.hatch === 'foam'))
            const wx = wallX(k)
            return (
              <g>
                <rect x={wx} y={y(head)} width={0.07} height={frame} fill="#7d868d" stroke="#3f4448" strokeWidth="0.004" />
                <rect x={wx} y={y(sill + frame)} width={0.07} height={frame} fill="#7d868d" stroke="#3f4448" strokeWidth="0.004" />
                <rect x={wx + 0.02} y={y(head - frame)} width={0.03} height={head - sill - 2 * frame} fill={HATCH.glass.fill} stroke="#4b8fa3" strokeWidth="0.005" />
                <rect x={wx + 0.07} y={y(sill) - 0.01} width={inside - wx - 0.07 + 0.04} height={0.025} fill="#efeeea" stroke="#55555a" strokeWidth="0.004" />
              </g>
            )
          })()}
        </>
      )}
      {/* Labels: each layer, outside to inside, in the wall below the sill, with a level leader
          from a dot on its band, as on a construction detail. */}
      {layers.map((l, k) => {
        const step = Math.min(0.15, (sill - 0.08) / Math.max(1, layers.length))
        const z = sill - 0.1 - k * step
        const ly = y(z)
        const lx = wallX(k) + l.d_m / 2
        return (
          <g key={k} className="lbl">
            <circle cx={lx} cy={ly} r="0.008" fill="#3a3a40" />
            <path d={`M${lx} ${ly} H${labelX - 0.03}`} stroke="#77777c" strokeWidth="0.004" fill="none" />
            <text x={labelX} y={ly + 0.005} fontSize="0.058">{l.name}</text>
            <text x={labelX} y={ly + 0.06} fontSize="0.046" className="dim">{mm(l.d_m)}{l.lam !== null ? ` · λ ${l.lam}` : ''}{l.vented ? ' · ventilated, not counted' : ''}</text>
          </g>
        )
      })}
      <text x={labelX} y={0.2} fontSize="0.09" fontWeight="600">{info.label}</text>
      <text x={0.05} y={0.34} fontSize="0.065" className="dim">Outside</text>
      <text x={inside + 0.15} y={y(H - SLAB) + 0.12} fontSize="0.065" className="dim">Inside</text>
    </svg>
  )
}
