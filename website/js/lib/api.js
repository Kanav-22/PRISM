/* ============================================================================
   PrismAPI -- live FastAPI client for the PRISM showcase site.
   Same-origin by default (FastAPI serves website/ at / and /app, so "/api/..."
   hits the same host). For cross-origin dev set window.PRISM_API_BASE.
   Sends the PrismAuth bearer token on every call when present -> the backend
   applies the logged-in user's bearing geometry. Plain script -> window.PrismAPI.
   ASCII-only.
   ========================================================================== */
(function () {
  "use strict";

  function base() { return (window.PRISM_API_BASE || "").replace(/\/+$/, ""); }

  function authHeaders(extra) {
    var h = extra || {};
    var tok = window.PrismAuth && window.PrismAuth.token && window.PrismAuth.token();
    if (tok) h["Authorization"] = "Bearer " + tok;
    return h;
  }

  async function jget(path) {
    var r = await fetch(base() + path, { headers: authHeaders({ accept: "application/json" }) });
    if (!r.ok) throw new Error("GET " + path + " -> " + r.status);
    return r.json();
  }

  async function jbody(method, path, body) {
    var r = await fetch(base() + path, {
      method: method,
      headers: authHeaders({ "content-type": "application/json", accept: "application/json" }),
      body: JSON.stringify(body || {}),
    });
    if (!r.ok) {
      var detail = "";
      try { detail = (await r.json()).detail || ""; } catch (e) { /* non-json */ }
      throw new Error(method + " " + path + " -> " + r.status + (detail ? ": " + detail : ""));
    }
    return r.json();
  }

  async function jpostFile(path, file, rpm) {
    var fd = new FormData();
    fd.append("file", file);
    var url = base() + path +
      (rpm != null && rpm !== "" ? "?manual_rpm=" + encodeURIComponent(rpm) : "");
    var r = await fetch(url, { method: "POST", body: fd, headers: authHeaders({}) });
    if (!r.ok) {
      var detail = "";
      try { detail = (await r.json()).detail || ""; } catch (e) { /* non-json */ }
      throw new Error("POST " + path + " -> " + r.status + (detail ? ": " + detail : ""));
    }
    return r.json();
  }

  window.PrismAPI = {
    base: base,
    // diagnosis / data
    health:    function ()          { return jget("/health"); },
    bench:     function ()          { return jget("/api/bench"); },
    diagnoses: function (limit)     { return jget("/diagnoses?limit=" + (limit || 20)); },
    latest:    function ()          { return jget("/diagnoses/latest"); },
    report:    function (id)        { return jget("/diagnoses/" + id + "/report"); },
    // model-vs-physics + XAI for an already-processed reading (no re-upload)
    explainStored: function (id)    { return jget("/diagnoses/" + id + "/explain"); },
    // live input source (NVGate rig vs digital twin) -- hard switch
    getSource: function ()          { return jget("/api/source"); },
    setSource: function (name)      { return jbody("POST", "/api/source", { source: name }); },
    // digital twin engine: status + start/stop (start also switches source to twin)
    getTwin:   function ()          { return jget("/api/twin"); },
    setTwin:   function (body)      { return jbody("POST", "/api/twin", body || {}); },
    diagnose:  function (file, rpm) { return jpostFile("/api/diagnose", file, rpm); },
    explain:   function (file, rpm) { return jpostFile("/api/explain", file, rpm); },
    // RAG advisor chatbot (grounded, cited); optional context = current reading
    chat:      function (question, history, context) {
      return jbody("POST", "/api/chat",
        { question: question, history: history || [], context: context || null });
    },
    // accounts / multi-bearing
    signup:    function (b)         { return jbody("POST", "/api/auth/signup", b); },
    login:     function (b)         { return jbody("POST", "/api/auth/login", b); },
    me:        function ()          { return jget("/api/auth/me"); },
    bearings:  function ()          { return jget("/api/bearings"); },
    getSetup:  function ()          { return jget("/api/setup"); },
    putSetup:  function (b)         { return jbody("PUT", "/api/setup", b); },
  };
})();
