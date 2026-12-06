/* Q-Guardian Console — Datasets view.
 * Product-workflow dataset management: catalog + access status from
 * /api/v1/datasets, dataset-authentication state from /auth-status, and an
 * inventory of on-disk prepared data from /prepared. Preparation is
 * scheduled as an asynchronous job via POST /{dataset_id}/prepare.
 *
 * Each endpoint is loaded independently and reported honestly: a failed request
 * is shown as a failure (with its HTTP status and a Retry where that can help),
 * never as an empty catalog or a zero count, and one failure never hides the
 * data the other requests returned.
 */
(function () {
  "use strict";

  var QG = window.QG || (window.QG = {});
  QG.views = QG.views || {};
  var api = QG.api;
  var U = QG.ui;

  var UNEXPECTED = "The server returned an unexpected response.";

  var ACCESS_LABELS = {
    public: "public",
    authenticated: "authenticated",
    gated: "gated",
    private: "private",
  };

  function listOf(payload) {
    var data = api.data(payload);
    if (!Array.isArray(data)) throw new Error(UNEXPECTED);
    return data;
  }

  /* One loader per independent endpoint. Each throws on failure. */
  var LOADERS = {
    catalog: async function () {
      return listOf(await api.get(api.endpoints.datasets));
    },
    auth: async function () {
      return api.data(await api.get(api.endpoints.datasetsAuthStatus));
    },
    prepared: async function () {
      return listOf(await api.get(api.endpoints.datasetsPrepared));
    },
  };

  function accessBadge(access) {
    if (!access) return U.statusBadge("unknown");
    var accessType = ACCESS_LABELS[access.access_type] || access.access_type || "unknown";
    var tone = "low";
    if (access.is_accessible) tone = "success";
    else if (accessType === "gated" || accessType === "private") tone = "block";
    else if (accessType === "authenticated") tone = "warn";
    return '<span class="badge badge-' + tone + '">' + U.text(accessType) + "</span>";
  }

  function maxSamplesBadge(entry) {
    var maxSamples = entry.max_samples;
    var requiresToken = entry.requires_token || false;
    var access = entry.access || {};
    var accessType = access.access_type || "";

    if (maxSamples != null) {
      return U.fmtNum(maxSamples);
    }

    // Gated dataset: size unknown until HF token provided
    if (requiresToken || accessType === "gated") {
      return '<span class="muted">— (gated: size unknown until token provided)</span>';
    }

    // No configured limit: download all available samples
    return '<span class="muted">— (no limit)</span>';
  }

  function tokenStatus(auth) {
    if (!auth) return U.statusBadge("unknown");
    if (auth.token_configured) {
      return auth.token_format_valid === false
        ? '<span class="badge badge-block">invalid format</span>'
        : U.statusBadge("valid");
    }
    return U.statusBadge("disabled");
  }

  function renderAuth(auth) {
    if (!auth) return U.emptyState("The server returned no authentication status.");
    return U.keyValue([
      { label: "Provider", value: auth.provider || "—", mono: true },
      { label: "Token Env Var", value: auth.token_env_var || "—", mono: true },
      { label: "Token Configured", html: U.statusBadge(auth.token_configured ? "enabled" : "disabled") },
      { label: "Token Status", html: tokenStatus(auth) },
      { label: "Message", value: auth.message || "—" },
    ]);
  }

  function renderJob(job) {
    if (!job) return "";
    return (
      '<div class="card">' +
      '<div class="card-head"><div><div class="card-title">Preparation Queued</div>' +
      '<div class="card-sub">Job ' + U.text(job.kind || "") + " · " + U.text(job.label || "") + "</div></div></div>" +
      U.keyValue([
        { label: "Job ID", value: job.job_id, mono: true },
        { label: "Status", html: U.jobBadge(job.status) },
        { label: "Created", value: U.fmtDateTime(job.created_at) },
        { label: "Output", value: job.output_dir || "—", mono: true },
      ]) +
      "</div>"
    );
  }

  function renderCatalog(catalog) {
    return U.table(
      ["Dataset ID", "Name", "Source", "Access", "Token", "Max Samples", "Groups", ""],
      catalog.map(function (entry) {
        var access = entry.access || {};
        return [
          { value: entry.dataset_id, cls: "cell-mono cell-strong" },
          entry.name || "—",
          entry.source_type || "—",
          { html: accessBadge(access) },
          entry.requires_token ? "yes" : "no",
          { html: maxSamplesBadge(entry), cls: "cell-mono" },
          U.text((entry.groups || []).join(", ")),
          {
            html:
              '<button type="button" class="btn ghost" data-prepare="' + U.esc(entry.dataset_id) + '">Prepare</button>',
          },
        ];
      })
    );
  }

  function needsToken(dataset) {
    return !!(dataset.requires_token || (dataset.access || {}).requires_token);
  }

  function preparedRowsOf(prepared) {
    return prepared.map(function (entry) {
      var pools = [];
      Object.keys(entry.pools || {}).forEach(function (pool) {
        var stats = entry.pools[pool] || {};
        pools.push(pool + ": " + U.fmtNum(stats.samples || 0));
      });
      return [
        { value: entry.id, cls: "cell-mono cell-strong" },
        entry.kind || "—",
        (entry.dataset_ids || []).join(", ") || "—",
        pools.join(" · ") || "—",
        U.fmtDateTime(entry.generated_at),
      ];
    });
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
    return U.statCard(label, valueOf(section.data), foot(section.data), tone);
  }

  QG.views.datasets = {
    title: "Datasets",
    group: "overview",
    render: async function (el) {
      /* A newer render (Refresh) or leaving the view supersedes this one, so a
       * slow response can never paint over whatever is on screen now. */
      if (typeof el._viewCleanup === "function") el._viewCleanup();
      var cancelled = false;
      el._viewCleanup = function () {
        cancelled = true;
      };

      var state = {};
      var job = null;
      var prepareError = "";

      function draw() {
        if (cancelled) return;
        var catalogSection = state.catalog;
        var preparedSection = state.prepared;

        var catalogBlock = catalogSection.ok
          ? catalogSection.data.length
            ? renderCatalog(catalogSection.data)
            : U.emptyState("The catalog is empty: no datasets are registered.")
          : U.sectionError(catalogSection.error, "catalog");

        var preparedBlock = preparedSection.ok
          ? preparedSection.data.length
            ? U.table(["ID", "Kind", "Datasets", "Pools", "Generated"], preparedRowsOf(preparedSection.data))
            : U.emptyState("No datasets are prepared yet. Use Prepare above to stage one.")
          : U.sectionError(preparedSection.error, "prepared");

        el.innerHTML =
          '<div class="page-head">' +
          "<div>" +
          '<h2 class="page-title">Datasets</h2>' +
          '<p class="page-sub">The packaged dataset catalog with access state. Datasets are prepared on demand through server-side background jobs; results land under the artifact root and feed the detector training pipeline.</p>' +
          "</div>" +
          '<button type="button" class="btn ghost" id="refreshDatasets">Refresh</button>' +
          "</div>" +

          '<div class="grid grid-4">' +
          stat("Catalog", catalogSection, function (d) { return d.length; }, function () { return "registered datasets"; }, "info") +
          stat("Public", catalogSection, function (d) { return d.filter(function (x) { return !needsToken(x); }).length; }, function () { return "no token required"; }, "success") +
          stat("Gated", catalogSection, function (d) { return d.filter(needsToken).length; }, function () { return "token required"; }, "") +
          stat("Prepared", preparedSection, function (d) { return d.length; }, function (d) { return U.fmtNum(sampleTotal(d)) + " samples staged"; }, "success") +
          "</div>" +

          '<div class="card"><div class="card-head"><div class="card-title">Dataset Authentication</div>' +
          '<div class="card-sub">Server-side Hugging Face token state — the token value is never exposed</div></div>' +
          (state.auth.ok ? renderAuth(state.auth.data) : U.sectionError(state.auth.error, "auth")) +
          "</div>" +

          '<div class="card"><div class="card-head"><div class="card-title">Catalog & Preparation</div>' +
          '<div class="card-sub">Prepare a dataset to download, normalize, split and persist it on-disk</div></div>' +
          catalogBlock +
          renderJob(job) +
          "</div>" +

          '<div class="card"><div class="card-head"><div class="card-title">Prepared Data</div>' +
          '<div class="card-sub">Persisted dataset manifests and their pool statistics</div></div>' +
          preparedBlock +
          "</div>" +
          prepareError;

        el.querySelector("#refreshDatasets").addEventListener("click", function () {
          QG.views.datasets.render(el);
        });
        el.querySelectorAll("[data-retry]").forEach(function (button) {
          button.addEventListener("click", function () {
            retry(button.getAttribute("data-retry"), button);
          });
        });
        el.querySelectorAll("[data-prepare]").forEach(function (button) {
          button.addEventListener("click", function () {
            prepare(button.getAttribute("data-prepare"), button);
          });
        });
      }

      /* Reload one failed section; every other section keeps its data. */
      async function reload(name) {
        var loaders = {};
        loaders[name] = LOADERS[name];
        var result = await U.settle(loaders);
        state[name] = result[name];
      }

      async function retry(name, button) {
        if (!LOADERS[name]) return;
        if (button) {
          button.disabled = true;
          button.textContent = "Retrying…";
        }
        await reload(name);
        draw();
      }

      async function prepare(datasetId, button) {
        prepareError = "";
        job = null;
        button.disabled = true;
        try {
          var payload = await api.post(
            api.endpoints.datasets + "/" + encodeURIComponent(datasetId) + "/prepare",
            {}
          );
          job = api.data(payload);
          U.toast("Preparation queued for " + datasetId + ".", "success");
          /* Refresh only the prepared inventory so the queued-job card stays visible. */
          await reload("prepared");
        } catch (err) {
          /* No Retry button: pressing Prepare again is the retry. */
          prepareError = U.sectionError(U.classifyError(err), null, "Could not queue preparation");
        }
        draw();
      }

      el.innerHTML = U.loadingState("Loading datasets…");
      state = await U.settle(LOADERS);
      draw();
    },
  };
})();
