/* plotTheme.ts — Plotly-FREE chart theme helpers (cssVar / baseLayout /
   familyColor). Split out of Plot.tsx so the chart components can import the
   layout helpers SYNCHRONOUSLY without pulling the ~1.1 MB Plotly bundle into
   the main chunk. Plot.tsx (the only Plotly importer) is loaded lazily via
   PlotLazy.tsx; these helpers stay in the eager graph. Ported verbatim from the
   original Plot.tsx — behaviour is unchanged. */

/** Read a design token off the document root (theme-aware). */
export function cssVar(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

/** Shared Plotly layout scaffolding (ported from legacy charts.js baseLayout):
    transparent backgrounds so the card surface shows through, token-driven
    ink/line colors, compact margins. */
export function baseLayout(): Record<string, unknown> {
  const ink = cssVar('--ink')
  const muted = cssVar('--muted')
  const line = cssVar('--line')
  return {
    paper_bgcolor: 'rgba(0,0,0,0)',
    plot_bgcolor: 'rgba(0,0,0,0)',
    font: { family: cssVar('--font') || 'Inter, sans-serif', color: ink, size: 12 },
    margin: { l: 56, r: 16, t: 28, b: 44 },
    xaxis: { gridcolor: line, zerolinecolor: line, linecolor: line,
             tickfont: { color: muted, size: 11 } },
    yaxis: { gridcolor: line, zerolinecolor: line, linecolor: line,
             tickfont: { color: muted, size: 11 } },
    showlegend: false,
  }
}

/** Fault-family color mapping (ported from legacy charts.js familyPalette). */
export function familyColor(family: string): string {
  switch (family) {
    case 'BPFO': return cssVar('--crit')
    case 'BPFI': return cssVar('--warn')
    case 'BSF':
    case 'BDF': return cssVar('--watch')
    case 'FTF': return cssVar('--ok')
    case 'shaft': return cssVar('--accent')
    default: return cssVar('--muted')
  }
}
