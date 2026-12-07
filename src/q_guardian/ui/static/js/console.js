/* Q-Guardian Console — shell, navigation and router.
 * Renders the sidebar navigation, topbar breadcrumbs and system status,
 * then routes hash URLs (#/view, #/detection/:id) to the view modules.
 */
(function () {
  "use strict";

  var QG = window.QG || (window.QG = {});
  var U = QG.ui;

  var ICONS = {
    dashboard:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></svg>',
    scanner:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>',
    security:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/></svg>',
    detection:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>',
    threats:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="4"/><circle cx="12" cy="12" r="1"/></svg>',
    historical:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="20" x2="12" y2="10"/><line x1="18" y1="20" x2="18" y2="4"/><line x1="6" y1="20" x2="6" y2="16"/></svg>',
    pipeline:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>',
    rules:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>',
    models:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="5" width="14" height="14" rx="2"/><rect x="9" y="9" width="6" height="6"/></svg>',
    quantum:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="2"/><ellipse cx="12" cy="12" rx="10" ry="4.5"/><ellipse cx="12" cy="12" rx="10" ry="4.5" transform="rotate(60 12 12)"/><ellipse cx="12" cy="12" rx="10" ry="4.5" transform="rotate(120 12 12)"/></svg>',
    quantum_intelligence:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M12 2v20M2 12h20"/><path d="M4.93 4.93l14.14 14.14M4.93 19.07l14.14-14.14"/></svg>',
    training:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/></svg>',
    evaluation:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>',
    benchmarks:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="23 6 13.5 15.5 8.5 10.5 1 18"/><polyline points="17 6 23 6 23 12"/></svg>',
    audit:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>',
    observability:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>',
    configuration:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/><line x1="12" y1="21" x2="12" y2="12"/><line x1="12" y1="8" x2="12" y2="3"/><line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/><line x1="1" y1="14" x2="7" y2="14"/><line x1="9" y1="8" x2="15" y2="8"/><line x1="17" y1="16" x2="23" y2="16"/></svg>',
    documentation:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>',
    observability:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="23 6 16 13 11 10 1 20"/><polyline points="17 6 23 6 23 12"/></svg>',
    datasets:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/></svg>',
    scans:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="M9 12.5l2 2 4-4.5"/></svg>',
    analytics:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="20" x2="12" y2="10"/><line x1="18" y1="20" x2="18" y2="4"/><line x1="6" y1="20" x2="6" y2="16"/></svg>',
    reports:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="8" y1="13" x2="16" y2="13"/><line x1="8" y1="17" x2="13" y2="17"/></svg>',
    apikeys:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 2l-2 2m-7.61 7.61a5.5 5.5 0 1 1-7.78 7.78 5.5 5.5 0 0 1 7.78-7.78zm0 0L15.5 7.5m0 0l3 3L22 7l-3-3m-3.5 3.5L19 4"/></svg>',
    settings:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>',
  };

  var NAV = [
    {
      group: "Overview",
      items: [
        { id: "dashboard", label: "Dashboard", icon: ICONS.dashboard },
        { id: "scanner", label: "Scanner", icon: ICONS.scanner },
        { id: "security", label: "Security", icon: ICONS.security },
      ],
    },
      {
        group: "Analysis",
        items: [
          { id: "threats", label: "Threats", icon: ICONS.threats },
          { id: "detection", label: "Detection", icon: ICONS.detection },
          { id: "historical", label: "Historical Analytics", icon: ICONS.historical },
          { id: "pipeline", label: "Pipeline", icon: ICONS.pipeline },
          { id: "rules", label: "Rules", icon: ICONS.rules },
          { id: "models", label: "Models", icon: ICONS.models },
        ],
      },
    {
      group: "Quantum",
      items: [
        { id: "quantum_lab", label: "Quantum Lab", icon: ICONS.quantum },
        { id: "quantum", label: "Quantum Status", icon: ICONS.quantum },
        { id: "quantum_intelligence", label: "Quantum Intelligence", icon: ICONS.quantum_intelligence },
        { id: "ibm_quantum_dashboard", label: "IBM Hardware", icon: ICONS.quantum },
      ],
    },
    {
      group: "Research",
      items: [
        { id: "evaluation", label: "Evaluation", icon: ICONS.evaluation },
        { id: "benchmarks", label: "Benchmarks", icon: ICONS.benchmarks },
      ],
    },
    {
      group: "Workflow",
      items: [
        { id: "datasets", label: "Datasets", icon: ICONS.datasets },
        { id: "training", label: "Training", icon: ICONS.training },
        { id: "scans", label: "Security Scans", icon: ICONS.scans },
        { id: "analytics", label: "Analytics", icon: ICONS.analytics },
        { id: "reports", label: "Reports", icon: ICONS.reports },
      ],
    },
    {
      group: "System",
      items: [
        { id: "audit", label: "Audit", icon: ICONS.audit },
        { id: "observability", label: "Observability", icon: ICONS.observability },
        { id: "configuration", label: "Configuration", icon: ICONS.configuration },
        { id: "settings", label: "Settings", icon: ICONS.settings },
        { id: "api_keys", label: "API Keys", icon: ICONS.apikeys },
        { id: "documentation", label: "Documentation", icon: ICONS.documentation },
      ],
    },
  ];

  var VIEWS = (QG.views = QG.views || {});
  var appView = null;
  var currentRoute = null;

  /* ---- Authentication gate ------------------------------------------- */

  function requireLogin() {
    var current = window.location.hash || "#/dashboard";
    window.location.hash = "#/login?next=" + encodeURIComponent(current);
  }

  function onLogout() {
    window.location.hash = "#/login";
  }

  QG.console = QG.console || {};
  QG.console.requireLogin = requireLogin;
  QG.console.onLogout = onLogout;

  function findNavItem(id) {
    for (var i = 0; i < NAV.length; i += 1) {
      for (var j = 0; j < NAV[i].items.length; j += 1) {
        if (NAV[i].items[j].id === id) return NAV[i].items[j];
      }
    }
    return null;
  }

  function parseHash(hash) {
    var raw = (hash || "").replace(/^#/, "");
    var parts = raw.split("/").filter(Boolean);
    var query = {};
    var last = parts[parts.length - 1];
    if (last && last.indexOf("?") !== -1) {
      var pieces = last.split("?");
      parts[parts.length - 1] = pieces[0];
      pieces.slice(1).forEach(function (chunk) {
        chunk.split("&").forEach(function (pair) {
          if (!pair) return;
          var eq = pair.indexOf("=");
          if (eq === -1) {
            query[decodeURIComponent(pair)] = "";
          } else {
            query[decodeURIComponent(pair.slice(0, eq))] = decodeURIComponent(pair.slice(eq + 1));
          }
        });
      });
    }
    return { segments: parts, query: query };
  }

  function resolveRoute(route) {
    var segments = route.segments;
    var first = segments[0] || "dashboard";
    var params = Object.assign({}, route.query);

    if (first === "detection" && segments.length > 1) {
      params.id = decodeURIComponent(segments[1]);
    }

    if (first === "training" && segments.length > 1) {
      params.id = decodeURIComponent(segments[1]);
    }

    if (first === "scans" && segments.length > 1) {
      params.id = decodeURIComponent(segments[1]);
    }

    var view = VIEWS[first];
    if (!view) {
      return { view: null, activeId: first };
    }
    if (first === "scans" && params.id && VIEWS.scan_history) {
      view = VIEWS.scan_history;
    }
    return { view: view, activeId: first, params: params };
  }

  function renderNav(activeId) {
    var nav = document.getElementById("sideNav");
    var html = NAV.map(function (group) {
      var items = group.items
        .map(function (item) {
          return (
            '<a class="nav-item' + (item.id === activeId ? " active" : "") + '" href="#/' + item.id + '">' +
            '<span class="nav-icon" aria-hidden="true">' + item.icon + "</span>" +
            '<span>' + U.text(item.label) + "</span>" +
            "</a>"
          );
        })
        .join("");
      return (
        '<div class="nav-group">' +
        '<span class="nav-group-label">' + U.text(group.group) + "</span>" +
        items +
        "</div>"
      );
    }).join("");
    nav.innerHTML = html;
  }

  function renderCrumbs(view, params) {
    var crumbs = document.getElementById("breadcrumbs");
    var html =
      '<a class="crumb" href="#/dashboard">Console</a>' +
      '<span class="crumb-sep">/</span>';
    if (view && view.crumb) {
      html +=
        '<a class="crumb" href="#/detection">' + U.text(view.title) + "</a>" +
        '<span class="crumb-sep">/</span>' +
        '<span class="crumb current">' + U.text(view.crumb(params)) + "</span>";
    } else if (view) {
      html += '<span class="crumb current">' + U.text(view.title) + "</span>";
    } else {
      html += '<span class="crumb current">Not found</span>';
    }
    crumbs.innerHTML = html;
  }

  function showError(message) {
    if (appView) {
      appView.innerHTML =
        '<div class="page-head"><div><h2 class="page-title">Error</h2></div></div>' +
        U.errorState(message || "Something went wrong while loading this view.");
    }
  }

  function renderUserBar() {
    var el = document.getElementById("userBar");
    if (!el) return;
    var authed = QG.auth && QG.auth.isAuthed();
    var user = (QG.auth && QG.auth.user()) || "";
    if (!authed) {
      el.innerHTML = "";
      return;
    }
    var label = user ? U.text(user) : "Operator";
    el.innerHTML =
      '<span class="user-chip">' + label + "</span>" +
      '<button type="button" class="btn ghost" id="logoutBtn">Log out</button>';
    var btn = el.querySelector("#logoutBtn");
    if (btn) {
      btn.addEventListener("click", function () {
        if (QG.auth && typeof QG.auth.logout === "function") {
          QG.auth.logout();
        }
      });
    }
  }

  function render() {
    var route = parseHash(window.location.hash);
    var resolved = resolveRoute(route);

    /* Sign-out control only exists for authenticated sessions. */
    var logoutBtn = document.getElementById("logoutBtn");
    if (logoutBtn) {
      logoutBtn.style.display = QG.auth.isAuthed() ? "inline-flex" : "none";
    }

    /* Login gate: users without a session may only see the login view.
     * Protected views are never rendered unauthenticated, so they cannot
     * generate a wall of 401 errors; the destination hash is preserved so
     * a successful login returns the user where they were headed. */
    if (!QG.auth.isAuthed() && resolved.view !== VIEWS.login && VIEWS.login) {
      requireLogin();
      return;
    }

    renderNav(resolved.activeId);
    renderUserBar();

    /* Route guard: everything except the login view requires an active
     * session. Unauthenticated visitors are routed to the login view. */
    if (resolved.activeId !== "login" && !(QG.auth && QG.auth.isAuthed())) {
      QG.console.requireLogin();
      return;
    }

    /* Signed-in operators are never left on the login view, nor stranded on
     * an unknown route by a mangled redirect — an active session always
     * lands on the dashboard. */
    if ((resolved.activeId === "login" || !resolved.view) && QG.auth && QG.auth.isAuthed()) {
      window.location.replace("#/dashboard");
      return;
    }

    if (!resolved.view) {
      renderCrumbs(null, null);
      showError("Unknown route: #/" + resolved.activeId);
      return;
    }

    renderCrumbs(resolved.view, resolved.params);
    appView = document.getElementById("appView");
    if (!appView) return;

    /* Tell the previously rendered view its session in this container is
     * over, so polling timers / listeners are stopped before the next view
     * replaces the DOM (prevents interval and listener leaks). */
    if (appView._viewCleanup) {
      appView._viewCleanup();
      appView._viewCleanup = null;
    }

    Promise.resolve()
      .then(function () {
        return resolved.view.render(appView, resolved.params);
      })
      .catch(function (err) {
        showError(err && err.message ? err.message : "Unknown error.");
      });
  }

  function setStatus(state, text) {
    var dot = document.getElementById("statusDot");
    var label = document.getElementById("statusText");
    if (dot) dot.className = "pulse " + (state || "");
    if (label) label.textContent = text || "";
  }

  async function refreshStatus() {
    setStatus("checking", "checking…");
    try {
      var payload = await QG.api.get(QG.api.endpoints.health);
      var status = payload && payload.status ? payload.status : "operational";
      if (status === "healthy") {
        setStatus("ok", "operational");
      } else if (status === "degraded") {
        setStatus("degraded", "degraded");
      } else {
        setStatus("ok", String(status));
      }
    } catch (err) {
      setStatus("down", "offline");
    }
  }

  async function loadVersion() {
    var el = document.getElementById("versionInfo");
    if (!el) return;
    try {
      var payload = await QG.api.get(QG.api.endpoints.version);
      var version = QG.api.data(payload);
      el.textContent = "Q-Guardian v" + (version ? version.version : "—");
    } catch (err) {
      el.textContent = "Q-Guardian";
    }
  }

  function initMobileNav() {
    var menuBtn = document.getElementById("menuBtn");
    var sidebar = document.querySelector(".sidebar");
    var backdrop = document.getElementById("navBackdrop");
    if (!menuBtn || !sidebar || !backdrop) return;

    function small() {
      return window.matchMedia("(max-width: 1024px)").matches;
    }

    function openNav() {
      if (!small()) return;
      sidebar.classList.add("open");
      backdrop.classList.add("open");
      document.body.classList.add("nav-open");
      menuBtn.setAttribute("aria-expanded", "true");
    }

    function closeNav() {
      sidebar.classList.remove("open");
      backdrop.classList.remove("open");
      document.body.classList.remove("nav-open");
      menuBtn.setAttribute("aria-expanded", "false");
    }

    menuBtn.addEventListener("click", function () {
      if (sidebar.classList.contains("open")) closeNav();
      else openNav();
    });

    backdrop.addEventListener("click", closeNav);

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape") closeNav();
    });

    document.addEventListener("click", function (event) {
      var node = event.target;
      while (node && node !== document) {
        if (node.classList && node.classList.contains("nav-item")) {
          closeNav();
          return;
        }
        node = node.parentNode;
      }
    });

    window.addEventListener("hashchange", closeNav);

    window.addEventListener("resize", function () {
      if (!small()) closeNav();
    });
  }

  function boot() {
    initMobileNav();
    window.addEventListener("hashchange", render);
    render();

    if (QG.auth.isAuthed()) {
      loadVersion();
      refreshStatus();
    }
    /* Poll the health endpoint only while a session exists. */
    setInterval(function () {
      if (QG.auth.isAuthed()) refreshStatus();
    }, 20000);
  }

  QG.console = {
    requireLogin: function () {
      var hint = window.location.hash || "";
      /* Never re-nest a login redirect on top of itself: once the hash is
       * on #/login?next=..., keep that destination instead of re-encoding
       * it into an unparseable nested next param. */
      if (/^#\/login([?#]|$)/.test(hint)) return;
      var next = hint || "#/dashboard";
      if (next[0] !== "#") next = "#" + next;
      window.location.hash = "#/login?next=" + encodeURIComponent(next);
    },

    onLogout: function () {
      window.location.hash = "#/login";
    },

    logout: function () {
      if (QG.auth && typeof QG.auth.logout === "function") {
        QG.auth.logout();
      }
    },
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
