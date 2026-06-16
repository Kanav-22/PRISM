/* ============================================================================
   PrismDrag -- movable / resizable instrument panels for the PRISM workbench.
   Pointer Events (mouse + touch + pen), drag-threshold to avoid accidental
   drags, bring-to-front on grab, optional corner-resize, grid snap, layout
   persistence (localStorage), and KEYBOARD accessibility (focus a panel, move
   with arrow keys) so drag is never the only way -- per UX guidance.

   Global: window.PrismDrag
     PrismDrag.board(container, opts) -> controller { reset(), arrange(), save() }
       container children with [data-panel] become draggable by their
       [data-drag-handle] (falls back to the whole panel). Initial position from
       data-x / data-y (px) or auto-flow. opts: { grid, storageKey, padding }.
   See website/CONTRACT.md.
   ========================================================================== */
(function () {
  "use strict";

  var THRESHOLD = 4;        // px before a press becomes a drag
  var Z = 40;               // running z-index for "bring to front"

  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }

  function board(container, opts) {
    opts = opts || {};
    var grid = opts.grid || 1;
    var pad = opts.padding != null ? opts.padding : 8;
    var key = opts.storageKey || null;
    var panels = Array.prototype.slice.call(container.querySelectorAll("[data-panel]"));
    var state = {};   // id -> {x,y,w,h,z}

    function snap(v) { return Math.round(v / grid) * grid; }
    function bounds() { return { w: container.clientWidth, h: container.clientHeight }; }

    function apply(el, s) {
      el.style.transform = "translate3d(" + s.x + "px," + s.y + "px,0)";
      if (s.w) el.style.width = s.w + "px";
      if (s.h) el.style.height = s.h + "px";
      if (s.z) el.style.zIndex = s.z;
    }
    function clampPos(el, s) {
      var b = bounds();
      s.x = clamp(s.x, pad, Math.max(pad, b.w - el.offsetWidth - pad));
      s.y = clamp(s.y, pad, Math.max(pad, b.h - el.offsetHeight - pad));
      return s;
    }

    function raise(el, id) { Z += 1; state[id].z = Z; el.style.zIndex = Z; }

    /* ---- auto-flow initial layout (masonry-ish columns) ------------------ */
    function arrange() {
      var b = bounds();
      var colW = 320, gap = 16;
      var cols = Math.max(1, Math.floor((b.w - pad) / (colW + gap)));
      var colH = new Array(cols).fill(pad);
      panels.forEach(function (el) {
        var c = colH.indexOf(Math.min.apply(null, colH));
        var x = pad + c * (colW + gap), y = colH[c];
        var id = el.dataset.panel;
        state[id] = { x: snap(x), y: snap(y), z: ++Z };
        clampPos(el, state[id]); apply(el, state[id]);
        colH[c] = y + el.offsetHeight + gap;
      });
      save();
    }

    function save() { if (key) try { localStorage.setItem(key, JSON.stringify(state)); } catch (e) {} }
    function load() {
      if (!key) return null;
      try { return JSON.parse(localStorage.getItem(key) || "null"); } catch (e) { return null; }
    }
    function reset() { if (key) try { localStorage.removeItem(key); } catch (e) {} arrange(); }

    /* ---- wire one panel -------------------------------------------------- */
    function wire(el) {
      var id = el.dataset.panel;
      var handle = el.querySelector("[data-drag-handle]") || el;
      var resizer = el.querySelector("[data-resize]");
      handle.classList.add("grab");
      if (!handle.hasAttribute("tabindex")) handle.tabIndex = 0;
      handle.setAttribute("role", "button");
      handle.setAttribute("aria-label", (el.dataset.title || id) + " -- drag to move, arrow keys to nudge");

      var drag = null;
      function down(e) {
        if (e.button != null && e.button !== 0) return;
        raise(el, id);
        drag = { sx: e.clientX, sy: e.clientY, ox: state[id].x, oy: state[id].y, moved: false };
        handle.setPointerCapture(e.pointerId);
        handle.classList.remove("grab"); handle.classList.add("grabbing");
      }
      function move(e) {
        if (!drag) return;
        var dx = e.clientX - drag.sx, dy = e.clientY - drag.sy;
        if (!drag.moved && Math.hypot(dx, dy) < THRESHOLD) return;
        drag.moved = true; el.classList.add("is-dragging");
        state[id].x = snap(drag.ox + dx); state[id].y = snap(drag.oy + dy);
        clampPos(el, state[id]); apply(el, state[id]);
      }
      function up(e) {
        if (!drag) return;
        try { handle.releasePointerCapture(e.pointerId); } catch (er) {}
        handle.classList.add("grab"); handle.classList.remove("grabbing");
        el.classList.remove("is-dragging");
        if (drag.moved) save();
        drag = null;
      }
      handle.addEventListener("pointerdown", down);
      handle.addEventListener("pointermove", move);
      handle.addEventListener("pointerup", up);
      handle.addEventListener("pointercancel", up);

      // keyboard nudge (accessibility: drag is not the only way)
      handle.addEventListener("keydown", function (e) {
        var step = e.shiftKey ? 40 : (grid > 1 ? grid : 12);
        var k = e.key, d = state[id];
        if (k === "ArrowLeft") d.x -= step; else if (k === "ArrowRight") d.x += step;
        else if (k === "ArrowUp") d.y -= step; else if (k === "ArrowDown") d.y += step; else return;
        e.preventDefault(); raise(el, id); clampPos(el, d); apply(el, d); save();
      });

      // optional resize via a corner handle
      if (resizer) {
        var rz = null;
        resizer.addEventListener("pointerdown", function (e) {
          e.stopPropagation(); raise(el, id);
          rz = { sx: e.clientX, sy: e.clientY, ow: el.offsetWidth, oh: el.offsetHeight };
          resizer.setPointerCapture(e.pointerId);
        });
        resizer.addEventListener("pointermove", function (e) {
          if (!rz) return;
          var minW = +el.dataset.minw || 240, minH = +el.dataset.minh || 160;
          state[id].w = Math.max(minW, rz.ow + (e.clientX - rz.sx));
          state[id].h = Math.max(minH, rz.oh + (e.clientY - rz.sy));
          apply(el, state[id]); clampPos(el, state[id]);
          el.dispatchEvent(new CustomEvent("panelresize", { bubbles: true }));
        });
        function rzUp(e) { if (!rz) return; try { resizer.releasePointerCapture(e.pointerId); } catch (er) {} rz = null; save(); }
        resizer.addEventListener("pointerup", rzUp);
        resizer.addEventListener("pointercancel", rzUp);
      }

      el.addEventListener("pointerdown", function () { raise(el, id); }, true);
    }

    // init: restore saved layout or auto-arrange
    var saved = load();
    panels.forEach(wire);
    if (saved && Object.keys(saved).length) {
      panels.forEach(function (el) {
        var s = saved[el.dataset.panel];
        if (s) { state[el.dataset.panel] = s; Z = Math.max(Z, s.z || Z); clampPos(el, s); apply(el, s); }
        else { state[el.dataset.panel] = { x: pad, y: pad, z: ++Z }; apply(el, state[el.dataset.panel]); }
      });
    } else {
      arrange();
    }

    // keep panels inside on resize
    var ro = new ResizeObserver(function () {
      panels.forEach(function (el) { clampPos(el, state[el.dataset.panel]); apply(el, state[el.dataset.panel]); });
    });
    ro.observe(container);

    return { reset: reset, arrange: arrange, save: save, state: state };
  }

  window.PrismDrag = { board: board };
})();
