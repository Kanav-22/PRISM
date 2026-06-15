/// <reference types="vite/client" />

// plotly basic dist ships no bundled types; the thin wrapper (components/Plot.tsx)
// is the only module that touches the library surface directly.
declare module 'plotly.js-basic-dist-min'
