/* Q-Guardian Console — Scanner view.
 * Prompt submission through POST /api/v1/analysis/scan with an explicit inference mode
 * (auto / ML / QML / HYD) and an inline result. Everything below the verdict comes from the
 * canonical inference report in the response (see views/inference_panels.js): requested vs
 * executed mode, availability, per-provider participation, fusion and quantum status.
 */
(function () {
  "use strict";

  var QG = window.QG || (window.QG = {});
  QG.views = QG.views || {};
  var api = QG.api;
  var U = QG.ui;

  function renderResult(el, item) {
    var payload = item.payload || {};
    var findings = payload.findings || [];
    var recommendations = {
      allowed: "No threats detected — the prompt is safe to allow.",
      warn: "Low-risk content detected — allow with monitoring.",
      review: "Suspicious content detected — route to human review.",
      block: "Threat detected — the prompt was blocked.",
    };
    var recommendation = payload.recommendation || recommendations[item.decision] || "";
    var mlNote = U.mlRiskNote(payload.metadata);
    el.innerHTML =
      U.verdictBanner(item.decision, null, recommendation) +
      '<div class="card">' +
      '<div class="card-head"><div><div class="card-title">Result Summary</div>' +
      '<div class="card-sub">' + U.fmtDateTime(item.timestamp) + "</div></div>" +
      '<a class="btn primary" href="#/detection/' + encodeURIComponent(item.analysis_id) + '">Open Full Report</a>' +
      "</div>" +
      U.keyValue([
        { label: "Analysis ID", value: item.analysis_id, mono: true },
        {
          label: "Decision risk",
          value:
            Math.round(Number(item.risk_score || 0) * 100) + "% (from findings)" +
            (mlNote ? " · " + mlNote : ""),
        },
        { label: "Findings", value: item.finding_count },
        { label: "High / Critical", value: item.high_severity_count },
        { label: "Processing Time", value: item.processing_time_ms == null ? "—" : item.processing_time_ms + " ms" },
        { label: "Validation", html: U.statusBadge(item.is_valid ? "valid" : "invalid") },
      ]) +
      "</div>" +
      QG.inference.render(item) +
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
        '<p class="page-sub">Run any prompt through the Q-Guardian detection pipeline: normalization, validation, feature extraction, rule engine and ML / QML / hybrid inference. The result shows which mode actually ran and which providers took part.</p>' +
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
        QG.inference.modeSelect() +
        '<div id="scanBackendSlot">' + QG.inference.backendSelect(null) + "</div>" +
        '<div class="row end"><button type="submit" class="btn primary">Run Analysis</button></div>' +
        "</form>" +
        '<div id="scanError"></div>' +
        "</div>" +
        '<div id="scanResult"></div>';

      var form = el.querySelector("#scanForm");
      var input = el.querySelector("#scanInput");
      var modeSelect = el.querySelector("#scanMode");
      var result = el.querySelector("#scanResult");
      var errorBox = el.querySelector("#scanError");
      var backendSlot = el.querySelector("#scanBackendSlot");

      // Mark backends whose SDK is missing (capability only; what ran is on each scan).
      api.get(api.endpoints.models).then(function (payload) {
        var caps = ((api.data(payload) || {}).quantum || {}).scan_backends;
        if (caps && backendSlot) backendSlot.innerHTML = QG.inference.backendSelect(caps);
      }).catch(function () { /* keep the plain selector */ });

      function syncBackend() {
        var select = el.querySelector("#scanBackend");
        if (select) select.disabled = modeSelect && modeSelect.value === "ml";
      }
      if (modeSelect) modeSelect.addEventListener("change", syncBackend);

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
          var body = { prompt: prompt };
          if (modeSelect && modeSelect.value && modeSelect.value !== "auto") body.mode = modeSelect.value;
          var backendEl = el.querySelector("#scanBackend");
          if (backendEl && !backendEl.disabled && backendEl.value && backendEl.value !== "auto") {
            body.quantum_backend = backendEl.value;
          }
          var payload = await api.post(api.endpoints.scan, body);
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
