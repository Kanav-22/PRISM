/* Spectrum.tsx — vibration spectrum chart (Phase 7 React port).
   Single accent-colored scatter line; x range locked to [0, fmax].
   Built exclusively on the Plot wrapper — never imports Plotly directly. */
import Plot from '../PlotLazy'
import { cssVar, baseLayout } from '../plotTheme'
import type { SpectrumChart } from '../../lib/types'

export default function Spectrum({ chart }: { chart: SpectrumChart }) {
  const trace = {
    type: 'scatter',
    mode: 'lines',
    x: chart.freqs_hz,
    y: chart.amp,
    line: { color: cssVar('--accent'), width: 1.5 },
    hovertemplate: '%{x:.1f} Hz<br>amp %{y:.4g}<extra></extra>',
    showlegend: false,
  }

  const layout: Record<string, unknown> = {
    ...baseLayout(),
    xaxis: {
      ...(baseLayout().xaxis as Record<string, unknown>),
      title: { text: 'Frequency (Hz)', font: { color: cssVar('--muted'), size: 12 } },
      range: [0, chart.fmax],
    },
    yaxis: {
      ...(baseLayout().yaxis as Record<string, unknown>),
      title: { text: 'Amplitude', font: { color: cssVar('--muted'), size: 12 } },
    },
    hovermode: 'closest',
  }

  return <Plot data={[trace]} layout={layout} ariaLabel="Vibration spectrum" />
}
