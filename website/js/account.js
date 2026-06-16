/* ============================================================================
   account.js -- PRISM accounts + active-bearing UI for the zero-build site.
   Injects an account control into the nav and a sign-in / bearing-picker modal
   into <body>. Reads/writes through window.PrismAuth (which talks to PrismAPI
   and attaches the bearer token). Reactive via PrismAuth.subscribe. ASCII-only,
   no build step, no framework. Visible focus, ESC + backdrop close, >=44px hits,
   prefers-reduced-motion handled entirely in CSS (no essential motion here).
   ========================================================================== */
(function () {
  "use strict";

  if (!window.PrismAuth || !window.PrismAPI) return; /* nothing to wire */

  var auth = window.PrismAuth;

  /* ---- small DOM helpers ------------------------------------------------- */
  function el(tag, attrs, kids) {
    var node = document.createElement(tag);
    if (attrs) {
      for (var k in attrs) {
        if (!Object.prototype.hasOwnProperty.call(attrs, k)) continue;
        var v = attrs[k];
        if (v == null) continue;
        if (k === "text") { node.textContent = v; }
        else if (k === "html") { node.innerHTML = v; }
        else if (k.slice(0, 2) === "on" && typeof v === "function") {
          node.addEventListener(k.slice(2), v);
        } else { node.setAttribute(k, v); }
      }
    }
    if (kids) {
      for (var i = 0; i < kids.length; i++) {
        var c = kids[i];
        if (c == null) continue;
        node.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
      }
    }
    return node;
  }
  function num(v) {
    if (v == null || v === "") return null;
    var n = Number(v);
    return isFinite(n) ? n : null;
  }
  function fmt(v) {
    var n = num(v);
    return n == null ? "?" : String(n);
  }

  /* ---- module state ------------------------------------------------------ */
  var navControl = null;      /* the <button> chip in the nav */
  var modal = null;           /* root overlay element */
  var refs = {};              /* cached inner nodes of the modal */
  var lastTrigger = null;     /* element to restore focus to on close */
  var catalogCache = null;    /* [{part,Nb,Bd,Pd,...}] once fetched */
  var authMode = "signin";    /* "signin" | "signup" */
  var keydownHandler = null;  /* ESC handler while open */

  /* ====================================================================== */
  /* nav account control                                                    */
  /* ====================================================================== */
  function buildNavControl() {
    var links = document.querySelector(".nav__links");
    if (!links) return;
    var li = el("button", {
      type: "button",
      "class": "acct-chip",
      "aria-haspopup": "dialog",
      "aria-label": "Account and bearing setup",
      onclick: function () { openModal(navControl); }
    });
    var dot = el("span", { "class": "acct-chip__led", "aria-hidden": "true" });
    var name = el("span", { "class": "acct-chip__name" });
    var sep = el("span", { "class": "acct-chip__sep", "aria-hidden": "true", text: "/" });
    var bearing = el("span", { "class": "acct-chip__bearing mono" });
    li.appendChild(dot);
    li.appendChild(name);
    li.appendChild(sep);
    li.appendChild(bearing);
    navControl = li;
    navControl._name = name;
    navControl._bearing = bearing;
    navControl._sep = sep;

    var cta = links.querySelector(".nav__cta");
    if (cta) { links.insertBefore(li, cta); }
    else { links.appendChild(li); }
  }

  function renderNavControl(state) {
    if (!navControl) return;
    var authed = !!(state && state.token);
    navControl.classList.toggle("is-authed", authed);
    if (!authed) {
      navControl._name.textContent = "Sign in";
      navControl._sep.hidden = true;
      navControl._bearing.textContent = "";
      navControl._bearing.hidden = true;
      navControl.setAttribute("aria-label", "Sign in to your account");
      return;
    }
    var user = state.user || {};
    var who = user.display_name || user.email || "account";
    var setup = state.setup || null;
    var part = setup && setup.bearing && setup.bearing.part ? setup.bearing.part : "set bearing";
    navControl._name.textContent = who;
    navControl._sep.hidden = false;
    navControl._sep.textContent = "/";
    navControl._bearing.hidden = false;
    navControl._bearing.textContent = part;
    navControl.setAttribute("aria-label",
      "Account " + who + ", active bearing " + part);
  }

  /* ====================================================================== */
  /* modal scaffold                                                         */
  /* ====================================================================== */
  function buildModal() {
    var titleId = "acct-modal-title";

    var card = el("div", {
      "class": "acct-modal__card",
      role: "dialog",
      "aria-modal": "true",
      "aria-labelledby": titleId
    });

    var head = el("div", { "class": "acct-modal__head" }, [
      el("h2", { id: titleId, "class": "acct-modal__title", text: "Account" }),
      el("button", {
        type: "button", "class": "acct-modal__close", "aria-label": "Close dialog",
        text: "x", onclick: function () { closeModal(); }
      })
    ]);

    /* ---- logged-out view ------------------------------------------------ */
    var seg = el("div", { "class": "acct-seg", role: "tablist", "aria-label": "Sign in or sign up" });
    var tabSignin = el("button", {
      type: "button", "class": "acct-seg__btn is-on", role: "tab",
      "aria-selected": "true", text: "Sign in",
      onclick: function () { setAuthMode("signin"); }
    });
    var tabSignup = el("button", {
      type: "button", "class": "acct-seg__btn", role: "tab",
      "aria-selected": "false", text: "Sign up",
      onclick: function () { setAuthMode("signup"); }
    });
    seg.appendChild(tabSignin);
    seg.appendChild(tabSignup);

    var fEmail = field("acct-email", "Email", el("input", {
      id: "acct-email", type: "email", "class": "acct-input",
      autocomplete: "email", placeholder: "you@lab.example", required: "required"
    }));
    var fName = field("acct-name", "Display name", el("input", {
      id: "acct-name", type: "text", "class": "acct-input",
      autocomplete: "name", placeholder: "Lab operator"
    }));
    var fPass = field("acct-pass", "Password", el("input", {
      id: "acct-pass", type: "password", "class": "acct-input",
      autocomplete: "current-password", placeholder: "8+ characters", required: "required"
    }));

    var authErr = el("p", { "class": "acct-line acct-line--err", role: "alert", hidden: "hidden" });
    var authSubmit = el("button", {
      type: "submit", "class": "btn btn--solid acct-submit", text: "Sign in"
    });
    var authForm = el("form", { "class": "acct-form", novalidate: "novalidate" }, [
      seg, fEmail.wrap, fName.wrap, fPass.wrap, authErr, authSubmit
    ]);
    authForm.addEventListener("submit", onAuthSubmit);

    var outView = el("div", { "class": "acct-view acct-view--out" }, [
      el("p", { "class": "acct-intro dim",
        text: "Sign in to pin a bearing to your account. Every analysis then uses that geometry." }),
      authForm
    ]);

    /* ---- logged-in view ------------------------------------------------- */
    var greet = el("p", { "class": "acct-greet mono dim" });

    var active = el("div", { "class": "acct-active" }, [
      el("p", { "class": "acct-active__label eyebrow", text: "ACTIVE BEARING" }),
      el("p", { "class": "acct-active__part" }),
      el("dl", { "class": "acct-active__geom readout" })
    ]);

    var sel = el("select", { id: "acct-bearing-sel", "class": "acct-select",
      onchange: function () { onSelectChange(); } });
    var fSel = field("acct-bearing-sel", "Bearing for this setup", sel);

    /* custom geometry inputs (revealed for the "Custom bearing..." option) */
    var cPart = el("input", { id: "acct-c-part", type: "text", "class": "acct-input", placeholder: "e.g. SKF 6205" });
    var cNb = el("input", { id: "acct-c-nb", type: "number", "class": "acct-input", min: "1", step: "1", placeholder: "9" });
    var cBd = el("input", { id: "acct-c-bd", type: "number", "class": "acct-input", min: "0", step: "0.001", placeholder: "7.940" });
    var cPd = el("input", { id: "acct-c-pd", type: "number", "class": "acct-input", min: "0", step: "0.01", placeholder: "39.04" });
    var cTh = el("input", { id: "acct-c-theta", type: "number", "class": "acct-input", step: "1", value: "0", placeholder: "0" });
    var custom = el("div", { "class": "acct-custom", hidden: "hidden" }, [
      field("acct-c-part", "Part name", cPart).wrap,
      el("div", { "class": "acct-custom__grid" }, [
        field("acct-c-nb", "Rolling elements Nb", cNb).wrap,
        field("acct-c-bd", "Ball dia Bd (mm)", cBd).wrap,
        field("acct-c-pd", "Pitch dia Pd (mm)", cPd).wrap,
        field("acct-c-theta", "Contact angle (deg)", cTh).wrap
      ])
    ]);

    var setErr = el("p", { "class": "acct-line acct-line--err", role: "alert", hidden: "hidden" });
    var setOk = el("p", { "class": "acct-line acct-line--ok", role: "status", hidden: "hidden" });
    var saveBtn = el("button", {
      type: "button", "class": "btn btn--trace acct-save", text: "Save bearing",
      onclick: function () { onSaveBearing(); }
    });
    var logoutBtn = el("button", {
      type: "button", "class": "btn acct-logout", text: "Log out",
      onclick: function () { auth.logout(); }
    });

    var inView = el("div", { "class": "acct-view acct-view--in", hidden: "hidden" }, [
      greet,
      active,
      el("div", { "class": "acct-pick" }, [ fSel.wrap, custom, setErr, setOk, saveBtn ]),
      el("div", { "class": "acct-foot" }, [ logoutBtn ])
    ]);

    card.appendChild(head);
    card.appendChild(outView);
    card.appendChild(inView);

    var backdrop = el("div", { "class": "acct-modal", hidden: "hidden" }, [
      el("div", { "class": "acct-modal__scrim", "aria-hidden": "true",
        onclick: function () { closeModal(); } }),
      card
    ]);

    modal = backdrop;
    refs = {
      title: head.querySelector(".acct-modal__title"),
      outView: outView, inView: inView,
      tabSignin: tabSignin, tabSignup: tabSignup,
      email: fEmail.input, nameField: fName.wrap, name: fName.input,
      pass: fPass.input, authErr: authErr, authSubmit: authSubmit, authForm: authForm,
      greet: greet,
      activePart: active.querySelector(".acct-active__part"),
      activeGeom: active.querySelector(".acct-active__geom"),
      sel: sel, custom: custom,
      cPart: cPart, cNb: cNb, cBd: cBd, cPd: cPd, cTh: cTh,
      setErr: setErr, setOk: setOk, saveBtn: saveBtn
    };

    document.body.appendChild(backdrop);
  }

  function field(id, label, input) {
    var lab = el("label", { "class": "acct-field__label", "for": id, text: label });
    var wrap = el("div", { "class": "acct-field" }, [ lab, input ]);
    return { wrap: wrap, input: input, label: lab };
  }

  /* ====================================================================== */
  /* open / close                                                           */
  /* ====================================================================== */
  function openModal(trigger) {
    if (!modal) return;
    lastTrigger = trigger || document.activeElement || null;
    syncModal(currentState());
    modal.hidden = false;
    document.body.classList.add("acct-open");

    keydownHandler = function (e) {
      if (e.key === "Escape") { e.preventDefault(); closeModal(); return; }
      if (e.key === "Tab") { trapTab(e); }
    };
    document.addEventListener("keydown", keydownHandler);

    /* focus the first sensible field */
    var first = auth.isAuthed() ? refs.sel : refs.email;
    if (first && typeof first.focus === "function") {
      try { first.focus(); } catch (e) { /* ignore */ }
    }
  }

  function closeModal() {
    if (!modal || modal.hidden) return;
    modal.hidden = true;
    document.body.classList.remove("acct-open");
    if (keydownHandler) { document.removeEventListener("keydown", keydownHandler); keydownHandler = null; }
    clearLines();
    var t = lastTrigger;
    lastTrigger = null;
    if (t && typeof t.focus === "function") { try { t.focus(); } catch (e) { /* ignore */ } }
  }

  function trapTab(e) {
    var card = modal.querySelector(".acct-modal__card");
    if (!card) return;
    var sel = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
    var nodes = Array.prototype.filter.call(card.querySelectorAll(sel), function (n) {
      return n.offsetParent !== null || n === document.activeElement;
    });
    if (!nodes.length) return;
    var firstN = nodes[0], lastN = nodes[nodes.length - 1];
    if (e.shiftKey && document.activeElement === firstN) {
      e.preventDefault(); lastN.focus();
    } else if (!e.shiftKey && document.activeElement === lastN) {
      e.preventDefault(); firstN.focus();
    }
  }

  /* ====================================================================== */
  /* logged-out: sign in / sign up                                          */
  /* ====================================================================== */
  function setAuthMode(mode) {
    authMode = mode === "signup" ? "signup" : "signin";
    var up = authMode === "signup";
    refs.tabSignin.classList.toggle("is-on", !up);
    refs.tabSignup.classList.toggle("is-on", up);
    refs.tabSignin.setAttribute("aria-selected", up ? "false" : "true");
    refs.tabSignup.setAttribute("aria-selected", up ? "true" : "false");
    refs.nameField.hidden = !up;
    refs.pass.setAttribute("autocomplete", up ? "new-password" : "current-password");
    refs.authSubmit.textContent = up ? "Create account" : "Sign in";
    hide(refs.authErr);
  }

  function onAuthSubmit(e) {
    e.preventDefault();
    hide(refs.authErr);
    var email = (refs.email.value || "").trim();
    var pass = refs.pass.value || "";
    var disp = (refs.name.value || "").trim();
    busy(refs.authSubmit, true);
    var p = authMode === "signup"
      ? auth.signup(email, pass, disp)
      : auth.login(email, pass);
    p.then(function () {
      busy(refs.authSubmit, false);
      /* success -> subscribe re-renders to the logged-in view; keep modal open
         so the user can immediately pick a bearing. */
      syncModal(currentState());
      var f = refs.sel || refs.activePart;
      if (f && typeof f.focus === "function") { try { f.focus(); } catch (er) { /* ignore */ } }
    }).catch(function (err) {
      busy(refs.authSubmit, false);
      showErr(refs.authErr, (err && err.message) || "Could not sign in.");
      try { refs.email.focus(); } catch (er) { /* ignore */ }
    });
  }

  /* ====================================================================== */
  /* logged-in: bearing picker                                              */
  /* ====================================================================== */
  function loadCatalog() {
    if (catalogCache) { populateSelect(); return; }
    auth.catalog().then(function (list) {
      catalogCache = Array.isArray(list) ? list : [];
      populateSelect();
    }).catch(function () {
      catalogCache = [];
      populateSelect();
    });
  }

  function bearingLabel(b) {
    return (b.part || "bearing") + "  -  Nb " + fmt(b.Nb) +
      ", Bd " + fmt(b.Bd) + ", Pd " + fmt(b.Pd) + " mm";
  }

  function populateSelect() {
    var sel = refs.sel;
    while (sel.firstChild) sel.removeChild(sel.firstChild);
    var list = catalogCache || [];
    for (var i = 0; i < list.length; i++) {
      sel.appendChild(el("option", { value: String(i), text: bearingLabel(list[i]) }));
    }
    sel.appendChild(el("option", { value: "custom", text: "Custom bearing..." }));

    /* pre-select the active bearing if it matches a catalog part */
    var setup = currentState().setup;
    var activePart = setup && setup.bearing ? setup.bearing.part : null;
    var matched = -1;
    if (activePart) {
      for (var j = 0; j < list.length; j++) {
        if (list[j].part === activePart) { matched = j; break; }
      }
    }
    if (matched >= 0) { sel.value = String(matched); }
    else if (activePart && list.length === 0) { sel.value = "custom"; }
    else if (activePart) { sel.value = "custom"; prefillCustom(setup.bearing); }
    else if (list.length) { sel.value = "0"; }
    else { sel.value = "custom"; }
    onSelectChange();
  }

  function prefillCustom(b) {
    if (!b) return;
    refs.cPart.value = b.part || "";
    refs.cNb.value = b.Nb != null ? b.Nb : "";
    refs.cBd.value = b.Bd != null ? b.Bd : "";
    refs.cPd.value = b.Pd != null ? b.Pd : "";
    refs.cTh.value = b.theta_deg != null ? b.theta_deg : "0";
  }

  function onSelectChange() {
    var isCustom = refs.sel.value === "custom";
    refs.custom.hidden = !isCustom;
    clearLines();
  }

  function onSaveBearing() {
    clearLines();
    var val = refs.sel.value;
    var bearing, name;
    if (val === "custom") {
      var part = (refs.cPart.value || "").trim();
      var nb = num(refs.cNb.value), bd = num(refs.cBd.value), pd = num(refs.cPd.value);
      var th = num(refs.cTh.value);
      if (!part) { showErr(refs.setErr, "Enter a part name for the custom bearing."); return; }
      if (nb == null || bd == null || pd == null) {
        showErr(refs.setErr, "Custom bearing needs Nb, Bd and Pd values.");
        return;
      }
      bearing = { part: part, Nb: nb, Bd: bd, Pd: pd, theta_deg: th == null ? 0 : th };
      name = part;
    } else {
      var idx = parseInt(val, 10);
      var entry = (catalogCache || [])[idx];
      if (!entry) { showErr(refs.setErr, "Pick a bearing from the list."); return; }
      bearing = entry;
      name = entry.part;
    }
    busy(refs.saveBtn, true);
    auth.setBearing(bearing, name).then(function (setup) {
      busy(refs.saveBtn, false);
      var part = (setup && setup.bearing && setup.bearing.part) || name;
      showOk(refs.setOk, "saved -- analyses now use " + part);
    }).catch(function (err) {
      busy(refs.saveBtn, false);
      showErr(refs.setErr, (err && err.message) || "Could not save bearing geometry.");
    });
  }

  /* ====================================================================== */
  /* sync modal to state                                                    */
  /* ====================================================================== */
  function syncModal(state) {
    if (!modal) return;
    var authed = !!(state && state.token);
    refs.title.textContent = authed ? "Your bearing setup" : "Account";
    refs.outView.hidden = authed;
    refs.inView.hidden = !authed;
    if (authed) {
      var user = state.user || {};
      refs.greet.textContent = "Signed in as " + (user.email || user.display_name || "you");
      renderActiveBearing(state.setup);
      loadCatalog();
    } else {
      setAuthMode(authMode);
    }
  }

  function renderActiveBearing(setup) {
    var b = setup && setup.bearing ? setup.bearing : null;
    var geom = refs.activeGeom;
    while (geom.firstChild) geom.removeChild(geom.firstChild);
    if (!b) {
      refs.activePart.textContent = "No bearing set";
      refs.activePart.classList.add("is-empty");
      geom.appendChild(el("dt", { text: "status" }));
      geom.appendChild(el("dd", { text: "pick one below" }));
      return;
    }
    refs.activePart.classList.remove("is-empty");
    refs.activePart.textContent = b.part || "bearing";
    var rows = [
      ["Nb", fmt(b.Nb)],
      ["Bd (mm)", fmt(b.Bd)],
      ["Pd (mm)", fmt(b.Pd)],
      ["angle (deg)", b.theta_deg != null ? fmt(b.theta_deg) : "0"]
    ];
    for (var i = 0; i < rows.length; i++) {
      geom.appendChild(el("dt", { text: rows[i][0] }));
      geom.appendChild(el("dd", { text: rows[i][1] }));
    }
  }

  /* ====================================================================== */
  /* line / button helpers                                                  */
  /* ====================================================================== */
  function hide(node) { if (node) { node.hidden = true; node.textContent = ""; } }
  function showErr(node, msg) { if (node) { node.textContent = msg; node.hidden = false; } }
  function showOk(node, msg) { if (node) { node.textContent = msg; node.hidden = false; } }
  function clearLines() { hide(refs.setErr); hide(refs.setOk); hide(refs.authErr); }
  function busy(btn, on) {
    if (!btn) return;
    btn.disabled = !!on;
    btn.classList.toggle("is-busy", !!on);
  }

  /* ====================================================================== */
  /* state plumbing                                                         */
  /* ====================================================================== */
  var _state = { token: null, user: null, setup: null };
  function currentState() { return _state; }

  function init() {
    buildNavControl();
    buildModal();

    auth.subscribe(function (state) {
      _state = state || { token: null, user: null, setup: null };
      renderNavControl(_state);
      if (modal && !modal.hidden) { syncModal(_state); }
    });

    /* resume the session; subscribe fires again with refreshed user/setup */
    if (typeof auth.restore === "function") {
      auth.restore().catch(function () { /* ignore -- already cleared */ });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
