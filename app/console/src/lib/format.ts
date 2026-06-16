/* format.ts -- shared number / string formatting helpers for the PRISM console.
   ASCII-only; no emoji; TypeScript strict (no any, no unused params). */

/**
 * Format a numeric value to a fixed number of decimal places.
 * Returns `fallback` when v is null, undefined, NaN, or non-finite.
 */
export function fmtNum(v: unknown, decimals: number, fallback = '--'): string {
  const n = Number(v)
  if (v === null || v === undefined || !isFinite(n)) return fallback
  return n.toFixed(decimals)
}

/**
 * Like fmtNum but prefixes '+' for strictly positive values and appends suffix.
 * Returns '--' for null/undefined/NaN/non-finite.
 */
export function fmtSigned(v: unknown, decimals: number, suffix = ''): string {
  const n = Number(v)
  if (v === null || v === undefined || !isFinite(n)) return '--'
  const formatted = n.toFixed(decimals)
  const prefix = n > 0 ? '+' : ''
  return `${prefix}${formatted}${suffix}`
}

/**
 * Convert a snake_case or space-separated string to Title Case.
 * Replaces underscores with spaces and capitalises each word.
 * null / undefined / empty string -> ''.
 */
export function titleCase(s: string | null | undefined): string {
  if (!s) return ''
  return s
    .replace(/_/g, ' ')
    .replace(/\w\S*/g, (word) => word.charAt(0).toUpperCase() + word.slice(1).toLowerCase())
}

/**
 * Build an ISO vibration label from zone and RMS velocity.
 * Both present -> `ISO <zone> - <v.toFixed(1)> mm/s`; else 'ISO n/a'.
 */
export function isoLabel(zone?: string | null, v?: number | null): string {
  if (zone != null && zone !== '' && v != null && isFinite(v)) {
    return `ISO ${zone} - ${v.toFixed(1)} mm/s`
  }
  return 'ISO n/a'
}
