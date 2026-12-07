/* Q-Guardian Console â€” IBM Quantum Hardware Dashboard view.
 * Displays physical IBM Quantum processor status, connection state,
 * and provides circuit execution controls.
 *
 * Features:
 * - Connection status (connected/disconnected/authentication failed)
 * - Dynamic backend discovery (physical QPUs only, simulators excluded)
 * - Backend selection dropdown
 * - Circuit execution on real hardware
 * - Live job monitoring
 * - Experiment history
 *
 * Security:
 * - API key never exposed in UI or API responses.
 * - Credentials stored securely on backend via SecretManager.
 * - Raw measurement counts/probabilities only; no raw quantum state.
 * - Circuit data (gates, qubits) is not sensitive; no raw keys transmitted.
 */

(function () {
  "use strict";

  var QG = window.QG || (window.QG = {});
  QG.views = QG.views || {};
  var api = QG.api;
  var U = QG.ui;

  var IBM_QUANTUM_ENDPOINTS = {
    testConnection: "/ibm-quantum/credentials/test-connection",
    discoverBackends: "/ibm-quantum/discover-backends",
    submitCircuit: "/ibm-quantum/submit-circuit",
    jobStatus: "/ibm-quantum/job-status",
    jobResult: "/ibm-quantum/job-result",
    experimentHistory: "/ibm-quantum/experiment-history",
  };

  function yes(value) {
    return value ? "yes" : "no";
  }

  function formatShots(shots) {
    if (shots >= 1000000) {
      return (shots / 1000000).toFixed(1) + "M";
    } else if (shots >= 1000) {
      return (shots / 1000).toFixed(1) + "K";
    }
    return shots.toString();
  }

  function jobStatusClass(status) {
    var cls = "status-unknown";
    switch (status.toLowerCase()) {
      case "queued":
      case "pending":
        cls = "status-queued";
        break;
      case "running":
        cls = "status-running";
        break;
      case "done":
      case "completed":
        cls = "status-completed";
        break;
      case "error":
        cls = "status-failed";
        break;
      case "cancelled":
        cls = "status-cancelled";
        break;
    }
    return cls;
  }

  function jobStatusLabel(status) {
    var labels = {
      queued: "Job Queued",
      pending: "Pending",
      running: "Running",
      completed: "Completed",
      error: "Failed",
      cancelled: "Cancelled",
    };
    return labels[status.toLowerCase()] || status;
  }

  QG.views.ibm_quantum_dashboard = {
    title: "IBM Quantum Hardware",
    group: "quantum",
    render: async function (el) {
      el.innerHTML = U.loadingState("Loading IBM Quantum dashboardâ€¦");
      try {
        // 1. Test connection and discover backends
        var connectionPayload = await api.get(IBM_QUANTUM_ENDPOINTS.testConnection);
        var connection = api.data(connectionPayload) || {};
        var connected = connection.connected || false;
        var backends = connection.backends || [];
        var selectedBackend = connection.selected_backend || null;

        // 2. If not connected, show connection form; otherwise show dashboard
        if (!connected) {
          el.innerHTML = (
            '<div class="page-head">' +
            "<div>" +
            '<h2 class="page-title">IBM Quantum Hardware</h2>' +
            '<p class="page-sub">Connect to IBM Quantum to access physical processors.</p>' +
            "</div>" +
            "</div>" +
            '<div class="card">' +
            '<div class="card-head">' +
            '<div class="card-title">IBM Quantum Connection</div>' +
            '<div class="card-sub">Not connected</div>' +
            "</div>" +
            '<div class="card-content">' +
            '<h3>Configure Credentials</h3>' +
            '<p>Enter your IBM Quantum API key to connect to the quantum platform.</p>' +
            '<form id="ibm-credential-form">' +
            '<div class="form-group">' +
            '<label for="ibm-token">IBM Quantum API Token</label>' +
            '<input type="password" class="form-control" id="ibm-token" placeholder="Paste your API key" required>' +
            "</div>" +
            '<div class="form-actions">' +
            '<button type="submit" class="btn primary">Connect</button>' +
            '<a href="/settings/quantum-hardware" class="btn secondary">Skip for now</a>' +
            "</div>" +
            "</form>" +
            '<p class="text-muted">Never share your API key. It is stored securely on the backend only.</p>' +
            "</div>" +
            "</div>"
          );
          // Attach form handler
          var form = el.querySelector("#ibm-credential-form");
          if (form) {
            form.addEventListener("submit", function (e) {
              e.preventDefault();
              var tokenInput = el.querySelector("#ibm-token");
              var token = tokenInput.value;
              if (!token) {
                U.flashMessage("Please enter an API token", "error");
                return;
              }
              // Show loading state
              tokenInput.disabled = true;
              form.querySelector("button[type=submit]").textContent = "Connectingâ€¦";
              // Submit via API
              api.post(IBM_QUANTUM_ENDPOINTS.testConnection, { token: token })
                .then(function () {
                  // Refresh the dashboard
                  QG.views.ibm_quantum_dashboard.render(el);
                })
                .catch(function (err) {
                  tokenInput.disabled = false;
                  form.querySelector("button[type=submit]").textContent = "Connect";
                  U.flashMessage("Connection failed: " + (err.message || "unknown error"), "error");
                });
            });
          }
          return;
        }

        // 3. Connected - render full dashboard
        // Build backend rows
        var backendRows = backends.map(function (b) {
          var isSelected = selectedBackend && selectedBackend.name === b.name;
          return [
            { value: b.name, cls: "cell-strong" + (isSelected ? " selected" : "") },
            { value: b.n_qubits || "unknown", cls: "cell-mono" },
            { value: b.pending_jobs || 0, cls: "cell-mono" },
            { html: b.operational ? "Active" : b.status_msg || "Inactive" },
          ];
        });

        // 4. Build execution form
        var circuitOptions = [
          { value: "bell", label: "Bell State (h + cx + measure)" },
          { value: "simple", label: "Simple Single Qubit (h + measure)" },
          { value: "custom", label: "Custom Circuit (dict format)" },
        ];

        el.innerHTML =
          '<div class="page-head">' +
          "<div>" +
          '<h2 class="page-title">IBM Quantum Hardware</h2>' +
          '<p class="page-sub">Execute quantum circuits on real IBM QPUs. Results are from actual hardware, not simulators.</p>' +
          "</div>" +
          "</div>" +

          // Connection status bar
          '<div class="card">' +
          '<div class="card-head">' +
          '<div class="card-title">IBM Quantum Connection</div>' +
          '<div class="card-sub">' +
          (connected ? "Connected - " + (selectedBackend ? selectedBackend.name : "backend selected") : "Disconnected") +
          "</div>" +
          "</div>" +
          '<div class="card-content">' +
          '<p>Using instance: open-instance (free plan)</p>' +
          '<p>Discovered <strong>' + backends.length + '</strong> physical QPU(s)</p>' +
          "</div>" +
          "</div>" +

          // Available backends section
          '<div class="card">' +
          '<div class="card-head">' +
          '<div class="card-title">Available Physical QPUs</div>' +
          "</div>" +
          '<div class="card-content">' +
          (backends.length > 0
            ? U.table(
                ["Backend Name", "Qubits", "Pending Jobs", "Status"],
                backendRows
              )
            : '<p class="text-muted">No physical QPUs currently available. Check your plan and queue.</p>') +
          "</div>" +
          "</div>" +

          // Circuit execution section
          '<div class="card">' +
          '<div class="card-head">' +
          '<div class="card-title">Execute Circuit on Hardware</div>' +
          "</div>" +
          '<div class="card-content">' +
          '<form id="ibm-circuit-form">' +
          '<div class="grid grid-3">' +
          '<div class="form-group">' +
          '<label>Select Backend</label>' +
          '<select id="ibm-backend-select" disabled>' +
          '<option value="">Discover backends first</option>' +
          "</select>" +
          "</div>" +
          '<div class="form-group">' +
          '<label>Circuit</label>' +
          '<select id="ibm-circuit-select">' +
          circuitOptions.map(function (opt) {
            return '<option value="' + opt.value + '">' + opt.label + "</option>";
          }).join("") +
          "</select>" +
          "</div>" +
          '<div class="form-group">' +
          '<label>Shots</label>' +
          '<input type="number" id="ibm-shots" class="form-control" value="1024" min="1" max="100000" required>' +
          '<small class="text-muted">Max 100,000 shots for open plan</small>' +
          "</div>" +
          "</div>" +
          '<div class="form-actions">' +
          '<button type="submit" class="btn primary" disabled id="ibm-execute-btn">Execute on Hardware</button>' +
          '<button type="button" class="btn secondary" id="ibm-discover-btn">Discover Backends</button>' +
          "</div>" +
          "</form>" +
          "</div>" +
          "</div>" +

          // Live job monitoring section
          '<div class="card">' +
          '<div class="card-head">' +
          '<div class="card-title">Live Job Monitoring</div>' +
          "</div>" +
          '<div class="card-content" id="ibm-job-monitor">') +
          (connected
