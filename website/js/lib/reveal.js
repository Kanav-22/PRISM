/* PrismReveal -- scroll-reveal, count-up readouts, nav active state, year.
   Tiny, dependency-free, reduced-motion aware. Include on every page. */
(function () {
  "use strict";
  var REDUCE = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // scroll reveal with stagger (children of [data-reveal-group] stagger in)
  var io = new IntersectionObserver(function (entries) {
    entries.forEach(function (e) {
      if (!e.isIntersecting) return;
      var el = e.target, delay = +(el.dataset.revealDelay || 0);
      setTimeout(function () { el.classList.add("in"); }, REDUCE ? 0 : delay);
      io.unobserve(el);
    });
  }, { threshold: 0.12, rootMargin: "0px 0px -8% 0px" });

  function init() {
    document.querySelectorAll("[data-reveal-group]").forEach(function (group) {
      group.querySelectorAll("[data-reveal]").forEach(function (el, i) {
        if (!el.dataset.revealDelay) el.dataset.revealDelay = i * 70;
      });
    });
    document.querySelectorAll("[data-reveal]").forEach(function (el) { io.observe(el); });

    // count-up: <b data-count="51.2" data-suffix=" kHz" data-dp="1">0</b>
    var counters = document.querySelectorAll("[data-count]");
    var cio = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (!e.isIntersecting) return;
        var el = e.target, end = parseFloat(el.dataset.count);
        var dp = el.dataset.dp != null ? +el.dataset.dp : (end % 1 ? 1 : 0);
        var suf = el.dataset.suffix || "", pre = el.dataset.prefix || "";
        if (REDUCE) { el.textContent = pre + end.toFixed(dp) + suf; cio.unobserve(el); return; }
        var t0 = null, dur = 1200;
        function step(ts) {
          t0 = t0 || ts; var k = Math.min(1, (ts - t0) / dur);
          var e2 = 1 - Math.pow(1 - k, 3);
          el.textContent = pre + (end * e2).toFixed(dp) + suf;
          if (k < 1) requestAnimationFrame(step);
        }
        requestAnimationFrame(step); cio.unobserve(el);
      });
    }, { threshold: 0.6 });
    counters.forEach(function (el) { cio.observe(el); });

    // active nav link by filename
    var here = location.pathname.split("/").pop() || "index.html";
    document.querySelectorAll(".nav__links a[href]").forEach(function (a) {
      var href = a.getAttribute("href").split("/").pop();
      if (href === here || (here === "" && href === "index.html")) a.setAttribute("aria-current", "page");
    });

    // current year
    document.querySelectorAll("[data-year]").forEach(function (el) {
      el.textContent = new Date().getFullYear();
    });
  }

  if (document.readyState !== "loading") init();
  else document.addEventListener("DOMContentLoaded", init);
})();
