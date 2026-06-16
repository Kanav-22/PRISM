/* ============================================================================
   PrismAuth -- client auth + active-bearing state for the PRISM site.
   Stores the bearer token + user + active setup in localStorage; restores the
   session on load ("resume where you left off"); exposes subscribe() so the nav
   and the bearing picker update reactively. Uses PrismAPI for the calls (which
   attaches the token to every request -> the backend applies the user's bearing).
   Plain script -> window.PrismAuth. ASCII-only.
   ========================================================================== */
(function () {
  "use strict";

  var KEY = "prism_auth_v1";
  var listeners = [];
  var state = { token: null, user: null, setup: null };

  function load() {
    try {
      var s = JSON.parse(localStorage.getItem(KEY) || "null");
      if (s && typeof s === "object") state = { token: s.token || null, user: s.user || null, setup: s.setup || null };
    } catch (e) { /* ignore */ }
  }
  function persist() { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) { /* ignore */ } }
  function emit() { for (var i = 0; i < listeners.length; i++) { try { listeners[i](state); } catch (e) { /* ignore */ } } }
  function set(token, user, setup) {
    state = { token: token || null, user: user || null, setup: setup !== undefined ? (setup || null) : state.setup };
    persist(); emit();
  }

  load();

  window.PrismAuth = {
    token: function () { return state.token; },
    user: function () { return state.user; },
    setup: function () { return state.setup; },
    isAuthed: function () { return !!state.token; },
    subscribe: function (cb) {
      listeners.push(cb);
      try { cb(state); } catch (e) { /* ignore */ }
      return function () { listeners = listeners.filter(function (x) { return x !== cb; }); };
    },
    signup: function (email, password, display_name) {
      return window.PrismAPI.signup({ email: email, password: password, display_name: display_name || "" })
        .then(function (r) { set(r.token, r.user, r.setup || null); return r; });
    },
    login: function (email, password) {
      return window.PrismAPI.login({ email: email, password: password })
        .then(function (r) { set(r.token, r.user, r.setup || null); return r; });
    },
    logout: function () { set(null, null, null); },
    restore: function () {
      // re-validate the stored token + refresh user/setup (resume). Clears on 401.
      if (!state.token) return Promise.resolve(null);
      return window.PrismAPI.me()
        .then(function (r) { set(state.token, r.user, r.setup || null); return r; })
        .catch(function () { set(null, null, null); return null; });
    },
    catalog: function () {
      return window.PrismAPI.bearings().then(function (r) { return (r && r.bearings) || []; });
    },
    setBearing: function (bearing, name, rpm_default, load) {
      return window.PrismAPI.putSetup({
        bearing: bearing, name: name || "",
        rpm_default: rpm_default != null && rpm_default !== "" ? Number(rpm_default) : null,
        load: load || null,
      }).then(function (r) { set(state.token, state.user, r.setup || null); return r.setup; });
    },
  };
})();
