/* ============================================================================
   nav.js -- PRISM shared navigation a11y/mobile layer (zero-build, no deps).
   Injects, on every page, three things the static nav was missing:

     1. a "skip to content" link (first focusable element on the page);
     2. a focus target on <main> (id + tabindex=-1) so the skip link lands;
     3. an accessible mobile menu: a hamburger disclosure button that toggles
        the existing .nav__links row into a dropdown below 760px (where the
        text links were previously display:none with no replacement).

   The button carries aria-expanded / aria-controls; ESC closes and restores
   focus to the toggle; clicking a link or outside the menu closes it; crossing
   the desktop breakpoint resets state. All motion is CSS and reduced-motion
   safe. Plain classic script; defensively no-ops if the nav is absent.
   ========================================================================== */
(function () {
  "use strict";

  var MOBILE_MAX = 760; // keep in sync with the base.css nav breakpoint
  var nav = null, links = null, toggle = null;

  function $(sel, root) { return (root || document).querySelector(sel); }

  /* ---- 1 + 2: skip link + main focus target ----------------------------- */
  function injectSkipLink() {
    var main = $("main");
    if (main) {
      if (!main.id) main.id = "main-content";
      if (!main.hasAttribute("tabindex")) main.setAttribute("tabindex", "-1");
    }
    var targetId = (main && main.id) || "main-content";

    // avoid double-injection if the script is somehow included twice
    if (document.querySelector(".skip-link")) return;

    var skip = document.createElement("a");
    skip.className = "skip-link";
    skip.href = "#" + targetId;
    skip.textContent = "Skip to content";
    skip.addEventListener("click", function () {
      // ensure programmatic focus even though the anchor sets the hash
      if (main && typeof main.focus === "function") {
        setTimeout(function () { try { main.focus(); } catch (e) {} }, 0);
      }
    });
    document.body.insertBefore(skip, document.body.firstChild);
  }

  /* ---- 3: mobile disclosure menu ---------------------------------------- */
  function isOpen() { return nav && nav.classList.contains("is-open"); }

  function setOpen(open) {
    if (!nav || !toggle) return;
    nav.classList.toggle("is-open", !!open);
    toggle.setAttribute("aria-expanded", open ? "true" : "false");
    toggle.setAttribute("aria-label", open ? "Close menu" : "Open menu");
  }

  function injectToggle() {
    if (!nav || !links) return;
    if (!links.id) links.id = "primary-nav";

    toggle = document.createElement("button");
    toggle.type = "button";
    toggle.className = "nav__toggle";
    toggle.setAttribute("aria-expanded", "false");
    toggle.setAttribute("aria-controls", links.id);
    toggle.setAttribute("aria-label", "Open menu");
    toggle.innerHTML = '<span class="nav__toggle-bars" aria-hidden="true"></span>';

    toggle.addEventListener("click", function (e) {
      e.stopPropagation();
      setOpen(!isOpen());
    });

    // place the toggle as the last child of the nav bar (sits at the right
    // on mobile; hidden by CSS on desktop)
    nav.appendChild(toggle);
  }

  function wireDismissers() {
    // close when a menu link is chosen (in-page nav or route change)
    if (links) {
      links.addEventListener("click", function (e) {
        var a = e.target && e.target.closest ? e.target.closest("a") : null;
        if (a) setOpen(false);
      });
    }

    // ESC closes and returns focus to the toggle
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && isOpen()) {
        setOpen(false);
        if (toggle) { try { toggle.focus(); } catch (er) {} }
      }
    });

    // click outside the open menu closes it
    document.addEventListener("click", function (e) {
      if (!isOpen()) return;
      var t = e.target;
      if (nav && !nav.contains(t)) setOpen(false);
    });

    // crossing back to desktop width clears the open state (so aria-expanded
    // never lies once the links are back in the bar)
    var mql = window.matchMedia("(min-width: " + (MOBILE_MAX + 1) + "px)");
    var onChange = function () { if (mql.matches) setOpen(false); };
    if (mql.addEventListener) mql.addEventListener("change", onChange);
    else if (mql.addListener) mql.addListener(onChange); // older Safari
  }

  /* ---- 4: prefetch the next likely route on hover/touch ------------------
     The most common next navigation is whichever in-app link the pointer is
     about to click. On first hover (or touchstart) of an internal page link,
     inject a <link rel="prefetch"> so the destination HTML is warm by click
     time. Once per URL; skipped on Save-Data / slow connections. */
  var prefetched = {};
  function prefetch(url) {
    if (!url || prefetched[url]) return;
    prefetched[url] = true;
    var l = document.createElement("link");
    l.rel = "prefetch"; l.href = url; l.as = "document";
    document.head.appendChild(l);
  }
  function wirePrefetch() {
    var c = navigator.connection || {};
    if (c.saveData || /(^|-)2g$/.test(c.effectiveType || "")) return; // respect data-saver/slow links
    function onHint(e) {
      var a = e.target && e.target.closest ? e.target.closest('a[href$=".html"]') : null;
      if (!a) return;
      var href = a.getAttribute("href");
      // same-origin, in-app page links only (skip hashes, external, current page)
      if (!href || /^https?:/i.test(href) || href.charAt(0) === "#") return;
      if (a.pathname && a.pathname === location.pathname) return;
      prefetch(a.href);
    }
    document.addEventListener("pointerenter", onHint, true);
    document.addEventListener("touchstart", onHint, { capture: true, passive: true });
  }

  function init() {
    nav = $(".nav");
    links = $(".nav__links");
    injectSkipLink();
    if (nav && links) {
      injectToggle();
      wireDismissers();
    }
    wirePrefetch();
  }

  if (document.readyState === "loading")
    document.addEventListener("DOMContentLoaded", init);
  else
    init();
})();
