import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Dev: the FastAPI backend runs on :8000 (python -m api.main); Vite proxies all
// API + WebSocket traffic there so the console dev-serves with live data.
// Build: output to dist/, served by FastAPI (/console preview now, / at cutover).
const BACKEND = 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react()],
  build: {
    outDir: 'dist',
    // Code-split (Phase D): isolate Plotly into its own vendor chunk. Combined
    // with the lazy import() in PlotLazy.tsx this keeps the ~1.1 MB charting lib
    // out of the entry bundle, so the app shell streams and paints first; the
    // chunk loads on demand when the first chart mounts.
    rollupOptions: {
      output: {
        manualChunks: {
          plotly: ['plotly.js-basic-dist-min'],
        },
      },
    },
  },
  server: {
    port: 5173,
    proxy: {
      '/api': BACKEND,
      '/diagnose': BACKEND,   // also matches /diagnoses (same backend)
      '/upload': BACKEND,
      '/health': BACKEND,
      '/config': BACKEND,
      '/ws': { target: 'ws://127.0.0.1:8000', ws: true },
    },
  },
})
