/* BenchSchematic.tsx — live SVG mimic of the physical ZHT1 rig (side view,
   drawn from the lab bench: motor -> coupling -> drive-end bearing pedestal
   [accelerometer] -> rotor disc -> bearing pedestal -> eddy-probe pair on the
   slotted rail). All metadata comes from GET /api/bench (config-driven — no
   hardcoded channel layout); live state drives color, spin and highlights.

   Honesty constraints baked in:
   - one accelerometer => fault location is NOT resolved per-pedestal, so a
     confirmed fault family highlights BOTH bearing bores, with a footnote;
   - the disc spin animation is slowed ~20x (a real 900-3000 rpm spin is just
     flicker) and says so. */
import type { BenchMeta } from '../lib/types'

export interface BenchSchematicProps {
  bench: BenchMeta | null
  severity: string | null
  rpm: number | null
  isoZone: string | null
  faultFamily: string | null
  linkDown: boolean
}

/* ISO 20816 zone -> chip tint (A/B acceptable, C restricted, D damage risk) */
const ISO_CLASS: Record<string, string> = {
  A: 'iso-ok', B: 'iso-ok', C: 'iso-warn', D: 'iso-crit',
}

function Pedestal({ cx, fault }: { cx: number; fault: boolean }) {
  return (
    <g className={`bench__ped${fault ? ' is-fault' : ''}`}>
      {/* base block on the rail */}
      <rect x={cx - 34} y={246} width={68} height={26} rx={2} className="bench__metal" />
      {/* plummer-block arch */}
      <path
        d={`M ${cx - 26} 246 L ${cx - 26} 214 Q ${cx} 130 ${cx + 26} 214 L ${cx + 26} 246 Z`}
        className="bench__metal"
      />
      {/* bearing bore (the live fault highlight target) */}
      <circle cx={cx} cy={200} r={15} className="bench__bore" />
      <circle cx={cx} cy={200} r={7} className="bench__shaftend" />
    </g>
  )
}

