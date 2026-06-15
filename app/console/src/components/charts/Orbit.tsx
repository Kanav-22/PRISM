/* Orbit.tsx — shaft orbit (proximity probe) chart (Phase 7 React port).
   Equal aspect ratio via yaxis.scaleanchor='x' / scaleratio=1, ported from
   legacy charts.js orbit(). If data is null or x array is empty, renders a
   muted text note instead of a chart (matching the legacy noOrbitNote fallback). */
import Plot from '../PlotLazy'
import { cssVar, baseLayout } from '../plotTheme'
import type { OrbitChart } from '../../lib/types'

interface OrbitProps {
  chart: OrbitChart | null
}

export default function Orbit({ chart }: OrbitProps) {
  if (!chart || !chart.x || chart.x.length === 0) {
    return <p className="muted">No proximity-probe channels in this recording.</p>
  }

  const unit = chart.unit || 'um'

  const trace = {
    type: 'scatter',
    mode: 'lines',
    x: chart.x,
    y: chart.y,
    line: { color: cssVar('--accent'), width: 1.25 },
    hovertemplate: `dis1 %{x:.2f}<br>dis2 %{y:.2f}<extra></extra>`,
    showlegend: false,
  }

  const layout: Record<string, unknown> = {
    ...baseLayout(),
    xaxis: {
      ...(baseLayout().xaxis as Record<string, unknown>),
      title: { text: `dis1 (${unit})`, font: { color: cssVar('--muted'), size: 12 } },
    },
    yaxis: {
      ...(baseLayout().yaxis as Record<string, unknown>),
      title: { text: `dis2 (${unit})`, font: { color: cssVar('--muted'), size: 12 } },
      scaleanchor: 'x',
      scaleratio: 1,
    },
    hovermode: 'closest',
  }

  return <Plot data={[trace]} layout={layout} ariaLabel="Shaft orbit" />
}
