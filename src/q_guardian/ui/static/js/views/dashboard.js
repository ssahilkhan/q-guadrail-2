/* Q-Guardian Console — Dashboard view.
 * Overview aggregates from /console/summary plus a quick-scan control and
 * the most recent analyses. All numbers come from the live API.
 */
(function () {
  "use strict";

  var QG = window.QG || (window.QG = {});
  QG.views = QG.views || {};
  var api = QG.api;
  var U = QG.ui;

  function renderDistribution(history) {
    var total = history.total || 0;
    if (!total) return U.emptyState("No scans recorded yet. Run a scan from the Scanner page.");
    var rows = [
      { key: "allowed", label: "Allowed", count: history.allowed || 0, cls: "success" },
      { key: "warn", label: "Warning", count: history.warn || 0, cls: "warning" },
      { key: "review", label: "Review", count: history.review || 0, cls: "review" },
      { key: "block", label: "Blocked", count: history.blocked || 0, cls: "block" },
    ];
    var bars = rows
      .map(function (row) {
        var pct = Math.round((row.count / total) * 100);
        return (
          '<div class="dist-row">' +
          '<span class="dist-label">' + row.label + "</span>" +
          '<div class="dist-track"><div class="dist-fill ' + row.cls + '" style="width:' + pct + '%"></div></div>' +
          '<span class="dist-value">' + row.count + "</span>" +
          "</div>"
        );
      })
      .join("");
    return '<div class="distribution">' + bars + "</div>";
  }

  function renderComponents(components) {
    if (!components || !components.length) return U.emptyState("No pipeline components reported.");
    var rows = components.map(function (component) {
      return [
        { value: component.name, cls: "cell-strong" },
        U.statusBadge(component.status),
        component.detail,
      ];
    });
    return U.table(["Stage", "Status", "Details"], rows);
  }

  /* ---- Service health (real data from /health + /system/status) --------- */

  var STATE_TONES = {
    healthy: "healthy",
    connected: "healthy",
    degraded: "degraded",
    unavailable: "block",
    not_configured: "low",
    neutral: "neutral",
  };

  function stateMeta(value) {
    var key = String(value || "").toLowerCase();
    var map = {
      healthy: { label: "Healthy", key: "healthy" },
      operational: { label: "Operational", key: "healthy" },
      connected: { label: "Connected", key: "connected" },
      degraded: { label: "Degraded", key: "degraded" },
      unhealthy: { label: "Unavailable", key: "unavailable" },
      unreachable: { label: "Unavailable", key: "unavailable" },
      down: { label: "Unavailable", key: "unavailable" },
      not_configured: { label: "Not configured", key: "not_configured" },
      disabled: { label: "Not configured", key: "not_configured" },
    };
    var meta = map[key] || { label: String(value || "Unknown"), key: "neutral" };
    meta.class = STATE_TONES[meta.key] || "neutral";
    return meta;
  }

  function unavailable() {
    return { label: "Unavailable", key: "unavailable", class: "block" };
  }

  function renderHealthSection(health, statusData) {
    var sys = health ? stateMeta(health.status) : unavailable();
    var dbHealth = (health && health.database) || {};
    var db = stateMeta(dbHealth.status);
    var st = statusData ? stateMeta(statusData.status) : unavailable();

    var agreeRow;
    if (!health || !statusData) {
      agreeRow = { label: "Cross-check", html: U.badge("Status endpoint(s) not reachable", "low") };
    } else if (
      (String(health.status).toLowerCase() === "healthy" && String(statusData.status).toLowerCase() === "operational") ||
      (String(health.status).toLowerCase() === "degraded" && String(statusData.status).toLowerCase() === "degraded")
    ) {
      agreeRow = { label: "Cross-check", html: U.badge("/system/status agrees with /health", "healthy") };
    } else {
      /* The two health sources disagree — surface it instead of hiding it. */
      agreeRow = {
        label: "Cross-check",
        html: U.badge("MISMATCH — /system/status reports \"" + statusData.status + "\" while /health reports \"" + health.status + "\"", "block"),
      };
    }

    var dbMessage =
      dbHealth.message ||
      (statusData && statusData.database && statusData.database.message) ||
      "No database health reported.";

    return (
      '<div class="grid grid-3">' +
      '<div class="card"><div class="card-head"><div class="card-title">System Health</div>' +
      '<div class="card-sub">Liveness probe derived from live dependency checks</div></div>' +
      U.keyValue([
        { label: "Status", html: U.badge(sys.label, sys.class) },
        { label: "Environment", value: (health && health.environment) || "—" },
        { label: "Version", value: (health && health.version) || "—", mono: true },
      ]) +
      "</div>" +
      '<div class="card"><div class="card-head"><div class="card-title">Database</div>' +
      '<div class="card-sub">MongoDB connectivity as reported by the backend</div></div>' +
      U.keyValue([
        { label: "Status", html: U.badge(db.label, db.class) },
        { label: "Detail", value: dbMessage, mono: true },
      ]) +
      "</div>" +
      '<div class="card"><div class="card-head"><div class="card-title">API Status</div>' +
      '<div class="card-sub">Backend /system/status endpoint</div></div>' +
      U.keyValue([
        { label: "State", html: U.badge(st.label, st.class) },
        agreeRow,
      ]) +
      "</div>" +
      "</div>"
    );
  }

  function renderRecent(history) {
    if (!history.items || !history.items.length) {
      return U.emptyState("No scans recorded yet.");
    }
    var rows = history.items.map(function (item) {
      return [
        {
          html: '<a class="row-link" href="#/detection/' + encodeURIComponent(item.analysis_id) + '">' +
            U.text(item.analysis_id.slice(0, 8)) + "</a>",
          title: item.analysis_id,
        },
        U.fmtDateTime(item.timestamp),
        U.decisionBadge(item.decision),
        { value: Math.round(Number(item.risk_score || 0) * 100) + "%", cls: "cell-mono" },
        item.finding_count,
        item.processing_time_ms == null ? "—" : item.processing_time_ms + " ms",
      ];
    });
    return U.table(
      ["Analysis", "Timestamp", "Decision", "Risk", "Findings", "Time"],
      rows
    );
  }

  QG.views.dashboard = {
    title: "Dashboard",
    group: "overview",
    render: async function (el) {
          el.innerHTML = U.loadingState("Loading dashboard…");

          /* Core aggregates are database-backed (the backend persists scan
           * history in MongoDB). When the database is unavailable the live
           * endpoints return 503 DATABASE_ERROR — the dashboard degrades to
           * explicit "Unavailable" states instead of failing the page. */
          var summary = null;
          var history = null;
          var summaryError = null;
          var historyError = null;
          try {
            summary = api.data(await api.get(api.endpoints.summary));
          } catch (err) {
            summaryError = err;
          }
          try {
            history = api.envelope(
              await api.get(api.endpoints.analysis + "?limit=6")
            );
          } catch (err) {
            historyError = err;
          }

          /* Service-health probes are database-independent and must always
           * render — they are never allowed to break (or be held back by)
           * the rest of the dashboard. */
          var health = null;
          var statusData = null;
          try {
            health = await api.get(api.endpoints.health);
          } catch (err) {
            /* health endpoint unavailable — dashboard stays functional */
          }
          try {
            statusData = api.data(await api.get(api.endpoints.status));
          } catch (err) {
            /* system status unavailable — dashboard stays functional */
          }

          var components = summary ? (summary.components || []).length : null;
          var rules = summary ? summary.rules || {} : {};
          var ml = summary ? summary.ml || {} : {};
          var quantum = summary ? summary.quantum || {} : {};
          var backends = quantum.backends || [];
          var installed = backends.filter(function (b) {
            return b.installed;
          }).length;
          var historyCounts = (summary && summary.history) || {};

      el.innerHTML =
        '<div class="page-head">' +
        "<div>" +
        '<h2 class="page-title">Security Overview</h2>' +
        '<p class="page-sub">Real-time posture of the Q-Guardian runtime security pipeline: detection rules, model availability, quantum research backends and recent scan activity.</p>' +
        "</div>" +
        "</div>" +

        '<div class="section-title">Service Health</div>' +
        renderHealthSection(health, statusData) +

        '<div class="card">' +
        '<div class="card-head"><div><div class="card-title">Quick Scan</div>' +
        '<div class="card-sub">Submit a prompt through the full analysis pipeline (normalize, validate, features, rules, optional ML).</div></div></div>' +
        '<form id="dashboardScanForm">' +
        '<div class="field">' +
        '<textarea id="dashboardScanInput" rows="3" maxlength="100000" placeholder="Paste a prompt to analyze…"></textarea>' +
        "</div>" +
        '<div class="row end"><button type="submit" class="btn primary" id="dashboardScanBtn">Analyze Prompt</button></div>' +
        "</form>" +
        "</div>" +

        '<div class="grid grid-4">' +
        U.statCard("Pipeline Components", components == null ? "—" : components, components == null ? "unavailable" : "stages reported", components == null ? "low" : "success") +
        U.statCard("Detection Rules", rules.total != null ? rules.enabled != null ? rules.enabled + " / " + rules.total : rules.total : "—", rules.enabled != null ? "enabled / total" : "unavailable", rules.total != null ? "success" : "low") +
        U.statCard("ML Models", ml.total_models != null ? ml.loaded_models + " / " + ml.total_models : "—", ml.active ? "active" : ml.total_models != null ? "no models loaded" : "unavailable", ml.active ? "success" : ml.total_models != null ? "warning" : "low") +
        U.statCard("Quantum Backends", backends.length ? installed + " / " + backends.length : "—", backends.length ? "installed / available" : "unavailable", backends.length ? "info" : "low") +
        "</div>" +

        '<div class="grid grid-2">' +
        '<div class="card"><div class="card-head"><div class="card-title">Decision Distribution</div>' +
        '<div class="card-sub">' + (summary ? U.fmtNum(historyCounts.total || 0) + " scans in this session" : "unavailable — scan history requires the database backend") + "</div></div>" +
        (summary ? renderDistribution(historyCounts) : U.emptyState("Overview aggregates unavailable. The backend rejected the summary request — see the Database status above.")) +
        "</div>" +
        '<div class="card"><div class="card-head"><div class="card-title">Pipeline Stages</div></div>' +
        renderComponents(summary.components || []) +
        "</div>" +
        "</div>" +

        '<div class="section-title">Recent Scans</div>' +
        '<div class="card" style="padding:0;box-shadow:none;border:none;background:transparent;">' +
        (summaryError || historyError
          ? U.emptyState("Recent scans unavailable — scan history requires the database backend (see the Database status above).")
          : renderRecent(history)) +
        "</div>";

      var form = el.querySelector("#dashboardScanForm");
      var input = el.querySelector("#dashboardScanInput");
      var btn = el.querySelector("#dashboardScanBtn");
      form.addEventListener("submit", async function (event) {
        event.preventDefault();
        var prompt = input.value.trim();
        if (!prompt) {
          U.toast("Enter a prompt to analyze.", "error");
          return;
        }
        btn.disabled = true;
        try {
          var result = await api.post(api.endpoints.scan, { prompt: prompt });
          var item = api.data(result);
          U.toast("Analysis completed — " + item.decision);
          window.location.hash = "#/detection/" + encodeURIComponent(item.analysis_id);
        } catch (err) {
          U.toast(err.message || "Scan failed.", "error");
        } finally {
          btn.disabled = false;
        }
      });
    },
  };
})();
