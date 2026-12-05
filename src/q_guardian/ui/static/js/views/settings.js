/* Q-Guardian Console — Settings view.
 * Product-workflow settings that the operator can inspect from the console:
 * dataset authentication state and the on-disk artifact workspace. All values
 * come from real endpoints; secret material is never exposed.
 *
 * Each endpoint is loaded independently and reported honestly: a failed request
 * is shown as a failure (with its HTTP status and a Retry where that can help),
 * never as an empty dataset or a zero count, and one failure never hides the
 * data the other requests returned.
 */
(function () {
  "use strict";

  var QG = window.QG || (window.QG = {});
  QG.views = QG.views || {};
  var api = QG.api;
  var U = QG.ui;

  var UNEXPECTED = "The server returned an unexpected response.";

  function listOf(payload) {
    var data = api.data(payload);
    if (!Array.isArray(data)) throw new Error(UNEXPECTED);
    return data;
  }

  /* One loader per independent endpoint. Each throws on failure. */
  var LOADERS = {
    auth: async function () {
      return api.data(await api.get(api.endpoints.datasetsAuthStatus));
    },
    prepared: async function () {
      return listOf(await api.get(api.endpoints.datasetsPrepared));
    },
    reports: async function () {
      return listOf(await api.get(api.endpoints.reports));
    },
    runs: async function () {
      return listOf(await api.get(api.endpoints.training));
    },
  };

  var LABELS = {
    auth: "Dataset authentication",
    prepared: "Prepared artifacts",
    reports: "Report files",
    runs: "Training runs",
  };

  function renderAuth(auth) {
    if (!auth) return U.emptyState("The server returned no dataset authentication status.");
    return U.keyValue([
      { label: "Provider", value: auth.provider || "—", mono: true },
      { label: "Token Env Var", value: auth.token_env_var || "—", mono: true },
      { label: "Token Configured", html: U.statusBadge(auth.token_configured ? "enabled" : "disabled") },
      {
        label: "Token Valid",
        html:
          auth.token_format_valid === null || auth.token_format_valid === undefined
            ? "—"
            : U.statusBadge(auth.token_format_valid ? "valid" : "down"),
      },
      { label: "Message", value: auth.message || "—" },
    ]);
  }

  function renderPrepared(prepared) {
    if (!prepared || !prepared.length) {
      return U.emptyState("Nothing is prepared on disk yet.");
    }
    var rows = prepared.map(function (entry) {
      var poolCounts = [];
      Object.keys(entry.pools || {}).forEach(function (pool) {
        var stats = entry.pools[pool] || {};
        poolCounts.push(pool + ": " + U.fmtNum(stats.samples || 0));
      });
      return [
        { value: entry.id, cls: "cell-mono cell-strong" },
        entry.kind || "—",
        (entry.dataset_ids || []).join(", ") || "—",
        poolCounts.join(" · ") || "—",
        U.fmtDateTime(entry.generated_at),
      ];
    });
    return U.table(["ID", "Kind", "Datasets", "Pools", "Generated"], rows);
  }

  function sampleTotal(prepared) {
    var total = 0;
    prepared.forEach(function (entry) {
      Object.keys(entry.pools || {}).forEach(function (pool) {
        total += Number((entry.pools[pool] || {}).samples || 0);
      });
    });
    return total;
  }

  /* Stat card for one section: a real value when it loaded, "—" and an
   * explicit "unavailable" footer when it did not (never a fabricated 0). */
  function stat(label, section, valueOf, foot, tone) {
    if (!section || !section.ok) return U.statCard(label, null, "unavailable", "warn");
    return U.statCard(label, valueOf(section.data), foot, tone);
  }

  QG.views.settings = {
    title: "Settings",
    group: "system",
    render: async function (el) {
      /* A newer render (Refresh) or leaving the view supersedes this one, so a
       * slow response can never paint over whatever is on screen now. */
      if (typeof el._viewCleanup === "function") el._viewCleanup();
      var cancelled = false;
      el._viewCleanup = function () {
        cancelled = true;
      };

      var state = {};

      function draw() {
        if (cancelled) return;
        var prepared = state.prepared;
        var preparedOk = prepared && prepared.ok;

        var sourceErrors = ["reports", "runs"]
          .filter(function (name) {
            return state[name] && !state[name].ok;
          })
          .map(function (name) {
            return U.sectionError(state[name].error, name, LABELS[name]);
          })
          .join("");

        el.innerHTML =
          '<div class="page-head">' +
          "<div>" +
          '<h2 class="page-title">Settings</h2>' +
          '<p class="page-sub">The product workflow’s configuration surface: dataset authentication and the artifact workspace. Secrets and tokens are never shown — only their presence and validity.</p>' +
          "</div>" +
          '<button type="button" class="btn ghost" id="refreshSettings">Refresh</button>' +
          "</div>" +

          '<div class="grid grid-4">' +
          stat("Prepared Artifacts", state.prepared, function (d) { return d.length; }, "on disk", "info") +
          stat("Prepared Samples", state.prepared, function (d) { return U.fmtNum(sampleTotal(d)); }, "across pools", "") +
          stat("Training Runs", state.runs, function (d) { return d.length; }, "persisted", "info") +
          stat("Report Files", state.reports, function (d) { return d.length; }, "artifact entries", "") +
          "</div>" +
          sourceErrors +

          '<div class="card"><div class="card-head"><div class="card-title">Dataset Authentication</div>' +
          '<div class="card-sub">Server-side Hugging Face token used by dataset preparation — the token value is never exposed to the console</div></div>' +
          (state.auth.ok ? renderAuth(state.auth.data) : U.sectionError(state.auth.error, "auth")) +
          "</div>" +

          '<div class="card"><div class="card-head"><div class="card-title">Prepared Data Workspace</div>' +
          '<div class="card-sub">Dataset manifests persisted under the artifact root</div></div>' +
          (preparedOk ? renderPrepared(prepared.data) : U.sectionError(prepared.error, "prepared")) +
          "</div>";

        var refreshBtn = el.querySelector("#refreshSettings");
        if (refreshBtn) {
          refreshBtn.addEventListener("click", function () {
            QG.views.settings.render(el);
          });
        }
        el.querySelectorAll("[data-retry]").forEach(function (button) {
          button.addEventListener("click", function () {
            retry(button.getAttribute("data-retry"), button);
          });
        });
      }

      /* Reload one failed section; every other section keeps its data. */
      async function retry(name, button) {
        if (!LOADERS[name]) return;
        if (button) {
          button.disabled = true;
          button.textContent = "Retrying…";
        }
        var loaders = {};
        loaders[name] = LOADERS[name];
        var result = await U.settle(loaders);
        state[name] = result[name];
        draw();
      }

      el.innerHTML = U.loadingState("Loading settings…");
      state = await U.settle(LOADERS);
      draw();
    },
  };
})();
