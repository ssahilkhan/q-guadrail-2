/* Q-Guardian Console — Scanner view.
 * Prompt submission through POST /api/v1/analysis/scan and an inline
 * verdict, with a link through to the full detection record.
 */
(function () {
  "use strict";

  var QG = window.QG || (window.QG = {});
  QG.views = QG.views || {};
  var api = QG.api;
  var U = QG.ui;

  function providerInfo(findings) {
    var seen = {};
    var rows = [];
    (findings || []).forEach(function (finding) {
      if (!finding || !finding.metadata) return;
      var meta = finding.metadata;
      var perProvider = meta.per_provider_scores;
      if (!perProvider || typeof perProvider !== "object") return;
      Object.keys(perProvider).forEach(function (pid) {
        if (seen[pid]) return;
        seen[pid] = true;
        var weight = meta.provider_weights && meta.provider_weights[pid];
        rows.push({
          label: pid,
          value:
            "score " + Number(perProvider[pid]).toFixed(4) +
            (weight != null ? " · weight " + Number(weight).toFixed(4) : ""),
          mono: true,
        });
      });
    });
    return rows;
  }

  function renderMlPanel(item) {
    var payload = item.payload || {};
    var metadata = payload.metadata || {};
    var mlRan =
      metadata.ml_risk_score != null ||
      metadata.ml_anomaly_score != null ||
      (metadata.ml_predictions && Object.keys(metadata.ml_predictions).length > 0);
    if (!mlRan) {
      return (
        '<div class="card">' +
        '<div class="card-head"><div><div class="card-title">Runtime ML</div>' +
        '<div class="card-sub">Classical ML inference stage</div></div></div>' +
        '<div class="row"><span class="badge badge-low">ML UNAVAILABLE</span>' +
        '<span class="text-dim">No runtime ML models were active for this analysis; the decision is rule-based.</span></div>' +
        "</div>"
      );
    }
    var predictions = metadata.ml_predictions || {};
    var predKeys = Object.keys(predictions);
    var topPrediction = predKeys.length
      ? predKeys.reduce(function (best, key) {
          return predictions[key] > predictions[best] ? key : best;
        }, predKeys[0])
      : null;
    var rows = [
      { label: "ML Status", html: U.badge("Active", "success") },
      { label: "Risk Score", value: metadata.ml_risk_score != null ? Number(metadata.ml_risk_score).toFixed(4) : "—", mono: true },
      { label: "Anomaly Score", value: metadata.ml_anomaly_score != null ? Number(metadata.ml_anomaly_score).toFixed(4) : "—", mono: true },
      { label: "Top Prediction", value: topPrediction ? topPrediction + " (" + Number(predictions[topPrediction]).toFixed(4) + ")" : "—", mono: true },
      { label: "ML Findings", value: metadata.ml_findings_count != null ? metadata.ml_findings_count : 0 },
      { label: "Rule Findings", value: metadata.rule_findings_count != null ? metadata.rule_findings_count : 0 },
    ];
    var providerRows = providerInfo(payload.findings);
    if (providerRows.length) {
      rows.push({
        label: "Providers",
        html: U.table(["Provider", "Score / Weight"], providerRows.map(function (row) {
          return [{ value: row.label, cls: "cell-mono" }, { value: row.value, cls: "cell-mono" }];
        })),
      });
    }
    return (
      '<div class="card">' +
      '<div class="card-head"><div><div class="card-title">Runtime ML</div>' +
      '<div class="card-sub">HybridEvaluator fused ensemble (when loaded)</div></div></div>' +
      U.keyValue(rows) +
      "</div>"
    );
  }

  function renderResult(el, item) {
    var payload = item.payload || {};
    var findings = payload.findings || [];
    var body =
      item.finding_count + " finding" + (item.finding_count === 1 ? "" : "s") +
      " · risk " + Math.round(Number(item.risk_score || 0) * 100) + "% · " +
      (item.processing_time_ms == null ? "—" : item.processing_time_ms + " ms");
    var recommendations = {
      allowed: "No threats detected — the prompt is safe to allow.",
      warn: "Low-risk content detected — allow with monitoring.",
      review: "Suspicious content detected — route to human review.",
      block: "Threat detected — the prompt was blocked.",
    };
    var recommendation = payload.recommendation || recommendations[item.decision] || "";
    el.innerHTML =
      U.verdictBanner(item.decision, null, recommendation) +
      '<div class="card">' +
      '<div class="card-head"><div><div class="card-title">Result Summary</div>' +
      '<div class="card-sub">' + U.fmtDateTime(item.timestamp) + "</div></div>" +
      '<a class="btn primary" href="#/detection/' + encodeURIComponent(item.analysis_id) + '">Open Full Report</a>' +
      "</div>" +
      U.keyValue([
        { label: "Analysis ID", value: item.analysis_id, mono: true },
        { label: "Decision", html: U.decisionBadge(item.decision) },
        {
          label: "Risk Score",
          value:
            Math.round(Number(item.risk_score || 0) * 100) + "% (rule findings)" +
            (U.mlRiskNote((item.payload || {}).metadata) ? " · " + U.mlRiskNote((item.payload || {}).metadata) : ""),
        },
        { label: "Findings", value: item.finding_count },
        { label: "High / Critical", value: item.high_severity_count },
        { label: "Processing Time", value: item.processing_time_ms == null ? "—" : item.processing_time_ms + " ms" },
        { label: "Validation", html: U.statusBadge(item.is_valid ? "valid" : "invalid") },
        { label: "Body", value: String(body), mono: true },
      ]) +
      "</div>" +
      renderMlPanel(item) +
      '<div class="card"><div class="card-head"><div class="card-title">Findings</div>' +
      '<div class="card-sub">' + findings.length + " detected</div></div>" +
      (findings.length
        ? U.table(
            ["Rule", "Category", "Severity", "Confidence", "Description"],
            findings.map(function (finding) {
              return [
                { value: finding.rule_name || finding.rule_id || "—", cls: "cell-strong" },
                U.text(U.categoryLabel(finding.category)),
                { html: U.severityBadge(finding.severity) },
                { value: Math.round(Number(finding.confidence || 0) * 100) + "%", cls: "cell-mono" },
                finding.description,
              ];
            })
          )
        : U.emptyState("No findings — nothing triggered a detection rule.")) +
      "</div>";
  }

  QG.views.scanner = {
    title: "Scanner",
    group: "overview",
    render: async function (el) {
      el.innerHTML =
        '<div class="page-head">' +
        "<div>" +
        '<h2 class="page-title">Prompt Scanner</h2>' +
        '<p class="page-sub">Run any prompt through the Q-Guardian detection pipeline: normalization, validation, feature extraction, rule engine and optional classical ML inference.</p>' +
        "</div>" +
        "</div>" +

        '<div class="card">' +
        '<div class="card-head"><div><div class="card-title">Analyze a Prompt</div>' +
        '<div class="card-sub">Paste input text; Q-Guardian returns a security decision (allow / warn / review / block) with findings.</div></div></div>' +
        '<form id="scanForm">' +
        '<div class="field">' +
        '<label for="scanInput">Prompt text</label>' +
        '<textarea id="scanInput" rows="8" maxlength="100000" placeholder="Enter a prompt to analyze…"></textarea>' +
        "</div>" +
        '<div class="row end"><button type="submit" class="btn primary">Run Analysis</button></div>' +
        "</form>" +
        '<div id="scanError"></div>' +
        "</div>" +
        '<div id="scanResult"></div>';

      var form = el.querySelector("#scanForm");
      var input = el.querySelector("#scanInput");
      var result = el.querySelector("#scanResult");
      var errorBox = el.querySelector("#scanError");

      form.addEventListener("submit", async function (event) {
        event.preventDefault();
        var prompt = input.value.trim();
        errorBox.innerHTML = "";
        result.innerHTML = "";
        if (!prompt) {
          errorBox.innerHTML = U.errorState("Enter a prompt to analyze.");
          return;
        }
        result.innerHTML = U.loadingState("Running the detection pipeline…");
        try {
          var payload = await api.post(api.endpoints.scan, { prompt: prompt });
          var item = api.data(payload);
          renderResult(result, item);
        } catch (err) {
          result.innerHTML = "";
          errorBox.innerHTML = U.errorState(err.message || "Scan failed.");
        }
      });
    },
  };
})();
