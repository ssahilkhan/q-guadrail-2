/* Q-Guardian Console — IBM Quantum Hardware Dashboard view.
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
    credentialsSave: "/api/v1/ibm-quantum/credentials/save",
    testConnection: "/api/v1/ibm-quantum/credentials/test-connection",
    discoverBackends: "/api/v1/ibm-quantum/discover-backends",
    submitCircuit: "/api/v1/ibm-quantum/submit-circuit",
    jobStatus: "/api/v1/ibm-quantum/job-status",
    jobResult: "/api/v1/ibm-quantum/job-result",
    experimentHistory: "/api/v1/ibm-quantum/experiment-history",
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
      el.innerHTML = U.loadingState("Loading IBM Quantum dashboard…");
      try {
        // 1. Test connection and discover backends
        var connectionPayload = await api.post(IBM_QUANTUM_ENDPOINTS.testConnection, {});
        var connection = api.data(connectionPayload) || {};
        var connected = connection.connected || connection.authenticated || false;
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
            '<a href="#/settings" class="btn secondary">Skip for now</a>' +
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
              form.querySelector("button[type=submit]").textContent = "Connecting…";
              // Submit via API
              api.post(IBM_QUANTUM_ENDPOINTS.credentialsSave, { token: token })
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
            { value: b.n_qubits || b.backend_qubits || "unknown", cls: "cell-mono" },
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
          connected ? "Connected - " + (selectedBackend ? selectedBackend.name : "backend selected") : "Disconnected" +
          "</div>" +
          "</div>" +
          '<div class="card-content">' +
          '<p>Using the configured IBM Quantum instance.</p>' +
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
          '<div class="card-content" id="ibm-job-monitor">' + (
          connected
            ? '<p>Submit a circuit to see job status here.</p>'
            : '<p>Connect to IBM Quantum first.</p>') +
          "</div>" +
          "</div>" +

          // Experiment history section
          '<div class="card">' +
          '<div class="card-head">' +
          '<div class="card-title">Experiment History</div>' +
          "</div>" +
          '<div class="card-content" id="ibm-experiment-history">' +
          '<p>Loading experiment history…</p>' +
          "</div>" +
          "</div>"

        // Attach event handlers after rendering
        setTimeout(function () {
          attachIBMQuantumHandlers(
            backends,
            selectedBackend,
            connected
          );
        }, 100);

      } catch (err) {
        if (window.console && console.error) {
          console.error("ibm_quantum_dashboard_load_error", err);
        }
        el.innerHTML =
          '<div class="page-head"><div><h2 class="page-title">IBM Quantum Hardware</h2></div></div>' +
          U.sectionError(
            U.classifyError(err),
            "ibm_quantum",
            "Could not load IBM Quantum dashboard: " + (err.message || "unknown error")
          );
        el.querySelectorAll("[data-retry]").forEach(function (button) {
          button.addEventListener("click", function () {
            QG.views.ibm_quantum_dashboard.render(el);
          });
        });
      }
    },
  };

  // Helper: attach event handlers for IBM Quantum dashboard
  function attachIBMQuantumHandlers(backends, selectedBackend, connected) {
    loadExperimentHistory();

    // Discover backends handler
    var discoverBtn = document.getElementById("ibm-discover-btn");
    if (discoverBtn) {
      discoverBtn.addEventListener("click", function () {
        discoverBtn.disabled = true;
        discoverBtn.textContent = "Discovering…";
        api
          .post(IBM_QUANTUM_ENDPOINTS.discoverBackends, {})
          .then(function (response) {
            var ibmData = api.data(response) || {};
            var backendSelect = document.getElementById("ibm-backend-select");
            var executeBtn = document.getElementById("ibm-execute-btn");

            if (ibmData.backends && ibmData.backends.length > 0) {
              // Populate backend select
              backendSelect.innerHTML = "";
              ibmData.backends.forEach(function (b) {
                var opt = document.createElement("option");
                opt.value = b.name;
                opt.textContent = b.name + " (" + (b.n_qubits || "?") + " qubits)";
                if (b.name === selectedBackend?.name) {
                  opt.selected = true;
                }
                backendSelect.appendChild(opt);
              });
              executeBtn.disabled = false;
              U.flashMessage(
                "Discovered " + ibmData.backends.length + " physical QPU(s)",
                "success"
              );
            } else {
              U.flashMessage("No physical QPUs currently available", "warning");
              executeBtn.disabled = true;
            }
            discoverBtn.disabled = false;
            discoverBtn.textContent = "Discover Backends";
          })
          .catch(function (err) {
            discoverBtn.disabled = false;
            discoverBtn.textContent = "Discover Backends";
            U.flashMessage(
              "Failed to discover backends: " + (err.message || "unknown error"),
              "error"
            );
          });
      });
    }

    // Circuit form handler
    var circuitForm = document.getElementById("ibm-circuit-form");
    if (circuitForm) {
      circuitForm.addEventListener("submit", function (e) {
        e.preventDefault();

        var backendSelect = document.getElementById("ibm-backend-select");
        var backendName = backendSelect.value;
        if (!backendName) {
          U.flashMessage("Please select a backend first", "error");
          return;
        }

        var shotsInput = document.getElementById("ibm-shots");
        var shots = parseInt(shotsInput.value, 10);

        var circuitSelect = document.getElementById("ibm-circuit-select");
        var circuitType = circuitSelect.value;

        // Prepare circuit based on type
        var circuitDict;
        if (circuitType === "bell") {
          // Bell state: H on qubit 0, CX between 0 and 1, measure both
          circuitDict = {
            num_qubits: 2,
            gates: [
              { type: "h", qubits: [0], params: [] },
              { type: "cx", qubits: [0, 1], params: [] },
            ],
            measurements: [0, 1],
          };
        } else if (circuitType === "simple") {
          // Simple single qubit: H + measure
          circuitDict = {
            num_qubits: 1,
            gates: [
              { type: "h", qubits: [0], params: [] },
            ],
            measurements: [0],
          };
        } else {
          // Custom - need to get from somewhere, default to bell
          circuitDict = {
            num_qubits: 2,
            gates: [
              { type: "h", qubits: [0], params: [] },
              { type: "cx", qubits: [0, 1], params: [] },
            ],
            measurements: [0, 1],
          };
        }

        // Submit circuit to IBM Quantum
        var submitBtn = document.getElementById("ibm-execute-btn");
        submitBtn.disabled = true;
        submitBtn.textContent = "Submitting…";

        api
          .post(IBM_QUANTUM_ENDPOINTS.submitCircuit, {
            backend_name: backendName,
            circuit: circuitDict,
            shots: shots,
          })
          .then(function (response) {
            var result = api.data(response) || {};

            if (result.job_id) {
              // Show job monitoring
              showJobMonitor(result.job_id, backendName);
              U.flashMessage(
                "Circuit submitted! Job ID: " + result.job_id,
                "success"
              );
            } else {
              U.flashMessage(
                "Submission failed: " + (result.message || "unknown error"),
                "error"
              );
            }
            submitBtn.disabled = false;
            submitBtn.textContent = "Execute on Hardware";
          })
          .catch(function (err) {
            submitBtn.disabled = false;
            submitBtn.textContent = "Execute on Hardware";
            U.flashMessage(
              "Submission failed: " + (err.message || "unknown error"),
              "error"
            );
          });
      });
    }

    // Show job monitor for a given job ID
    function showJobMonitor(jobId, backendName) {
      var monitorDiv = document.getElementById("ibm-job-monitor");
      if (monitorDiv) {
        monitorDiv.innerHTML = (
          '<div class="job-monitor">' +
          '<p>Job ID: <strong>' + jobId + "</strong></p>" +
          '<p>Status: <span id="ibm-job-status" class="status-queued">Queued</span></p>' +
          '<div id="ibm-job-results"></div>' +
          '<div class="poll-interval">Auto-refreshing every 3 seconds</div>' +
          "</div>"
        );
        // Start polling for job status
        pollJobStatus(jobId, backendName);
      }
    }

    // Poll job status
    function pollJobStatus(jobId, backendName) {
      var maxPolls = 30; // 90 seconds max
      var pollCount = 0;

      function doPoll() {
        if (pollCount >= maxPolls) {
          var monitor = document.getElementById("ibm-job-monitor");
          if (monitor) {
            monitor.innerHTML =
              '<p>Job monitoring timed out after 90 seconds.</p>';
          }
          return;
        }

        api
          .post(IBM_QUANTUM_ENDPOINTS.jobStatus, { job_id: jobId })
          .then(function (response) {
            var statusData = api.data(response) || {};

            var status = statusData.job_status || "unknown";
            var statusDiv = document.getElementById("ibm-job-status");

            if (statusDiv) {
              statusDiv.className = jobStatusClass(status);
              statusDiv.textContent = jobStatusLabel(status);
            }

            // Check if job is terminal
            if (
              status === "completed" ||
              status === "error" ||
              status === "cancelled"
            ) {
              // Get results
              getJobResult(jobId);
              return;
            }

            pollCount++;
            setTimeout(doPoll, 3000); // Poll every 3 seconds
          })
          .catch(function (err) {
            pollCount++;
            setTimeout(doPoll, 3000);
          });
      }

      doPoll();
    }

    // Get job results
    function getJobResult(jobId) {
      api
        .post(IBM_QUANTUM_ENDPOINTS.jobResult, { job_id: jobId })
        .then(function (response) {
          var result = api.data(response) || {};

          if (result.counts) {
            // Display measurement histogram
            var histogramDiv = document.getElementById("ibm-job-results");
            if (histogramDiv) {
              var totalShots = Object.values(result.counts).reduce(
                function (a, b) { return a + b; }, 0
              );
              histogramDiv.innerHTML = (
                '<h3>Measurement Results</h3>' +
                '<p>Total shots: ' + (result.shots || totalShots) + "</p>" +
                '<div class="histogram">' +
                Object.entries(result.counts)
                  .map(function (_ref) {
                    var key = _ref[0],
                      count = _ref[1];
                    var percent = ((count / totalShots) * 100).toFixed(1);
                    return (
                      '<div class="histogram-bar">' +
                      '<span class="histogram-key">' +
                      key +
                      "</span>" +
                      '<span class="histogram-bar-fill" style="width:' +
                      percent +
                      '%"></span>' +
                      "</span>" +
                      "<span class='histogram-value'>" + count + "</span>" +
                      "</div>"
                    );
                  })
                  .join("") +
                "</div>" +
                '<p><em>Execution kind: ' +
                (result.execution_kind || "unknown") +
                "</em></p>"
              );
            }
          } else {
            var histogramDiv = document.getElementById("ibm-job-results");
            if (histogramDiv) {
              histogramDiv.innerHTML = (
                '<p>No measurement results available. Job may still be processing.</p>'
              );
            }
          }
        })
        .catch(function (err) {
          if (window.console && console.error) {
            console.error("ibm_quantum_get_result_error", err);
          }
        });
    }

  }

  // Load recorded hardware experiments into the history card
  function loadExperimentHistory() {
    var target = document.getElementById("ibm-experiment-history");
    if (!target) {
      return;
    }
    api
      .post(IBM_QUANTUM_ENDPOINTS.experimentHistory, { limit: 20 })
      .then(function (response) {
        var data = api.data(response) || {};
        var experiments = data.experiments || [];
        if (!experiments.length) {
          target.innerHTML =
            '<p class="text-muted">No hardware experiments recorded yet.</p>';
          return;
        }
        var rows = experiments.map(function (exp) {
          return [
            { value: exp.job_id || exp.experiment_id || "unknown", cls: "cell-mono" },
            { value: exp.backend_name || "unknown" },
            { value: exp.status || "unknown" },
            { value: exp.execution_kind || "unknown" },
            { value: exp.created_at || "" },
          ];
        });
        target.innerHTML = U.table(
          ["Job ID", "Backend", "Status", "Execution Kind", "Created"],
          rows
        );
      })
      .catch(function (err) {
        target.innerHTML =
          '<p class="text-muted">Experiment history unavailable: ' +
          (err.message || "unknown error") +
          "</p>";
      });
  }
})();