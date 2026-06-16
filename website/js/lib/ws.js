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
  var state = { connected: false, latest: null, feed: [], nextRetryAt: null, source: null };
  var ws = null, backoff = 1000, timer = null;
  var MAX_FEED = 50;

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
    } else if (msg.event === "source") {
      state.source = msg.active || null;   // another client (or this one) switched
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

  function connect() {
    try { ws = new WebSocket(wsUrl()); }
    catch (e) { ws = null; schedule(); return; }
    ws.onopen = function () {
      state.connected = true; backoff = 1000; state.nextRetryAt = null; emit();
    };
    ws.onmessage = onMessage;
    ws.onclose = function () { state.connected = false; ws = null; emit(); schedule(); };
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
