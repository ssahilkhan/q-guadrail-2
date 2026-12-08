/* Light / dark theme switch. Default = dark ("Quantum"); choice is kept in localStorage. */
(function () {
  "use strict";
  var KEY = "qg-theme";
  var root = document.documentElement;

  function read() {
    try { return localStorage.getItem(KEY) === "light" ? "light" : "dark"; } catch (e) { return "dark"; }
  }
  function apply(theme) {
    root.setAttribute("data-theme", theme);
    var meta = document.querySelector('meta[name="color-scheme"]');
    if (meta) meta.setAttribute("content", theme);
    var btn = document.getElementById("themeToggle");
    if (btn) {
      var next = theme === "dark" ? "light" : "dark";
      btn.setAttribute("aria-label", "Switch to " + next + " theme");
      btn.setAttribute("title", "Switch to " + next + " theme");
      btn.textContent = theme === "dark" ? "☀ Light" : "☾ Dark";
    }
  }

  apply(read()); // before first paint (script is in <head>)

  document.addEventListener("DOMContentLoaded", function () {
    var btn = document.getElementById("themeToggle");
    apply(read());
    if (!btn) return;
    btn.addEventListener("click", function () {
      var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      try { localStorage.setItem(KEY, next); } catch (e) { /* ignore */ }
      apply(next);
    });
  });
})();