export default function BenchSchematic(
  { bench, severity, rpm, isoZone, faultFamily, linkDown }: BenchSchematicProps,
) {
  const chans = bench?.channels ?? []
  const acc = chans.find((c) => c.role === 'model')
  const vel = chans.find((c) => c.role === 'iso')
  const probes = chans.filter((c) => c.role === 'orbit')

  /* spin period slowed 20x so the keyway is visually trackable */
  const spinSec = rpm && rpm > 0 && !linkDown ? Math.max(1200 / rpm, 0.4) : null
  const isoCls = isoZone
    ? ISO_CLASS[isoZone.trim().toUpperCase().charAt(0)] ?? 'iso-na'
    : 'iso-na'

  const bearingMeta = bench
    ? `bearing ${bench.bearing.part_number ?? 'n/a'}` +
      (bench.bearing.estimated
        ? ' - geometry ESTIMATED'
        : bench.bearing.serial ? ` - sn ${bench.bearing.serial}` : '')
    : 'bearing metadata loading...'

  const rootCls = ['bench', severity ? `sev-${severity}` : '', linkDown ? 'is-down' : '']
    .filter(Boolean).join(' ')

  return (
    <div className={rootCls}>
      <svg className="bench__svg" viewBox="0 0 960 340" role="img"
           aria-label="ZHT1 bench schematic: motor, coupling, bearing pedestals, rotor disc, eddy probes">
        {/* ---------------- slotted base rail ---------------- */}
        <rect x={40} y={272} width={880} height={16} rx={2} className="bench__rail" />
        {Array.from({ length: 24 }, (_, i) => (
          <rect key={i} x={56 + i * 36} y={277} width={18} height={6} rx={2}
                className="bench__slot" />
        ))}

        {/* ---------------- motor ---------------- */}
        <g className="bench__motor">
          <rect x={70} y={150} width={130} height={122} rx={8} className="bench__metal" />
          {Array.from({ length: 7 }, (_, i) => (
            <line key={i} x1={84 + i * 16} y1={160} x2={84 + i * 16} y2={210}
                  className="bench__fin" />
          ))}
          {/* velocity sensor chip on the casing (ISO 20816 channel) */}
          <rect x={118} y={130} width={34} height={18} rx={3}
                className={`bench__vel ${isoCls}`} />
        </g>

        {/* ---------------- shaft + coupling ---------------- */}
        <rect x={200} y={196} width={680} height={8} className="bench__shaft" />
        <rect x={208} y={182} width={12} height={36} rx={2} className="bench__metal" />
        <rect x={224} y={182} width={12} height={36} rx={2} className="bench__metal" />

        {/* ---------------- drive-end pedestal (accelerometer) ---------------- */}
        <Pedestal cx={290} fault={!!faultFamily} />
        <rect x={281} y={158} width={18} height={22} rx={2} className="bench__sensor" />
        <rect x={288} y={150} width={4} height={8} className="bench__sensor" />

        {/* ---------------- rotor disc (spins with live rpm) ---------------- */}
        <g className={`bench__discrot${spinSec ? ' is-spinning' : ''}`}
           style={spinSec ? { animationDuration: `${spinSec.toFixed(2)}s` } : undefined}>
          <circle cx={500} cy={200} r={62} className="bench__disc" />
          {[0, 60, 120, 180, 240, 300].map((a) => {
            const rad = (a * Math.PI) / 180
            return (
              <circle key={a} cx={500 + 42 * Math.cos(rad)} cy={200 + 42 * Math.sin(rad)}
                      r={5} className="bench__hole" />
            )
          })}
          <circle cx={500} cy={200} r={10} className="bench__hub" />
          <line x1={500} y1={200} x2={500} y2={144} className="bench__key" />
        </g>

        {/* ---------------- non-drive-end pedestal ---------------- */}
        <Pedestal cx={660} fault={!!faultFamily} />

        {/* ---------------- eddy-probe pair on its rail bracket ---------------- */}
        <g className="bench__probes">
          <rect x={800} y={150} width={10} height={122} rx={2} className="bench__metal" />
          <rect x={760} y={150} width={50} height={8} rx={2} className="bench__metal" />
          {/* Y probe: vertical, gap above the shaft */}
          <rect x={772} y={158} width={6} height={28} className="bench__probe" />
          <line x1={775} y1={186} x2={775} y2={194} className="bench__gapline" />
          {/* X probe: drawn at 45 deg (points at the shaft side in the real rig) */}
          <line x1={808} y1={238} x2={788} y2={212} className="bench__probe-x" />
          <text x={762} y={176} textAnchor="end" className="bench__axis">Y</text>
          <text x={818} y={234} className="bench__axis">X</text>
        </g>

        {/* ---------------- leaders + sensor labels (top) ---------------- */}
        <line x1={135} y1={112} x2={135} y2={128} className="bench__leader" />
        <text x={135} y={104} textAnchor="middle" className="bench__label">
          {vel ? `${vel.name.toUpperCase()} (${vel.unit})` : 'VEL'}
        </text>
        <line x1={290} y1={112} x2={290} y2={148} className="bench__leader" />
        <text x={290} y={104} textAnchor="middle" className="bench__label">
          {acc ? `${acc.name.toUpperCase()} (${acc.unit})` : 'ACC'}
        </text>
        <line x1={805} y1={112} x2={805} y2={148} className="bench__leader" />
        <text x={805} y={104} textAnchor="middle" className="bench__label">
          {probes.length
            ? probes.map((p) => p.name.toUpperCase()).join(' / ')
            : 'DIS1 / DIS2'}
        </text>

        {/* ---------------- captions (bottom row) ---------------- */}
        <text x={135} y={316} textAnchor="middle" className="bench__caption">MOTOR</text>
        <text x={290} y={316} textAnchor="middle" className="bench__caption">BEARING DE</text>
        <text x={500} y={316} textAnchor="middle" className="bench__caption">ROTOR DISC</text>
        <text x={660} y={316} textAnchor="middle" className="bench__caption">BEARING NDE</text>
        <text x={805} y={316} textAnchor="middle" className="bench__caption">PROBE RAIL</text>

        {/* ---- live readouts: center column above the disc (clear of the
                probe-rail label on the right and the acc label on the left) ---- */}
        <text x={500} y={80} textAnchor="middle" className="bench__rpm">
          {rpm && rpm > 0 ? `${Math.round(rpm)} RPM` : '-- RPM'}
        </text>
        <text x={500} y={98} textAnchor="middle" className="bench__caption">SHAFT SPEED</text>
        {faultFamily ? (
          <text x={500} y={116} textAnchor="middle" className="bench__faulttag">
            {faultFamily} SIGNATURE
          </text>
        ) : null}
      </svg>

      <p className="bench__meta mono">{bearingMeta}</p>
      <p className="bench__note">
        Single accelerometer on the drive-end pedestal - a confirmed fault family
        lights both bearings; location is not resolved per-pedestal. Disc spin slowed ~20x.
      </p>
    </div>
  )
}
