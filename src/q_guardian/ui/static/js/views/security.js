/* Q-Guardian Console - Security Dashboard view (Phase 5).
 * Aggregates the Phase 5 backend security snapshot plus live pipeline state.
 * Every figure rendered here comes from a real backend response; nothing is
 * hardcoded or fabricated.
 */
(function () {
  "use strict";

  var QG = window.QG || (window.QG = {});
  QG.views = QG.views || {};
  var api = QG.api;
  var U = QG.ui;

  // The backend nests the ML flags under posture.ml ({enabled, xgboost_available, ...}).
  // Only a real boolean is reported as a state; a missing, null or non-boolean value is
  // "unknown", never presented as success (or as a confirmed "off").
  function flagText(value, onText, offText) {
    if (value === true) return onText;
    if (value === false) return offText;
    return "unknown";
  }

  function postureItems(posture) {
    var ml = posture || {};
    var mlFlags = ml.ml && typeof ml.ml === "object" ? ml.ml : {};
    return [
      { label: "Environment", value: String(ml.environment == null ? "unknown" : ml.environment) },
      { label: "Version", value: String(ml.version == null ? "unknown" : ml.version), mono: true },
      { label: "Debug Mode", value: ml.debug ? "enabled" : "disabled" },
      {
        label: "Secret Key Configured",
        value: ml.secret_key_configured ? "configured" : "not configured",
      },
      { label: "JWT Algorithm", value: String(ml.jwt_algorithm || "unknown"), mono: true },
      {
        label: "JWT Expiry",
        value: ml.jwt_expiration_minutes == null ? "unknown" : String(ml.jwt_expiration_minutes) + " min",
        mono: true,
      },
      { label: "Database Configured", value: ml.database_configured ? "configured" : "not configured" },
      { label: "Database", value: String(ml.database || "unknown"), mono: true },
      { label: "Database URL", value: String(ml.database_url_redacted || "unknown"), mono: true },
      { label: "ML Enabled", value: flagText(mlFlags.enabled, "enabled", "disabled") },
      { label: "XGBoost Available", value: flagText(mlFlags.xgboost_available, "available", "unavailable") },
    ];
  }

  function decisionBars(decisions) {
    var entries = [
      { key: "allow", label: "Allowed" },
      { key: "warn", label: "Warning" },
      { key: "review", label: "Review" },
      { key: "block", label: "Blocked" },
      { key: "unknown", label: "Unknown" },
    ];
    var total = entries.reduce(function (sum, entry) {
      return sum + Number((decisions || {})[entry.key] || 0);
    }, 0);
    return entries
      .map(function (entry) {
        var count = Number((decisions || {})[entry.key] || 0);
        var meta = U.decisionMeta(entry.key);
        var pct = total ? Math.round((count / total) * 100) : 0;
        return (
          '<div class="dist-row">' +
          '<span class="dist-label">' + U.text(entry.label) + "</span>" +
          '<div class="dist-track"><div class="dist-fill ' + meta.cls + '" style="width:' + pct + '%"></div></div>' +
          '<span class="dist-value">' + U.fmtNum(count) + "</span>" +
          "</div>"
        );
      })
      .join("");
  }

  function riskBars(distribution) {
    var verdicts = (distribution || {}).verdicts || {};
    var rows = [
      { label: "Low Risk", count: Number(verdicts.low_risk || 0), cls: "success" },
      { label: "Review", count: Number(verdicts.review || 0), cls: "review" },
      { label: "High Risk", count: Number(verdicts.high_risk || 0), cls: "block" },
      { label: "Unknown", count: Number(verdicts.unknown || 0), cls: "neutral" },
    ];
    var total = rows.reduce(function (sum, row) { return sum + row.count; }, 0);
    var bars = rows
      .map(function (row) {
        var pct = total ? Math.round((row.count / total) * 100) : 0;
        return (
          '<div class="dist-row">' +
          '<span class="dist-label">' + U.text(row.label) + "</span>" +
          '<div class="dist-track"><div class="dist-fill ' + row.cls + '" style="width:' + pct + '%"></div></div>' +
          '<span class="dist-value">' + U.fmtNum(row.count) + "</span>" +
          "</div>"
        );
      })
      .join("");
    return bars;
  }

  function renderEvents(events) {
    if (!events || !events.length) {
      return U.emptyState("No security events recorded yet.");
    }
    var rows = events.map(function (event) {
      return [
        { value: String(event.analysis_id || ""), cls: "cell-mono" },
        U.fmtDateTime(event.timestamp),
        { html: U.decisionBadge(String(event.decision || "unknown")) },
        { value: U.fmtNum(event.finding_count), cls: "cell-mono" },
        { value: U.fmtNum(event.critical_high_findings), cls: "cell-mono" },
      ];
    });
    return U.table(["Analysis", "Timestamp", "Decision", "Findings", "Critical / High"], rows);
  }
  function timelineBars(days) {
    if (!days || !days.length) return U.emptyState("No scan activity recorded in the selected window.");
    var max = 0;
    days.forEach(function (day) { if (Number(day.scans) > max) max = Number(day.scans); });
    var bars = days.map(function (day) {
      var pct = max ? Math.round((Number(day.scans) / max) * 100) : 0;
      var label = day.date ? String(day.date) : "";
      return (
        '<div class="dist-row" title="' + U.esc(label) + ' - ' + U.fmtNum(day.scans) + ' scan(s)">' +
        '<span class="dist-label">' + U.text(label) + "</span>" +
        '<div class="dist-track"><div class="dist-fill info" style="width:' + pct + '%"></div></div>' +
        '<span class="dist-value">' + U.fmtNum(day.scans) + "</span>" +
        "</div>"
      );
    }).join("");
    return '<div class="distribution">' + bars + "</div>";
  }

  function recentScansTable(scans) {
    if (!scans || !scans.length) {
      return U.emptyState("No security scans recorded yet. Run a scan from the Security Scans view.");
    }
    var rows = scans.map(function (scan) {
      var verdict = scan.verdict || {};
      return [
        {
          html: '<a class="row-link" href="#/scans/' + encodeURIComponent(String(scan.scan_id || "")) + '">' + U.text(String(scan.scan_id || "")) + "</a>",
          title: String(scan.scan_id || ""),
        },
        U.fmtDateTime(scan.created_at),
        String(scan.scan_type || scan.kind || "scan"),
        { value: String(scan.target || "unknown"), cls: "cell-mono" },
        { html: U.jobBadge(scan.status) },
        { html: U.verdictBadge(verdict.level) },
      ];
    });
    return U.table(["Scan", "Created", "Type", "Target", "Status", "Verdict"], rows);
  }

  function componentsTable(components) {
    if (!components || !components.length) {
      return U.emptyState("No pipeline components reported.");
    }
    var rows = components.map(function (component) {
      return [
        { value: String(component.name || component.id || ""), cls: "cell-strong" },
        { html: U.statusBadge(component.status) },
        { value: String(component.detail || "") },
      ];
    });
    return U.table(["Stage", "Status", "Details"], rows);
  }

  QG.views.security = {
    title: "Security",
    group: "overview",
    crumb: null,
    postureItems: postureItems,
    render: async function (el) {
      el.innerHTML = U.loadingState("Loading security dashboard...");
      try {
        var payload = await api.get(api.endpoints.securityDashboard);
        var data = api.data(payload) || {};
        var posture = data.posture || {};
        var threats = data.threats || {};
        var decisions = threats.decisions || {};
        var riskDistribution = data.risk_distribution || {};
        var detection = data.detection || {};
        var trends = data.trends || {};
        var components = (data.system_health && data.system_health.components) || [];
        var recentScans = data.recent_scans || [];
        var findingTotals = threats.findings || {};
        var findingTotal = Number(findingTotals.total || 0);
        var findingsBySeverity = findingTotals.by_severity || {};

        var threatsHtml =
          '<div class="grid grid-4">' +
          U.statCard("Threat Scans Considered", U.fmtNum(threats.scans_considered), "persisted analysis history window", "") +
          U.statCard("Critical / High Findings", U.fmtNum(threats.critical_high_findings), "findings at critical or above", threats.critical_high_findings > 0 ? "block" : "success") +
          U.statCard("Findings Total", U.fmtNum(threats.findings ? threats.findings.total : 0), "across considered scans", "") +
          U.statCard("Blocked Decisions", U.fmtNum(decisions.block), "security decisions blocked", decisions.block > 0 ? "block" : "success") +
          "</div>";

        var postureHtml = U.keyValue(postureItems(posture));

        el.innerHTML =
          '<div class="page-head">' +
          "<div>" +
          '<h2 class="page-title">Security Dashboard</h2>' +
          '<p class="page-sub">Overall security posture, threat posture and operational health aggregated from live backend sources.</p>' +
          "</div>" +
          '<button type="button" class="btn ghost" id="refreshSecurity">Refresh</button>' +
          "</div>" +

          threatsHtml +

          '<div class="grid grid-2">' +
          '<div class="card"><div class="card-head"><div class="card-title">Security Posture</div></div>' +
          '<div class="card-sub">Configuration and deployment posture</div>' +
          postureHtml +
          "</div>" +
          '<div class="card"><div class="card-head"><div class="card-title">Threat Decisions</div></div>' +
          '<div class="card-sub">Decision distribution across the considered threat history</div>' +
          '<div class="distribution">' + decisionBars(decisions) + "</div>" +
          '<div class="section-title">Findings by Severity</div>' +
          '<div class="distribution">' +
          Object.keys(findingsBySeverity).map(function (severity) {
            var meta = U.severityMeta(severity);
            var count = Number(findingsBySeverity[severity] || 0);
            var pct = findingTotal > 0 ? Math.round((count / findingTotal) * 100) : 0;
            return (
              '<div class="dist-row">' +
              '<span class="dist-label">' + U.text(meta.label) + "</span>" +
              '<div class="dist-track"><div class="dist-fill ' + meta.cls + '" style="width:' + pct + '%"></div></div>' +
              '<span class="dist-value">' + U.fmtNum(count) + "</span>" +
              "</div>"
            );
          }).join("") +
          "</div>" +
          "</div>" +
          "</div>" +

          '<div class="grid grid-2">' +
          '<div class="card"><div class="card-head"><div class="card-title">Risk Distribution</div></div>' +
          '<div class="card-sub">Scan verdicts across persisted security scans</div>' +
          '<div class="distribution">' + riskBars(riskDistribution) + "</div>" +
          "</div>" +
          '<div class="card"><div class="card-head"><div class="card-title">Detection Statistics</div></div>' +
          '<div class="card-sub">Measured fusion detection performance <span class="muted">(from bounded analysis history, separate from dashboard live-scan total)</span></div>' +
          '<div class="grid grid-2" style="margin:0;">' +
          U.statCard("Scans", U.fmtNum(detection.scans_total), detection.scans_total > 0 ? (U.fmtNum(detection.scans_with_metrics) + " with metrics") : "no batch evaluation scans run yet", "") +
          U.statCard("Avg Detection Rate", detection.avg_detection_rate == null ? (detection.scans_total === 0 ? "no batch evaluations run yet" : "no metrics available") : U.fmtPct(detection.avg_detection_rate), "fusion recall", "") +
          U.statCard("Trained Models", U.fmtNum(detection.trained_models), U.fmtNum(detection.training_runs) + " training run(s)", "") +
          "</div>" +
          "</div>" +
          "</div>" +
          "</div>" +

          '<div class="section-title">Recent Security Scans</div>' +
          '<div class="card" style="padding:0;box-shadow:none;border:none;background:transparent;">' +
          recentScansTable(recentScans) +
          "</div>" +

          '<div class="section-title">Recent Security Events</div>' +
          '<div class="card"><div class="card-head"><div class="card-title">Recent Security Events</div></div>' +
          '<div class="card-sub">Security decisions and findings recorded across the considered threat history</div>' +
          renderEvents(data.recent_security_events) +
          "</div>" +

          '<div class="grid grid-2">' +
          '<div class="card"><div class="card-head"><div class="card-title">Scan Activity</div></div>' +
          '<div class="card-sub">Scans per day</div>' +
          '<div class="card-sub">Generated ' + U.fmtDateTime(trends.generated_at) + "</div>" +
          timelineBars(trends.days) +
          "</div>" +
          '<div class="card"><div class="card-head"><div class="card-title">System Health</div></div>' +
          '<div class="card-sub">Live pipeline component status</div>' +
          componentsTable(components) +
          "</div>" +
          "</div>";

        var refreshBtn = el.querySelector("#refreshSecurity");
        if (refreshBtn) {
          refreshBtn.addEventListener("click", function () {
            QG.views.security.render(el);
          });
        }
      } catch (err) {
        el.innerHTML =
          '<div class="page-head">' +
          "<div><h2 class=\"page-title\">Security Dashboard</h2></div>" +
          '<button type="button" class="btn ghost" id="refreshSecurity">Retry</button>' +
          "</div>" +
          U.errorState(err && err.message ? err.message : "Could not load the security dashboard.");
        var retryBtn = el.querySelector("#refreshSecurity");
        if (retryBtn) {
          retryBtn.addEventListener("click", function () {
            QG.views.security.render(el);
          });
        }
      }
    },
  };
})()
