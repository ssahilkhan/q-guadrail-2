/* Q-Guardian Console — Quantum view.
 * Quantum status from /console/models and live participation from /console/summary.
 * Five facts that are reported separately because each can be true without the next:
 *   backend capability  ->  quantum-trained artifact  ->  provider initialised in a loaded model
 *   ->  provider executed in a scan  ->  its result contributed to a decision.
 * Nothing here claims quantum execution: execution is counted from stored scan records only.
 */
(function () {
  "use strict";

  var QG = window.QG || (window.QG = {});
  QG.views = QG.views || {};
  var api = QG.api;
  var U = QG.ui;

  function yes(value) {
    return value ? "yes" : "no";
  }

  QG.views.quantum = {
    title: "Quantum",
    group: "analysis",
    render: async function (el) {
      el.innerHTML = U.loadingState("Loading quantum status…");
      try {
        var payload = await api.get(api.endpoints.models);
        var status = api.data(payload) || {};
        var quantum = status.quantum || {};
        var backends = quantum.backends || [];
        var strategies = quantum.fusion_strategies || [];
        var installed = backends.filter(function (b) { return b.installed; }).length;
        var capability = quantum.capability || {};
        var trainedWith = quantum.artifact_trained_with_quantum || [];
        var modelStatus = quantum.model_status || [];

        var participation = null;
        try {
          participation = (api.data(await api.get(api.endpoints.summary)) || {}).inference || null;
        } catch (ignored) {
          participation = null;
        }

        var rows = backends.map(function (backend) {
          return [
            { value: backend.name, cls: "cell-strong" },
            backend.requires || "none",
            { html: U.statusBadge(backend.installed ? "installed" : "not_installed") },
            backend.description || "—",
          ];
        });

        var fusion = quantum.fusion || null;
        var fusionRows = ((fusion && fusion.strategies) || []).map(function (s) {
          var cls = s.status === "implemented" ? "success" : s.status === "interface_only" ? "neutral" : "block";
          var label = s.status === "interface_only" ? "interface only (not executable)" : s.status;
          return [
            { value: s.label || s.id, cls: "cell-strong" },
            { value: s.id, cls: "cell-mono" },
            { html: U.badge(label, cls) },
            s.used_by_scans ? "yes — live scans use this" : "no",
            s.reason || s.description || "—",
          ];
        });
        var implementedCount = fusion
          ? (fusion.strategies || []).filter(function (s) { return s.status === "implemented"; }).length
          : strategies.length;
        var fusionCard = fusion
          ? (fusionRows.length
              ? U.table(["Strategy", "Id", "Status", "Used by scans", "Notes"], fusionRows)
              : U.emptyState("No fusion strategies reported."))
          : U.emptyState("Strategy status was not reported by the server.");
        var fusionNote = fusion && fusion.note ? '<p class="card-sub" id="fusionNote">' + U.text(fusion.note) + "</p>" : "";

        var scanBackends = quantum.scan_backends || [];
        var used = (participation && participation.quantum_backend_used) || {};
        var backendRows = scanBackends.map(function (b) {
          return [
            { value: b.id, cls: "cell-strong cell-mono" },
            b.label,
            { html: QG.inference.availabilityBadge(b.available ? "available" : "unavailable") },
            b.available ? "ready" : (b.reason || "not available"),
            b.is_hardware ? "hardware" : "simulator",
            { value: used[b.id] || 0, cls: "cell-mono" },
          ];
        });
        var liveCount = participation ? participation.quantum_contributed : null;
        var liveRows = participation
          ? [
              { label: "Scope", value: "live prompt scans only (training and cross-validation jobs are separate)" },
              { label: "Scans counted", value: participation.scans },
              { label: "Scans where quantum contributed", value: liveCount > 0 ? liveCount : liveCount + " (no quantum provider in loaded model)" },
              { label: "Scans missing inference metadata", value: participation.unrecorded === 0 ? "none (all scans have inference records)" : participation.unrecorded + " legacy scans" },
              { label: "Requested mode could not run", value: participation.mode_not_fulfilled === 0 ? "none (all requested modes fulfilled)" : participation.mode_not_fulfilled },
              { label: "Backend refused (unavailable)", value: participation.quantum_backend_refused },
            ]
          : [{ label: "Live participation", value: "unavailable" }];

        el.innerHTML =
          '<div class="page-head">' +
          "<div>" +
          '<h2 class="page-title">Quantum</h2>' +
          '<p class="page-sub">Backend capability, model artifact, provider and real participation are shown separately. A capable backend or a quantum-trained file does not mean quantum ran.</p>' +
          "</div>" +
          "</div>" +

          '<div class="card"><div class="card-head"><div><div class="card-title">Quantum chain</div>' +
          '<div class="card-sub">Each step can be true while the next is false</div></div></div>' +
          U.keyValue([
            { label: "1. Backend capability", value: (capability.local_simulator ? "local simulator available" : "no simulator") + (capability.sdk_backends_installed && capability.sdk_backends_installed.length ? " (" + capability.sdk_backends_installed.join(", ") + ")" : "") },
            { label: "2. Artifact trained with quantum", value: trainedWith.length ? trainedWith.join(", ") : "none found on disk" },
            { label: "3. Provider initialised in loaded model", value: quantum.provider_initialized ? "yes" : "no (no quantum provider in loaded model)" },
            { label: "4. Loaded model quantum state", value: modelStatus.length ? modelStatus.map(function (m) { return m.state + (m.reason ? " - " + m.reason : ""); }).join(", ") : "no model loaded yet" },
          ]) +
          "</div>" +

          '<div class="card"><div class="card-head"><div><div class="card-title">Scan backends</div>' +
          '<div class="card-sub">Selectable per scan. Configured: ' + U.text(quantum.scan_backend_default || "auto") +
          '; the stored model was built on ' + U.text(quantum.scan_backend_model_built_with || "unknown") +
          '. "Available" is SDK capability; "Scans run" counts stored scans in which that backend actually ran. All are simulators, none is quantum hardware.</div></div></div>' +
          (backendRows.length
            ? U.table(["Id", "Backend", "Available", "Why not", "Kind", "Scans run"], backendRows)
            : U.emptyState("No selectable scan backends reported.")) +
          "</div>" +

          '<div class="card"><div class="card-head"><div><div class="card-title">Live participation</div>' +
          '<div class="card-sub">Counted from stored scan records: executed and contributed</div></div></div>' +
          U.keyValue(liveRows) +
          "</div>" +

          '<div class="grid grid-2">' +
          '<div class="card"><div class="card-head"><div class="card-title">Fusion Strategies</div>' +
          '<div class="card-sub">' + implementedCount + " implemented; scans use " + U.text(fusion ? fusion.scan_strategy : "an unreported strategy") + "</div></div>" +
          fusionNote + fusionCard +
          "</div>" +
          '<div class="card"><div class="card-head"><div class="card-title">Backend Availability</div>' +
          '<div class="card-sub">' + installed + " of " + backends.length + " installed (capability only)</div></div>" +
          (rows.length
            ? U.table(["Backend", "Requires SDK", "Installed", "Description"], rows)
            : U.emptyState("No quantum backends reported.")) +
          "</div>" +
          "</div>";
      } catch (err) {
        el.innerHTML =
          '<div class="page-head"><div><h2 class="page-title">Quantum</h2></div></div>' +
          U.sectionError(U.classifyError(err), "quantum", "Could not load quantum status");
        el.querySelectorAll("[data-retry]").forEach(function (button) {
          button.addEventListener("click", function () {
            QG.views.quantum.render(el);
          });
        });
      }
    },
  };
})();
