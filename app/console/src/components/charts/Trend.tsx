/* Trend.tsx — health index over time (Phase 7 React port).
   Input rows are newest-first from /diagnoses; we reverse so the line runs
   oldest -> newest left-to-right. Rows with null health_index are skipped.
   Line+markers, y range [0, 100], hover shows verdict + health value.
   Built exclusively on the Plot wrapper. */
import Plot from '../PlotLazy'
import { cssVar, baseLayout } from '../plotTheme'
import type { DiagnosisRow } from '../../lib/types'

interface TrendProps {
  rows: DiagnosisRow[]
}

export default function Trend({ rows }: TrendProps) {
  // Reverse (newest-first -> oldest-first) and drop null health_index entries
  const ordered = [...rows].reverse().filter(
    (r): r is DiagnosisRow & { health_index: number } => r.health_index !== null,
  )

  const x = ordered.map((r) => r.created_at)
  const y = ordered.map((r) => r.health_index)
  const text = ordered.map(
    (r) => `${r.verdict ?? 'unknown'}<br>health: ${r.health_index?.toFixed(1)}`,
  )

  const trace = {
    type: 'scatter',
    mode: 'lines+markers',
    x,
    y,
    text,
    line: { color: cssVar('--accent'), width: 1.5 },
    marker: { color: cssVar('--accent'), size: 5 },
    hovertemplate: '%{text}<extra></extra>',
    showlegend: false,
  }

  const layout: Record<string, unknown> = {
    ...baseLayout(),
    xaxis: {
      ...(baseLayout().xaxis as Record<string, unknown>),
      title: { text: 'Time', font: { color: cssVar('--muted'), size: 12 } },
      type: 'date',
    },
    yaxis: {
      ...(baseLayout().yaxis as Record<string, unknown>),
      title: { text: 'Health index', font: { color: cssVar('--muted'), size: 12 } },
      range: [0, 100],
    },
    hovermode: 'closest',
  }

  return <Plot data={[trace]} layout={layout} ariaLabel="Health index trend" />
}
