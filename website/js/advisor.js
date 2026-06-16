/* ============================================================================
   advisor.js -- the standalone Advisor page. Thin: it just mounts the shared
   PrismChat widget (js/lib/chat.js) onto the page's .chat panel. No reading
   context here -- this is general Q&A. The Workbench mounts the same widget WITH
   a getContext() so questions are tied to the live reading. ASCII-safe.
   ========================================================================== */
(function () {
  "use strict";

  function init() {
    var root = document.querySelector(".chat");
    if (!root || !window.PrismChat) return;
    var chat = window.PrismChat.attach(root, {});
    if (chat) chat.focus();
  }

  if (document.readyState !== "loading") init();
  else document.addEventListener("DOMContentLoaded", init);
})();
