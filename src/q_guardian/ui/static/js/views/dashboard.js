/* Q-Guardian Console — Dashboard view.
 * Product-workflow overview: aggregates from /api/v1/analytics/summary and
 * the most recent security scans. All numbers come from real persisted
 * artifacts — the console never fabricates a figure.
 */
(function () {
  "use strict";

  var QG = window.QG || (window.QG = {});
  QG.views = QG.views || {};
  var api = QG.api;
  var U = QG.ui;

  function renderVerdictDistribution(summary) {
    var history = summary.history || {};
    var byVerdict = {
      blocked: history.blocked || 0,
      review: history.review || 0,
      warn: history.warn || 0,
      allowed: history.allowed || 0,
    };
    var displayed = history.displayed || 0;
    var totalStored = history.total_stored || displayed;
    if (totalStored === 0) return U.emptyState("No security scans recorded yet. Run a security scan from the Scanner page.");
    var rows = [
      { label: "Allowed", count: byVerdict.allowed, cls: "success" },
      { label: "Warn", count: byVerdict.warn, cls: "review" },
      { label: "Review", count: byVerdict.review, cls: "block" },
      { label: "Blocked", count: byVerdict.blocked, cls: "block" },
    ];
    var bars = rows
      .map(function (row) {
        var pct = totalStored ? Math.round((row.count / totalStored) * 100) : 0;
        return (
          '<div class="dist-row">' +
          '<span class="dist-label">' + row.label + "</span>" +
          '<div class="dist-track"><div class="dist-fill ' + row.cls + '" style="width:' + pct + '%"></div></div>' +
          '<span class="dist-value">' + row.count + "</span>" +
          "</div>"
        );
      })
      .join("");
    var scopeText = displayed === totalStored
      ? "All " + totalStored + " stored scans"
      : "Showing newest " + displayed + " of " + totalStored + " stored scans";
    return (
      '<div class="distribution">' + bars + "</div>" +
      '<div class="dist-scope">' + U.esc(scopeText) + " — decision distribution across all persisted security scans</div>"
    );
  }

  function renderTimeline(timeline) {
    if (!timeline || !timeline.length) {
      return U.emptyState("No scan activity in the last 14 days.");
    }
    var max = 0;
    timeline.forEach(function (day) {
      if (day.scans > max) max = day.scans;
    });
    var bars = timeline
      .map(function (day) {
        var pct = max ? Math.round((day.scans / max) * 100) : 0;
        var label = new Date(day.date + "T00:00:00Z").toLocaleDateString("en-US", { month: "short", day: "2-digit" });
        return (
          '<div class="dist-row" title="' + U.esc(day.date) + " — " + day.scans + ' scan(s)">' +
          '<span class="dist-label">' + label + "</span>" +
          '<div class="dist-track"><div class="dist-fill info" style="width:' + pct + '%"></div></div>' +
          '<span class="dist-value">' + day.scans + "</span>" +
          "</div>"
        );
      })
      .join("");
    return '<div class="distribution">' + bars + "</div>";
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

  function renderRecent(scans) {
    if (!scans || !scans.length) {
      return U.emptyState("No security scans recorded yet.");
    }
    var rows = scans.map(function (scan) {
      var verdict = scan.verdict || {};
      return [
        {
          html: '<a class="row-link" href="#/scans/' + encodeURIComponent(scan.scan_id) + '">' +
            U.text(scan.scan_id) + "</a>",
          title: scan.scan_id,
        },
        U.fmtDateTime(scan.created_at),
        scan.scan_type || scan.kind || "—",
        { value: scan.target || "—", cls: "cell-mono" },
        { html: U.jobBadge(scan.status) },
        { html: U.verdictBadge(verdict.level) },
      ];
    });
    return U.table(["Scan", "Created", "Type", "Target", "Status", "Verdict"], rows);
  }

  function countList(counts) {
    var keys = Object.keys(counts || {});
    if (!keys.length) return "none yet";
    return keys.map(function (key) { return key.replace(/_/g, " ") + " " + counts[key]; }).join(" · ");
  }

  // Live prompt scans (POST /analysis/scan), kept apart from batch evaluation jobs. Every number
  // is aggregated from stored scan records; nothing is a static indicator.
  function renderLive(live) {
    if (!live) {
      return '<div class="card"><div class="card-head"><div class="card-title">Live Prompt Scans</div></div>' +
        U.emptyState("Live scan statistics are unavailable.") + "</div>";
    }
    return (
      '<div class="card"><div class="card-head"><div><div class="card-title">Live Prompt Scans</div>' +
      '<div class="card-sub">From the persisted scan history (bounded). Separate from the batch evaluation scans below.</div></div></div>' +
      '<div class="grid grid-4">' +
      U.statCard("Live scans", live.scans, "in history", "") +
      U.statCard("Quantum contributed", live.quantum_contributed, "scans with a quantum result in the score", live.quantum_contributed ? "success" : "") +
      U.statCard("Mode not honoured", live.mode_not_fulfilled, "requested mode could not run", live.mode_not_fulfilled ? "warning" : "") +
      U.statCard("No inference report", live.unrecorded, "older records", "") +
      "</div>" +
      U.keyValue([
        { label: "Executed mode", value: countList(live.executed_mode) },
        { label: "Requested mode", value: countList(live.requested_mode) },
        { label: "ML availability", value: countList(live.ml_status) },
        { label: "Quantum backend that ran", value: countList(live.quantum_backend_used) },
      ]) +
      "</div>"
    );
  }

  function detectionRate(summary) {
    var rate = summary.scans && summary.scans.avg_detection_rate;
    return rate == null ? "—" : U.fmtPct(rate);
  }

  QG.views.dashboard = {
    title: "Dashboard",
    group: "overview",
    render: async function (el) {
      el.innerHTML = U.loadingState("Loading dashboard…");
      try {
        var summaryPayload = await api.get(api.endpoints.analyticsSummary);
        var scansPayload = await api.get(api.endpoints.scans + "?limit=6");
        var summary = api.data(summaryPayload) || {};
        var scans = api.data(scansPayload) || [];

        var datasets = summary.datasets || {};
        var training = summary.training || {};
        var data = summary.data || {};
        var scansStats = summary.scans || {};
        var live = null;

        /* Service-health probes are database-independent and must always render:
         * they never break (or are held back by) the rest of the dashboard. */
        var health = null;
        var statusData = null;
        try {
          health = await api.get(api.endpoints.health);
        } catch (err) {
          /* health endpoint unavailable: the section renders explicit "Unavailable" states */
        }
        try {
          statusData = api.data(await api.get(api.endpoints.status));
        } catch (err) {
          /* system status unavailable: same */
        }
        try {
          live = (api.data(await api.get(api.endpoints.summary)) || {}).inference || null;
        } catch (ignored) {
          live = null;
        }

        el.innerHTML =
          '<div class="page-head">' +
          "<div>" +
          '<h2 class="page-title">Security Posture</h2>' +
          '<p class="page-sub">A live summary of the product workflow: secured datasets, trained detectors, hybrid security scans and cross-pipeline analytics — all derived from persisted artifacts.</p>' +
          "</div>" +
          '<button type="button" class="btn ghost" id="refreshDashboard">Refresh</button>' +
          "</div>" +

          '<div class="section-title">Service Health</div>' +
          renderHealthSection(health, statusData) +

          '<div class="card">' +
          '<div class="card-head"><div><div class="card-title">Quick Scan</div>' +
          '<div class="card-sub">Submit a prompt through the full analysis pipeline (default inference mode). Use the Scanner page to choose ML, QML, hybrid or the quantum backend.</div></div></div>' +
          '<form id="dashboardScanForm">' +
          '<div class="field">' +
          '<textarea id="dashboardScanInput" rows="3" maxlength="100000" placeholder="Paste a prompt to analyze…"></textarea>' +
          "</div>" +
          '<div class="row end"><button type="submit" class="btn primary" id="dashboardScanBtn">Analyze Prompt</button></div>' +
          "</form>" +
          "</div>" +

          '<div class="grid grid-4">' +
          U.statCard("Prepared Data", datasets.prepared != null ? datasets.prepared : "—", "of " + (datasets.catalog != null ? datasets.catalog : "—") + " catalogued", "success") +
          U.statCard("Trained Models", training.trained_models != null ? training.trained_models : "—", training.runs != null ? training.runs + " training run(s)" : "", "info") +
          U.statCard("Batch Evaluation Scans", scansStats.total != null ? scansStats.total : "—", (scansStats.scans_with_metrics != null ? scansStats.scans_with_metrics : "—") + " with metrics · separate from live prompt scans", "") +
          U.statCard("Avg Detection Rate", detectionRate(summary), "fusion recall, batch evaluation only", "") +
          "</div>" +

          renderLive(live) +

          '<div class="grid grid-2">' +
          '<div class="card"><div class="card-head"><div class="card-title">Live Scan Decisions</div>' +
          '<div class="card-sub">Decision distribution across all persisted live prompt scans (separate from batch evaluation scans below)</div></div>' +
          renderVerdictDistribution(summary) +
          "</div>" +
          '<div class="card"><div class="card-head"><div class="card-title">Prepared Data</div>' +
          '<div class="card-sub">Total samples staged by the dataset preparation pipeline</div></div>' +
          '<div class="grid grid-3" style="margin:0;">' +
          U.statCard("Samples", data.prepared_samples != null ? U.fmtNum(data.prepared_samples) : "—", "total prepared", "success") +
          U.statCard("Malicious", data.prepared_malicious != null ? U.fmtNum(data.prepared_malicious) : "—", "threat samples", "b") +
          U.statCard("Benign", data.prepared_benign != null ? U.fmtNum(data.prepared_benign) : "—", "benign samples", "") +
          "</div>" +
          "</div>" +
          "</div>" +

          '<div class="section-title">Recent Batch Evaluation Scans</div>' +
          '<div class="card" style="padding:0;box-shadow:none;border:none;background:transparent;">' +
          (scans && scans.length ? renderRecent(scans) : U.emptyState("No batch evaluation scans completed yet. Run a security scan from the Scans page to generate evaluation metrics.")) +
          "</div>" +

          '<div class="section-title">Batch Evaluation Activity (14 days)</div>' +
          '<div class="card"><div class="card-head"><div class="card-title">Batch Evaluation Scans per Day</div>' +
          '<div class="card-sub">Generated ' + U.fmtDateTime(summary.generated_at) + " — separate from live prompt scans</div></div>" +
          renderTimeline(summary.timeline) +
          "</div>";

        var scanForm = el.querySelector("#dashboardScanForm");
        var scanInput = el.querySelector("#dashboardScanInput");
        var scanBtn = el.querySelector("#dashboardScanBtn");
        if (scanForm && scanInput && scanBtn) {
          scanForm.addEventListener("submit", async function (event) {
            event.preventDefault();
            var prompt = scanInput.value.trim();
            if (!prompt) {
              U.toast("Enter a prompt to analyze.", "error");
              return;
            }
            scanBtn.disabled = true;
            try {
              var result = await api.post(api.endpoints.scan, { prompt: prompt });
              var item = api.data(result);
              U.toast("Analysis completed - " + item.decision);
              window.location.hash = "#/detection/" + encodeURIComponent(item.analysis_id);
            } catch (err) {
              U.toast(err.message || "Scan failed.", "error");
            } finally {
              scanBtn.disabled = false;
            }
          });
        }

        var refreshBtn = el.querySelector("#refreshDashboard");
        if (refreshBtn) {
          refreshBtn.addEventListener("click", function () {
            QG.views.dashboard.render(el);
          });
        }
      } catch (err) {
        el.innerHTML = U.errorState(err.message || "Could not load dashboard.");
        var retry = el.querySelector("#refreshDashboard");
        if (retry) {
          retry.addEventListener("click", function () {
            QG.views.dashboard.render(el);
          });
        }
      }
    },
  };
})();