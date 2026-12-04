/* Q-Guardian Console — Models view.
 * Model status from /console/models, as four separate facts that must never be merged:
 *   1. artifact inventory   a bundle exists on disk (says nothing about use),
 *   2. registered           a detector/classifier is registered on the inference engine,
 *   3. loaded runtime       a registered detector has really loaded a model,
 *   4. active providers     the providers of a loaded model, i.e. what a scan can run.
 * Only (3) and (4) are "active". Quantum backends and fusion strategies live on the Quantum page.
 */
(function () {
  "use strict";

  var QG = window.QG || (window.QG = {});
  QG.views = QG.views || {};
  var api = QG.api;
  var U = QG.ui;

  var RUNTIME_TONES = { loaded: "success", not_loaded: "neutral", unavailable: "block" };

  function section(title, sub, body) {
    return (
      '<div class="card"><div class="card-head"><div><div class="card-title">' + U.text(title) +
      '</div><div class="card-sub">' + U.text(sub) + "</div></div></div>" + body + "</div>"
    );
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

  function registeredTable(registered) {
    if (!registered.length) return U.emptyState("Nothing is registered on the inference engine.");
    return U.table(
      ["Name", "Kind"],
      registered.map(function (r) {
        return [{ value: r.name, cls: "cell-strong" }, r.kind];
      })
    );
  }

  function runtimeTable(runtime) {
    if (!runtime.length) return U.emptyState("No runtime model to report.");
    return U.table(
      ["Detector", "Artifact", "State", "Reason", "Providers", "Quantum in model", "Threshold"],
      runtime.map(function (r) {
        return [
          { value: r.name, cls: "cell-strong" },
          r.artifact,
          { html: U.badge(String(r.state).replace(/_/g, " "), RUNTIME_TONES[r.state] || "neutral") },
          { value: r.reason_code || "", cls: "cell-mono" },
          String((r.providers || []).length),
          r.quantum ? r.quantum.state || "—" : "—",
          { value: r.threshold == null ? "—" : Number(r.threshold).toFixed(2), cls: "cell-mono" },
        ];
      })
    );
  }

  function providerTable(runtime) {
    var rows = [];
    runtime.forEach(function (r) {
      if (r.state !== "loaded") return;
      (r.providers || []).forEach(function (p) {
        rows.push([
          { value: p.provider_id, cls: "cell-strong" },
          p.provider_type,
          { value: Number(p.weight).toFixed(2), cls: "cell-mono" },
          r.name,
        ]);
      });
    });
    if (!rows.length) {
      return U.emptyState(
        "No provider is active. A registered model loads on the first scan or readiness probe; until then nothing is running."
      );
    }
    return U.table(["Provider", "Type", "Configured weight", "From model"], rows);
  }

  QG.views.models = {
    title: "Models",
    group: "analysis",
    render: async function (el) {
      el.innerHTML = U.loadingState("Loading model status…");
      try {
        var payload = await api.get(api.endpoints.models);
        var status = api.data(payload) || {};
        var ml = status.ml || {};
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
          '<p class="page-sub">What exists, what is registered, what is loaded and what is actually running are four different things. A file on disk is never shown as an active model.</p>' +
          "</div>" +
          '<button type="button" class="btn ghost" id="refreshModels">Refresh</button>' +
          "</div>" +

          '<div class="grid grid-4">' +
          U.statCard("Artifacts on disk", artifacts.length, "inventory only", "") +
          U.statCard("Registered", registered.length, "detectors + classifiers", registered.length ? "success" : "warning") +
          U.statCard("Loaded runtime models", loaded + " / " + runtime.length, "loaded / registered", loaded > 0 ? "success" : "warning") +
          U.statCard("Active providers", activeProviders.length, activeProviders.join(", "), activeProviders.length ? "success" : "warning") +
          "</div>" +

          section("1. Artifact inventory", "Bundles found on disk. Not evidence that any of them is in use.", artifactTable(artifacts)) +
          section("2. Registered components", "Registered on the inference engine; may not have loaded a model yet.", registeredTable(registered)) +
          section("3. Loaded runtime models", "State comes from the running detector, not from the file system.", runtimeTable(runtime)) +
          section("4. Active inference providers", "Providers of loaded models: the set a scan can actually run.", providerTable(runtime)) +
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
      } catch (err) {
        el.innerHTML = U.errorState(err.message || "Could not load model status.");
      }
    },
  };
})();
