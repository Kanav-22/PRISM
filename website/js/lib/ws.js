/* ============================================================================
   PrismLive -- live WebSocket client for the PRISM showcase site.
   Connects to /ws, handles 'latest' (last row on connect) and 'diagnosis'
   (full web report on each new processing). Exponential backoff 1s..30s,
   reset on a clean open. Ports app/console/src/lib/ws.ts behaviour to vanilla.

   window.PrismLive.start()             -> begin connecting (idempotent)
   window.PrismLive.subscribe(cb)       -> cb(state) now + on every change;
                                           returns an unsubscribe fn
   window.PrismLive.state()             -> current state snapshot
   state = { connected, latest, feed:[FeedItem], nextRetryAt }
   Same-origin by default; honours window.PRISM_API_BASE for cross-origin dev.
   ASCII-only.
   ========================================================================== */
(function () {
  "use strict";

  var listeners = [];
  // idle: connection is up but no NEW reading has arrived for STALE_MS (the rig
  //   stopped exporting). lastReadingAt: client clock of the last 'diagnosis'.
  //   This lets the UI PAUSE in sync with the reading stream and resume the
  //   moment it flows again -- distinct from 'connected', which only tracks the
  //   socket (which stays open while the rig is idle).
  var state = { connected: false, latest: null, feed: [], nextRetryAt: null,
                source: null, idle: false, lastReadingAt: null, twin: null };
  var ws = null, backoff = 1000, timer = null, heartbeat = null;
  var MAX_FEED = 50;
  // How long without a new reading before the stream is considered PAUSED.
  // Override via window.PRISM_LIVE_STALE_MS for a slower export cadence.
  var STALE_MS = (typeof window.PRISM_LIVE_STALE_MS === "number"
                  && window.PRISM_LIVE_STALE_MS > 0) ? window.PRISM_LIVE_STALE_MS : 10000;

  function emit() {
    for (var i = 0; i < listeners.length; i++) {
      try { listeners[i](state); } catch (e) { /* listener error is not fatal */ }
    }
  }

  function wsUrl() {
    var b = window.PRISM_API_BASE;
    if (b) return b.replace(/^http/, "ws").replace(/\/+$/, "") + "/ws";
    var proto = location.protocol === "https:" ? "wss:" : "ws:";
    return proto + "//" + location.host + "/ws";
  }

  function toFeedItem(r) {
    return {
      at: new Date().toISOString(),   // server report carries no timestamp; client clock
      file: r.file,
      verdict: r.verdict,
      severity: r.severity,
      health_index: r.health_index,
      rpm: r.shaft ? r.shaft.rpm : null,
      iso_zone: r.iso ? r.iso.zone : null,
      diagnosis_id: r.diagnosis_id != null ? r.diagnosis_id : null,
      report: r
    };
  }

  function onMessage(ev) {
    var msg;
    try { msg = JSON.parse(ev.data); } catch (e) { return; }
    if (msg.event === "latest") {
      state.latest = msg.report || null;
    } else if (msg.event === "diagnosis" && msg.report) {
      var item = toFeedItem(msg.report);
      state.feed.unshift(item);
      if (state.feed.length > MAX_FEED) state.feed.length = MAX_FEED;
      state.latest = msg.report;
      state.lastReadingAt = Date.now();   // a fresh reading -> stream is flowing
      state.idle = false;
    } else if (msg.event === "source") {
      state.source = msg.active || null;   // another client (or this one) switched
    } else if (msg.event === "twin") {
      state.twin = msg.status || null;     // digital-twin engine status + waveform
    } else {
      return;
    }
    emit();
  }

  function schedule() {
    if (timer) return;
    state.nextRetryAt = Date.now() + backoff;
    emit();
    timer = setTimeout(function () { timer = null; connect(); }, backoff);
    backoff = Math.min(backoff * 2, 30000);
  }

  // Heartbeat: flip to idle when the stream goes quiet (no message for STALE_MS),
  // even though the socket is still open, so the UI pauses in sync with readings.
  function startHeartbeat() {
    if (heartbeat) return;
    heartbeat = setInterval(function () {
      if (!state.connected || state.lastReadingAt == null) return;
      var stale = (Date.now() - state.lastReadingAt) > STALE_MS;
      if (stale !== state.idle) { state.idle = stale; emit(); }
    }, 1000);
  }

  function connect() {
    try { ws = new WebSocket(wsUrl()); }
    catch (e) { ws = null; schedule(); return; }
    ws.onopen = function () {
      state.connected = true; backoff = 1000; state.nextRetryAt = null;
      startHeartbeat(); emit();
    };
    ws.onmessage = onMessage;
    ws.onclose = function () {
      state.connected = false; state.idle = false; ws = null; emit(); schedule();
    };
    ws.onerror = function () { try { ws.close(); } catch (e) { /* ignore */ } };
  }

  window.PrismLive = {
    start: function () { if (!ws && !timer) connect(); return this; },
    subscribe: function (cb) {
      listeners.push(cb);
      try { cb(state); } catch (e) { /* ignore */ }
      return function () {
        listeners = listeners.filter(function (x) { return x !== cb; });
      };
    },
    state: function () { return state; }
  };
})();
