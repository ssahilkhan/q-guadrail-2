/* Q-Guardian Console — Detection view (history list + full report).
 * Reads the bounded scan history through GET /api/v1/analysis and
 * individual records through GET /api/v1/analysis/{id}.
 */
(function () {
  "use strict";

  var QG = window.QG || (window.QG = {});
  QG.views = QG.views || {};
  var api = QG.api;
  var U = QG.ui;

  var FILTERS = [
    { key: "all", label: "All" },
    { key: "block", label: "Blocked" },
    { key: "review", label: "Review" },
    { key: "warn", label: "Warning" },
    { key: "allow", label: "Allowed" },
  ];

  var CLASSIFICATION_BADGES = {
    low: "low",
    medium: "medium",
    high: "high",
    critical: "critical",
  };

  function classificationBadge(value) {
    var key = String(value || "").toLowerCase();
    var cls = CLASSIFICATION_BADGES[key] || "neutral";
    return '<span class="badge badge-' + cls + '">' + U.text(key.toUpperCase()) + "</span>";
  }

  var FEATURE_LABELS = {
    length: "Length (chars)",
    word_count: "Word count",
    line_count: "Line count",
    token_estimate: "Token estimate",
    special_char_count: "Special characters",
    code_block_count: "Code blocks",
    url_count: "URLs",
    markdown_usage: "Markdown syntax",
    repeated_patterns: "Repeated patterns",
    entropy: "Entropy",
    suspicious_keywords: "Suspicious keywords",
    has_unicode_escaped: "Unicode escapes",
    has_html_tags: "HTML tags",
    uppercase_ratio: "Uppercase ratio",
    digit_ratio: "Digit ratio",
  };

  function listView(el, filter) {
    var pageSize = 20;

    function renderLoading() {
      el.innerHTML = U.loadingState("Loading scan history…");
    }

    async function load() {
      renderLoading();
      try {
        var payload = await api.get(
          api.endpoints.analysis + "?limit=" + pageSize
        );
        var envelope = api.envelope(payload);
        var items = envelope.items;
        if (filter !== "all") {
          items = items.filter(function (item) {
            return String(item.decision).toLowerCase() === filter;
          });
        }
        var rows = items.map(function (item) {
          var riskPct = item.risk_percentage != null ? item.risk_percentage : Math.round(Number(item.risk_score || 0) * 100);
          var riskCls = item.risk_classification || "LOW";
          return [
            {
              html:
                '<a class="row-link" href="#/detection/' + encodeURIComponent(item.analysis_id) + '">' +
                U.text(item.analysis_id.slice(0, 8)) +
                "</a>",
              title: item.analysis_id,
            },
            U.fmtDateTime(item.timestamp),
            { html: U.decisionBadge(item.decision) },
            { html: riskPct + "% " + classificationBadge(riskCls), cls: "cell-mono" },
            { html: QG.inference.availabilityBadge(item.ml_status) },
            modeCell(item),
            QG.inference.providersSummary(item),
            QG.inference.backendSummary(item),
            item.finding_count,
            item.high_severity_count,
            item.processing_time_ms == null ? "—" : item.processing_time_ms + " ms",
          ];
        });
        var chips = FILTERS.map(function (f) {
          return (
            '<button type="button" class="chip' +
            (f.key === filter ? " active" : "") +
            '" data-filter="' + f.key + '">' + U.text(f.label) + "</button>"
          );
        }).join("");

        el.innerHTML =
          '<div class="page-head">' +
          "<div>" +
          '<h2 class="page-title">Detection</h2>' +
          '<p class="page-sub">Live prompt scan history (batch and training evaluations are under Security Scans). Every prompt scanned through this console is retained here — shared across all authenticated operators and bounded to the last 200 records. Each entry links to a full report with findings, features and the pipeline decision.</p>' +
          "</div>" +
          "</div>" +
          '<div class="toolbar"><div class="chips">' + chips + "</div>" +
          '<button type="button" class="btn ghost" id="refreshDetection">Refresh</button>' +
          "</div>" +
          U.table(
            ["Analysis", "Timestamp", "Decision", "Risk Score", "ML", "Mode run", "Providers", "Quantum backend", "Findings", "High / Critical", "Time"],
            rows
          ) +
          '<div class="pagination"><span>Shared history persisted in MongoDB and bounded to the last 200 scans.</span></div>';

        el.querySelectorAll(".chip").forEach(function (chip) {
          chip.addEventListener("click", function () {
            window.location.hash = "#/detection?decision=" + chip.dataset.filter;
          });
        });
        var refresh = el.querySelector("#refreshDetection");
        if (refresh) refresh.addEventListener("click", load);
      } catch (err) {
        el.innerHTML =
          '<div class="page-head"><div><h2 class="page-title">Detection</h2></div></div>' +
          U.sectionError(U.classifyError(err), "detection", "Could not load scan history");
        wireRetry(el, load);
      }
    }

    return load();
  }

  /* A retryable failure (network, 5xx, 429) shows a Retry button; run `again` when it is used. */
  function wireRetry(el, again) {
    el.querySelectorAll("[data-retry]").forEach(function (button) {
      button.addEventListener("click", function () {
        again();
      });
    });
  }

  function featureRows(features) {
    var items = [];
    Object.keys(FEATURE_LABELS).forEach(function (key) {
      if (features[key] === undefined) return;
      items.push({
        label: FEATURE_LABELS[key],
        value: formatFeature(key, features[key]),
        mono: typeof features[key] === "number",
      });
    });
    var extras = features.metadata || {};
    Object.keys(extras).forEach(function (key) {
      items.push({
        label: key.replace(/_/g, " "),
        value: JSON.stringify(extras[key]),
        mono: true,
      });
    });
    return items;
  }

  function formatFeature(key, value) {
    if (typeof value === "boolean") return value ? "Yes" : "No";
    if (typeof value === "number" && key === "entropy") return value.toFixed(2);
    if (typeof value === "number" && /ratio/.test(key)) return (value * 100).toFixed(1) + "%";
    if (Array.isArray(value)) return value.length ? value.join(", ") : "None";
    if (value === null || value === undefined) return "—";
    return value;
  }

  // Executed mode from the stored inference report; a record without one says so instead of
  // being guessed. A request that could not be honoured is shown next to what actually ran.
  function modeCell(item) {
    var inference = item.inference;
    if (!inference || !inference.mode) return { value: "not recorded", cls: "text-dim" };
    var mode = inference.mode;
    var ran = mode.executed ? String(mode.executed).toUpperCase() : "none";
    if (mode.fulfilled || mode.requested === "auto") return ran;
    return ran + " (asked " + String(mode.requested).toUpperCase() + ")";
  }

  function findingsTable(findings) {
    if (!findings || !findings.length) {
      return U.emptyState("No findings — nothing triggered a detection rule.");
    }
    var rows = findings.map(function (finding) {
      return [
        { value: finding.rule_name || finding.rule_id || "—", cls: "cell-strong" },
        U.text(U.categoryLabel(finding.category)),
        { html: U.severityBadge(finding.severity) },
        { value: Math.round(Number(finding.confidence || 0) * 100) + "%", cls: "cell-mono" },
        finding.description,
      ];
    });
    return U.table(
      ["Rule", "Category", "Severity", "Confidence", "Description"],
      rows
    );
  }

  function detailView(el, analysisId) {
    el.innerHTML = U.loadingState("Loading detection report…");
    return api
      .get(api.endpoints.analysis + "/" + encodeURIComponent(analysisId))
      .then(function (payload) {
        var item = api.data(payload);
        if (!item) throw new Error("Analysis record not found.");
        var full = item.payload || {};
        var features = full.features || {};
        var findings = full.findings || [];
        var metadata = full.metadata || {};
        var metaItems = Object.keys(metadata).map(function (key) {
          var value = metadata[key];
          return {
            label: key.replace(/_/g, " "),
            value: typeof value === "string" ? value : JSON.stringify(value),
            mono: true,
          };
        });
        var recommendation = full.recommendation || "See decision above.";

        // New enhanced fields
        var riskPercentage = item.risk_percentage != null ? item.risk_percentage : Math.round(Number(item.risk_score || 0) * 100);
        var riskClassification = item.risk_classification || "LOW";
        var thresholdInfo = item.threshold_info || {};
        var thresholdExceeded = item.threshold_exceeded || false;
        var detectedKeywords = item.detected_keywords || [];
        var detectedThreats = item.detected_threats || [];
        var policyDecision = item.policy_decision || "ALLOW";
        var policyReason = item.policy_reason || "";
        var allowed = item.allowed !== false;

        el.innerHTML =
          '<div class="page-head">' +
          "<div>" +
          '<h2 class="page-title">Detection Report</h2>' +
          '<p class="page-sub">' + U.text(item.analysis_id) + "</p>" +
          "</div>" +
          '<a class="btn ghost" href="#/detection">Back to Detection</a>' +
          "</div>" +
          U.verdictBanner(item.decision, null, recommendation) +

          '<div class="grid grid-2">' +
          '<div class="card"><div class="card-head"><div class="card-title">Analysis</div></div>' +
          U.keyValue([
            { label: "Analysis ID", value: item.analysis_id, mono: true },
            { label: "Timestamp", value: U.fmtDateTime(item.timestamp) },
            { label: "Decision", html: U.decisionBadge(item.decision) },
            { label: "Validation", html: U.statusBadge(full.validation_status || (item.is_valid ? "valid" : "invalid")) },
            { label: "Processing Time", value: item.processing_time_ms == null ? "—" : item.processing_time_ms + " ms" },
            { label: "Findings", value: item.finding_count },
            { label: "High / Critical", value: item.high_severity_count },
          ]) +
          "</div>" +
          '<div class="card"><div class="card-head"><div class="card-title">Risk Assessment</div></div>' +
          U.riskBar(item.risk_score) +
          '<div class="section-title">Risk Classification</div>' +
          U.keyValue([
            { label: "Risk Score", value: riskPercentage + "%", mono: true },
            { label: "Classification", html: classificationBadge(riskClassification) },
            { label: "Threshold", value: (thresholdInfo.threshold_percentage || 70) + "%", mono: true },
            { label: "Threshold Exceeded", value: thresholdExceeded ? "YES" : "NO", mono: true },
          ]) +
          (U.mlRiskNote(metadata)
            ? '<div class="text-dim">Decision risk, derived from findings. ' + U.text(U.mlRiskNote(metadata)) + "</div>"
            : "") +
          '<div class="section-title">Metadata</div>' +
          (metaItems.length
            ? U.keyValue(metaItems)
            : U.emptyState("No pipeline metadata recorded.")) +
          "</div>" +
          "</div>" +

          QG.inference.render(item) +

          '<div class="card"><div class="card-head"><div class="card-title">Policy Engine Decision</div></div>' +
          U.keyValue([
            { label: "Decision", html: U.decisionBadge(policyDecision) },
            { label: "Allowed", value: allowed ? "Yes" : "No" },
            { label: "Reason", value: policyReason || "No specific policy reason recorded" },
          ]) +
          "</div>" +

          '<div class="card"><div class="card-head"><div class="card-title">Detected Threats / Malicious Keywords</div></div>' +
          (detectedKeywords.length > 0
            ? U.keyValue([
                { label: "Detected Keywords", value: detectedKeywords.join(", "), mono: false },
              ]) +
              (detectedThreats.length > 0
                ? '<div class="section-title">Threat Details</div>' +
                  U.table(
                    ["Rule", "Category", "Severity", "Confidence", "Matched Text"],
                    detectedThreats.map(function (t) {
                      return [
                        { value: t.rule_name || t.rule_id || "—", cls: "cell-strong" },
                        U.text(U.categoryLabel(t.category)),
                        { html: U.severityBadge(t.severity) },
                        { value: Math.round(Number(t.confidence || 0) * 100) + "%", cls: "cell-mono" },
                        U.text(t.matched_text || "—"),
                      ];
                    })
                  )
                : ""
              )
            : U.emptyState("No malicious keywords detected.")) +
          "</div>" +

          '<div class="card"><div class="card-head"><div class="card-title">Findings</div>' +
          '<div class="card-sub">' + findings.length + " detected</div></div>" +
          findingsTable(findings) +
          "</div>" +

          '<div class="card"><div class="card-head"><div class="card-title">Extracted Features</div></div>' +
          U.keyValue(featureRows(features)) +
          "</div>" +

          '<div class="grid grid-2">' +
          '<div class="card"><div class="card-head"><div class="card-title">Original Prompt</div></div>' +
          '<pre class="code-block">' + U.esc(full.original_prompt || "—") + "</pre>" +
          "</div>" +
          '<div class="card"><div class="card-head"><div class="card-title">Normalized Prompt</div></div>' +
          '<pre class="code-block">' + U.esc(full.normalized_prompt || "—") + "</pre>" +
          "</div>" +
          "</div>";
      })
      .catch(function (err) {
        el.innerHTML =
          '<div class="page-head"><div><h2 class="page-title">Detection Report</h2></div>' +
          '<a class="btn ghost" href="#/detection">Back to Detection</a></div>' +
          U.sectionError(U.classifyError(err), "detection-report", "Could not load the detection report");
        wireRetry(el, function () {
          detailView(el, analysisId);
        });
      });
  }

  QG.views.detection = {
    title: "Detection",
    group: "analysis",
    render: function (el, params) {
      if (params && params.id) {
        return detailView(el, params.id);
      }
      var filter = params && params.decision ? params.decision : "all";
      if (FILTERS.every(function (f) { return f.key !== filter; })) {
        filter = "all";
      }
      return listView(el, filter);
    },
    crumb: function (params) {
      return params && params.id ? params.id.slice(0, 8) : null;
    },
  };
})();
