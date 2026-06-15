/* ws.ts — reconnecting /ws client (fixes the legacy no-reconnect gap).
   Exponential backoff 1s -> 30s, resets on a successful open. Normalizes the
   two server shapes ('latest' = summary row, 'diagnosis' = full web report —
   Phase A unified broadcast) into the zustand live store. */
import { useLive } from '../store/live'
import type { WsMessage } from './types'

const BACKOFF_START_MS = 1000
const BACKOFF_MAX_MS = 30000

let socket: WebSocket | null = null
let backoff = BACKOFF_START_MS
let retryTimer: number | undefined
let started = false

function wsUrl(): string {
  const proto = location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${proto}//${location.host}/ws`
}

function handleMessage(raw: MessageEvent) {
  let msg: WsMessage
  try {
    msg = JSON.parse(raw.data as string) as WsMessage
  } catch {
    return // not JSON: ignore
  }
  const store = useLive.getState()
  if (msg.event === 'latest') {
    store.setLatestRow(msg.report)
  } else if (msg.event === 'diagnosis' && msg.report) {
    store.pushDiagnosis(msg.report)
  }
}

function connect() {
  const store = useLive.getState()
  store.setConnection('connecting')
  store.setNextRetry(null)            // attempting now: no pending countdown
  try {
    socket = new WebSocket(wsUrl())
  } catch {
    scheduleRetry()
    return
  }
  socket.onopen = () => {
    backoff = BACKOFF_START_MS
    const s = useLive.getState()
    s.setConnection('open')
    s.setNextRetry(null)
  }
  socket.onmessage = handleMessage
  socket.onclose = () => {
    useLive.getState().setConnection('closed')
    scheduleRetry()
  }
  socket.onerror = () => {
    // onclose follows; nothing else to do here
  }
}

function scheduleRetry() {
  window.clearTimeout(retryTimer)
  // surface the next-attempt time so the LED can count down (Phase D UX)
  useLive.getState().setNextRetry(Date.now() + backoff)
  retryTimer = window.setTimeout(connect, backoff)
  backoff = Math.min(backoff * 2, BACKOFF_MAX_MS)
}

/** Start the live connection once (idempotent; call from app bootstrap). */
export function startLive(): void {
  if (started) return
  started = true
  connect()
}
