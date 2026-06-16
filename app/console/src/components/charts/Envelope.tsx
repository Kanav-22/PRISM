/* Envelope.tsx — envelope spectrum with fault-line overlays (Phase 7 React port).
   Ports the full legacy charts.js envelope() logic faithfully:
     - DC-ignore autoscale: y max computed from amps where freq >= 2.0 Hz only,
       with a fallback to all amps if nothing qualifies (and then to 1 if still 0).
     - Fault lines as vertical dashed shapes (layout.shapes), colored by familyColor().
     - Per-line hover detail via an invisible triangle-down marker trace at yTop.
     - Legend proxy traces (one dashed swatch per family) so the color key is explicit.
   Built exclusively on the Plot wrapper. */
import Plot from '../PlotLazy'
import { cssVar, baseLayout, familyColor } from '../plotTheme'
import type { EnvelopeChart } from '../../lib/types'

const DC_IGNORE_HZ = 2.0

export default function Envelope({ chart }: { chart: EnvelopeChart }) {
  const fmax = (typeof chart.fmax === 'number' && isFinite(chart.fmax) && chart.fmax > 0)
    ? chart.fmax
    : chart.freqs_hz[chart.freqs_hz.length - 1] ?? 1

  // DC-ignore autoscale: exclude sub-2Hz bins (detection artifact at ~0 Hz
  // would otherwise squash all real modulation peaks into the noise floor).
  let ampMax = 0
  for (let i = 0; i < chart.amp.length; i++) {
    const fHz = chart.freqs_hz[i]
    if (typeof fHz === 'number' && fHz < DC_IGNORE_HZ) continue
    const v = chart.amp[i]
    if (typeof v === 'number' && isFinite(v) && v > ampMax) ampMax = v
  }
  if (ampMax <= 0) {
    // fallback: nothing above DC floor -> autoscale over everything
    for (let i = 0; i < chart.amp.length; i++) {
      const v = chart.amp[i]
      if (typeof v === 'number' && isFinite(v) && v > ampMax) ampMax = v
    }
  }
  if (ampMax <= 0) ampMax = 1
  const yTop = ampMax * 1.08

  const traces: unknown[] = []

  // Main envelope line
  traces.push({
    type: 'scatter',
    mode: 'lines',
    name: 'envelope',
    x: chart.freqs_hz,
    y: chart.amp,
    line: { color: cssVar('--accent'), width: 1.5 },
    hovertemplate: '%{x:.1f} Hz<br>amp %{y:.4g}<extra></extra>',
    showlegend: false,
  })

  const shapes: unknown[] = []
  const faultLines = Array.isArray(chart.fault_lines) ? chart.fault_lines : []

  const hoverX: number[] = []
  const hoverY: number[] = []
  const hoverText: string[] = []
  const hoverColor: string[] = []
  const famOrder: { fam: string; color: string }[] = []
  const seenFamily: Record<string, boolean> = {}

  for (const fl of faultLines) {
    if (!fl || typeof fl.hz !== 'number' || !isFinite(fl.hz)) continue
    if (fl.hz < 0 || fl.hz > fmax) continue

    const fam = fl.family || 'shaft'
    const color = familyColor(fam)
    const label = fl.label || `${fam} @ ${fl.hz.toFixed(1)} Hz`

    shapes.push({
      type: 'line',
      xref: 'x',
      yref: 'y',
      x0: fl.hz,
      x1: fl.hz,
      y0: 0,
      y1: yTop,
      line: { color, width: 1.25, dash: 'dash' },
      opacity: 0.7,
      layer: 'above',
    })

    hoverX.push(fl.hz)
    hoverY.push(yTop)
    // Spec: hover label = `${line.label} @ ${line.hz} Hz`
    hoverText.push(`${label} @ ${fl.hz.toFixed(2)} Hz`)
    hoverColor.push(color)

    if (!seenFamily[fam]) {
      seenFamily[fam] = true
      famOrder.push({ fam, color })
    }
  }

  // Legend proxy: one dashed swatch per family for the color key
  for (const { fam, color } of famOrder) {
    traces.push({
      type: 'scatter',
      mode: 'lines',
      name: fam,
      x: [null],
      y: [null],
      line: { color, width: 2, dash: 'dash' },
      hoverinfo: 'skip',
      showlegend: true,
    })
  }

  // Invisible marker trace at yTop for per-line hover detail
  if (hoverX.length) {
    traces.push({
      type: 'scatter',
      mode: 'markers',
      name: 'fault lines',
      x: hoverX,
      y: hoverY,
      marker: { color: hoverColor, size: 6, symbol: 'triangle-down', opacity: 0.9 },
      text: hoverText,
      hovertemplate: '%{text}<extra></extra>',
      showlegend: false,
    })
  }

  const layout: Record<string, unknown> = {
    ...baseLayout(),
    xaxis: {
      ...(baseLayout().xaxis as Record<string, unknown>),
      title: { text: 'Frequency (Hz)', font: { color: cssVar('--muted'), size: 12 } },
      range: [0, fmax],
    },
    yaxis: {
      ...(baseLayout().yaxis as Record<string, unknown>),
      title: { text: 'Amplitude', font: { color: cssVar('--muted'), size: 12 } },
      range: [0, yTop],
    },
    shapes,
    hovermode: 'closest',
    showlegend: famOrder.length > 0,
    legend: {
      x: 0.99, xanchor: 'right',
      y: 0.99, yanchor: 'top',
      bgcolor: cssVar('--surface'),
      bordercolor: cssVar('--line'),
      borderwidth: 1,
      font: { family: cssVar('--mono'), size: 10, color: cssVar('--ink') },
      itemsizing: 'constant',
      tracegroupgap: 0,
    },
  }

  return <Plot data={traces} layout={layout} ariaLabel="Envelope spectrum" />
}
