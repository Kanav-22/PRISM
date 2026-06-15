/* ============================================================================
   advisor.js -- PRISM Advisor chat. Wires the chat UI to POST /api/chat
   (PrismAPI.chat) -- a retrieval-grounded, cited RAG chatbot. Plain classic
   script. Honest UX: shows a thinking state, renders citations, surfaces errors,
   and never fabricates (the grounding is enforced server-side). ASCII-safe.
   ========================================================================== */
(function () {
  "use strict";

  var API = window.PrismAPI || null;
  var log = document.getElementById("chat-log");
  var form = document.getElementById("chat-form");
  var input = document.getElementById("chat-input");
  var send = document.getElementById("chat-send");
  var suggest = document.getElementById("chat-suggest");
  var note = document.getElementById("chat-note");

  var history = [];   // [{role:'user'|'assistant', content:string}]
  var busy = false;

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function scrollDown() { log.scrollTop = log.scrollHeight; }

  /* ---- render one message bubble; returns the node ----------------------- */
  function addMsg(role, text, opts) {
    opts = opts || {};
    var wrap = document.createElement("div");
    wrap.className = "msg msg--" + role + (opts.pending ? " is-pending" : "");

    var who = document.createElement("span");
    who.className = "msg__who mono";
    who.textContent = role === "user" ? "you" : "advisor";
    wrap.appendChild(who);

    var body = document.createElement("div");
    body.className = "msg__body";
    if (opts.pending) {
      body.innerHTML = '<span class="msg__dots" aria-label="thinking"><i></i><i></i><i></i></span>';
    } else {
      body.innerHTML = esc(text);   // pre-wrap CSS preserves newlines/bullets
    }
    wrap.appendChild(body);

    if (opts.citations && opts.citations.length) {
      var cites = document.createElement("div");
      cites.className = "msg__cites";
      cites.innerHTML = '<span class="msg__cites-lbl mono">sources</span>' +
        opts.citations.map(function (c) {
          return '<span class="cite mono">' + esc(c) + "</span>";
        }).join("");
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

  /* ---- ask a question ---------------------------------------------------- */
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

    try {
      var res = await API.chat(question, history.slice(0, -1));
      var answer = (res && res.answer) || "No answer was returned.";
      pending.wrap.parentNode.removeChild(pending.wrap);
      addMsg("assistant", answer, { citations: (res && res.citations) || [] });
      history.push({ role: "assistant", content: answer });
      if (note && res && res.backend) {
        note.textContent = "Grounded in the PRISM knowledge base * answer cited its sources" +
          (res.backend.indexOf("template") >= 0
            ? " (offline retrieval mode -- no live model)" : "") + ".";
      }
    } catch (e) {
      pending.wrap.classList.remove("is-pending");
      pending.wrap.classList.add("msg--error");
      pending.body.textContent = "Could not reach the advisor: " + (e && e.message ? e.message : e) +
        ". Please try again.";
    } finally {
      setBusy(false);
      input.focus();
    }
  }

  /* ---- wire form + suggestion chips -------------------------------------- */
  function init() {
    if (form) {
      form.addEventListener("submit", function (e) {
        e.preventDefault();
        ask(input.value);
      });
    }
    if (suggest) {
      suggest.addEventListener("click", function (e) {
        var b = e.target.closest(".chip");
        if (!b) return;
        ask(b.textContent);
      });
    }
    if (input) input.focus();
  }

  if (document.readyState !== "loading") init();
  else document.addEventListener("DOMContentLoaded", init);
})();
