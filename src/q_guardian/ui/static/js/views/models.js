/* Q-Guardian Console — Models view.
 * Model status from /console/models, as independent facts that must never be inferred from
 * one another:
 *   0. configuration        ML enabled/disabled in config (says nothing about anything below),
 *   1. artifact inventory   a bundle exists on disk (says nothing about use),
 *   2. registered           a detector/classifier is registered on the inference engine,
 *   3. loaded runtime       a registered detector has really loaded a model, and how its
 *                           last scoring call ended,
 *   4. active providers     the providers of a loaded model, i.e. what a scan can run.
 * "Scans run ML now" is the one derived flag (enabled AND a model loaded); a registered or
 * on-disk model is never shown as running. Quantum backends and fusion strategies live on the
 * Quantum page.
 */
(function () {
  "use strict";

  var QG = window.QG || (window.QG = {});
  QG.views = QG.views || {};
  var api = QG.api;
  var U = QG.ui;

  var RUNTIME_TONES = { loaded: "success", not_loaded: "neutral", unavailable: "block" };
  var EXECUTION_TONES = { ok: "success", partial: "warn", unavailable: "block", error: "block" };

  function section(title, sub, body) {
    return (
      '<div class="card"><div class="card-head"><div><div class="card-title">' + U.text(title) +
      '</div><div class="card-sub">' + U.text(sub) + "</div></div></div>" + body + "</div>"
    );
  }

  /* true / false / null (the backend did not say; never guessed). */
  function flag(value) {
    return value === true || value === false ? value : null;
  }

  function yesNo(value) {
    var known = flag(value);
    return known === null ? "unknown" : known ? "yes" : "no";
  }

  function configurationTable(ml) {
    var enabled = flag((ml.config || {}).enabled);
    return U.keyValue([
      {
        label: "ML enabled in configuration",
        html: U.statusBadge(enabled === null ? "unknown" : enabled ? "enabled" : "disabled"),
      },
      { label: "Registration failure", value: ml.registration_failure_reason || "none", mono: true },
      { label: "Scans run ML now", value: yesNo(ml.active) },
    ]);
  }

  function artifactTable(artifacts) {
    if (!artifacts.length) return U.emptyState("No model bundle found on disk.");
    return U.table(
      ["Bundle", "Size", "Integrity sidecar", "Trained with quantum", "Referenced by a registered detector"],
      artifacts.map(function (a) {
        return [
          { value: a.label, cls: "cell-strong" },
          U.fmtBytes(a.size_bytes),
          a.integrity_sidecar_present ? "present" : "missing",
          a.trained_with_quantum ? "yes" : "no",
          a.referenced_by_registered_detector ? "yes" : "no",
        ];
      })
    );
  }

  function registeredTable(ml, registered) {
    if (!registered.length) {
      var enabled = flag((ml.config || {}).enabled);
      var reason = ml.registration_failure_reason;
      if (enabled === false) {
        return U.emptyState("Nothing is registered: ML is disabled by configuration.");
      }
      if (reason) {
        return U.emptyState("Nothing is registered: ML is enabled but could not be set up (" + reason + ").");
      }
      return U.emptyState("Nothing is registered on the inference engine.");
    }
    return U.table(
      ["Name", "Kind"],
      registered.map(function (r) {
        return [{ value: r.name, cls: "cell-strong" }, r.kind];
      })
    );
  }

  function lastExecution(execution) {
    if (!execution) return "never run";
    var parts = [U.badge(String(execution.status), EXECUTION_TONES[execution.status] || "neutral")];
    if (execution.reason_code) parts.push(U.text(execution.reason_code));
    if (execution.at) parts.push(U.text(U.fmtDateTime(execution.at)));
    return { html: parts.join(" ") };
  }

  function runtimeTable(runtime) {
    if (!runtime.length) return U.emptyState("No runtime model to report.");
    return U.table(
      ["Detector", "Artifact", "State", "Reason", "Providers", "Quantum in model", "Threshold", "Last execution"],
      runtime.map(function (r) {
        return [
          { value: r.name, cls: "cell-strong" },
          r.artifact,
          { html: U.badge(String(r.state).replace(/_/g, " "), RUNTIME_TONES[r.state] || "neutral") },
          { value: r.reason_code || "", cls: "cell-mono" },
          String((r.providers || []).length),
          r.quantum ? r.quantum.state || "—" : "—",
          { value: r.threshold == null ? "—" : Number(r.threshold).toFixed(2), cls: "cell-mono" },
          lastExecution(r.last_execution),
        ];
      })
    );
  }

  function providerTable(ml, runtime) {
    var rows = [];
    runtime.forEach(function (r) {
      if (r.state !== "loaded") return;
      (r.providers || []).forEach(function (p) {
        rows.push([
          { value: p.provider_id, cls: "cell-strong" },
          p.provider_type,
          { value: Number(p.weight).toFixed(2), cls: "cell-mono" },
          p.state || "—",
          r.name,
        ]);
      });
    });
    if (!rows.length) {
      return U.emptyState(
        "No provider is active. A registered model loads on the first scan or readiness probe; until then nothing is running."
      );
    }
    var note =
      flag((ml.config || {}).enabled) === false
        ? U.note("ML is disabled by configuration: these providers are loaded, but scans do not run them.")
        : "";
    return note + U.table(["Provider", "Type", "Configured weight", "State", "From model"], rows);
  }

  QG.views.models = {
    title: "Models",
    group: "analysis",
    render: async function (el) {
      /* A newer render (Refresh) or leaving the view supersedes this one. */
      if (typeof el._viewCleanup === "function") el._viewCleanup();
      var cancelled = false;
      el._viewCleanup = function () {
        cancelled = true;
      };

      function fail(err) {
        if (cancelled) return;
        el.innerHTML =
          '<div class="page-head"><div><h2 class="page-title">Models</h2></div></div>' +
          U.sectionError(U.classifyError(err), "models", "Could not load model status");
        el.querySelectorAll("[data-retry]").forEach(function (button) {
          button.addEventListener("click", function () {
            QG.views.models.render(el);
          });
        });
      }

      el.innerHTML = U.loadingState("Loading model status…");
      var status;
      try {
        status = api.data(await api.get(api.endpoints.models));
        /* A success without an `ml` object is a failure: do not invent zero counts. */
        if (!status || typeof status.ml !== "object" || status.ml === null) {
          throw new Error("The server returned an unexpected response.");
        }
      } catch (err) {
        fail(err);
        return;
      }
      if (cancelled) return;

      var ml = status.ml;
      var artifacts = ml.artifacts || [];
      var registered = ml.registered || [];
      var runtime = ml.runtime || [];
      var activeProviders = ml.active_providers || [];
      var loaded = runtime.filter(function (r) { return r.state === "loaded"; }).length;

      var registry = (ml.models || []).map(function (model) {
        return [
          { value: model.name, cls: "cell-strong" },
          model.model_type || "—",
          model.backend || "—",
          model.version || "—",
          { html: U.statusBadge(model.status) },
          model.description || "—",
        ];
      });

      el.innerHTML =
        '<div class="page-head">' +
        "<div>" +
        '<h2 class="page-title">Models</h2>' +
        '<p class="page-sub">What is configured, what exists, what is registered, what is loaded and what is actually running are different things. A file on disk is never shown as an active model.</p>' +
        "</div>" +
        '<button type="button" class="btn ghost" id="refreshModels">Refresh</button>' +
        "</div>" +

        '<div class="grid grid-4">' +
        U.statCard("Artifacts on disk", artifacts.length, "inventory only", "") +
        U.statCard("Registered", registered.length, "detectors + classifiers", registered.length ? "success" : "warning") +
        U.statCard("Loaded runtime models", loaded + " / " + runtime.length, "loaded / registered", loaded > 0 ? "success" : "warning") +
        U.statCard("Active providers", activeProviders.length, activeProviders.join(", "), activeProviders.length ? "success" : "warning") +
        "</div>" +

        section("0. Configuration", "Settings only. Enabled in config does not mean registered, loaded or running.", configurationTable(ml)) +
        section("1. Artifact inventory", "Bundles found on disk. Not evidence that any of them is in use.", artifactTable(artifacts)) +
        section("2. Registered components", "Registered on the inference engine; may not have loaded a model yet.", registeredTable(ml, registered)) +
        section("3. Loaded runtime models", "State comes from the running detector, not from the file system. Last execution is how its most recent scoring call ended.", runtimeTable(runtime)) +
        section("4. Active inference providers", "Providers of loaded models: the set a scan can actually run.", providerTable(ml, runtime)) +
        section(
          "Model registry",
          "ModelManager entries (framework registry)",
          registry.length
            ? U.table(["Name", "Type", "Backend", "Version", "Status", "Description"], registry)
            : U.emptyState("No models registered in the framework model manager.")
        );

      el.querySelector("#refreshModels").addEventListener("click", function () {
        QG.views.models.render(el);
      });
    },
  };
})();
