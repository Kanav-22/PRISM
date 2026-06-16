/* ============================================================================
   PrismChat -- reusable RAG advisor chat widget. Wires a chat "root" (containing
   .chat__log / .chat__form / .chat__input / .chat__send and optional
   .chat__suggest / .chat__note) to POST /api/chat (PrismAPI.chat). Used by both
   the standalone Advisor page and the Workbench "ask about this reading" drawer.

   PrismChat.attach(root, { getContext, onError }) -> { ask, reset, focus }
     getContext() -> optional dict (the operator's current reading) sent with
                     every question so answers are reading-specific.
   Honest UX: thinking state, cited sources, surfaced errors, no fabrication
   (grounding is enforced server-side). ASCII-safe. Plain script -> window.PrismChat.
   ========================================================================== */
(function () {
  "use strict";

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function attach(root, opts) {
    opts = opts || {};
    if (!root) return null;
    var API = window.PrismAPI || null;
    var getContext = typeof opts.getContext === "function" ? opts.getContext : function () { return null; };

    var log = root.querySelector(".chat__log");
    var form = root.querySelector(".chat__form");
    var input = root.querySelector(".chat__input");
    var send = root.querySelector(".chat__send");
    var suggest = root.querySelector(".chat__suggest");
    var note = root.querySelector(".chat__note");
    if (!log || !form || !input || !send) return null;

    var history = [];
    var busy = false;

    function scrollDown() { log.scrollTop = log.scrollHeight; }

    function addMsg(role, text, o) {
      o = o || {};
      var wrap = document.createElement("div");
      wrap.className = "msg msg--" + role + (o.pending ? " is-pending" : "");

      var who = document.createElement("span");
      who.className = "msg__who mono";
      who.textContent = role === "user" ? "you" : "advisor";
      wrap.appendChild(who);

      var body = document.createElement("div");
      body.className = "msg__body";
      if (o.pending) {
        body.innerHTML = '<span class="msg__dots" aria-label="thinking"><i></i><i></i><i></i></span>';
      } else {
        body.innerHTML = esc(text);   // pre-wrap CSS preserves newlines/bullets
      }
      wrap.appendChild(body);

      if (o.citations && o.citations.length) {
        var cites = document.createElement("div");
        cites.className = "msg__cites";
        cites.innerHTML = '<span class="msg__cites-lbl mono">sources</span>' +
          o.citations.map(function (c) { return '<span class="cite mono">' + esc(c) + "</span>"; }).join("");
        wrap.appendChild(cites);
      }
      log.appendChild(wrap);
      scrollDown();
      return { wrap: wrap, body: body };
    }

    function setBusy(b) {
      busy = b;
      input.disabled = b;
      send.disabled = b;
      send.textContent = b ? "..." : "Send";
    }

    async function ask(question) {
      question = (question || "").trim();
      if (!question || busy) return;
      if (suggest) suggest.hidden = true;

      addMsg("user", question);
      history.push({ role: "user", content: question });
      input.value = "";
      setBusy(true);

      var pending = addMsg("assistant", "", { pending: true });

      if (!API || !API.chat) {
        pending.wrap.classList.remove("is-pending");
        pending.body.textContent = "The advisor API is unavailable in this view.";
        setBusy(false);
        return;
      }

      var ctx = null;
      try { ctx = getContext() || null; } catch (e) { ctx = null; }

      try {
        var res = await API.chat(question, history.slice(0, -1), ctx);
        var ans = (res && res.answer) || "No answer was returned.";
        pending.wrap.parentNode.removeChild(pending.wrap);
        addMsg("assistant", ans, { citations: (res && res.citations) || [] });
        history.push({ role: "assistant", content: ans });
        if (note && res && res.backend) {
          note.textContent = "Grounded in the PRISM knowledge base * cites its sources" +
            (res.backend.indexOf("template") >= 0 ? " (offline retrieval mode)" : "") + ".";
        }
      } catch (e) {
        pending.wrap.classList.remove("is-pending");
        pending.wrap.classList.add("msg--error");
        pending.body.textContent = "Could not reach the advisor: " +
          (e && e.message ? e.message : e) + ". Please try again.";
        if (typeof opts.onError === "function") opts.onError(e);
      } finally {
        setBusy(false);
        input.focus();
      }
    }

    form.addEventListener("submit", function (e) { e.preventDefault(); ask(input.value); });
    if (suggest) {
      suggest.addEventListener("click", function (e) {
        var b = e.target.closest(".chip");
        if (b) ask(b.textContent);
      });
    }

    return {
      ask: ask,
      focus: function () { try { input.focus(); } catch (e) {} },
      reset: function () {
        history = [];
        log.innerHTML = "";
        if (suggest) suggest.hidden = false;
      }
    };
  }

  window.PrismChat = { attach: attach };
})();
