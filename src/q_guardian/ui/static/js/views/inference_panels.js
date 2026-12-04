/* Q-Guardian Console — shared inference panels.
 * Renders the canonical ML / QML / HYD inference report (`item.inference`) returned by
 * POST /api/v1/analysis/scan and GET /api/v1/analysis/{id}. Every value shown here comes from
 * that report: nothing is inferred from a score, and a record without a report is labelled as
 * such instead of being reconstructed. Pure functions returning HTML strings.
 */
(function () {
  "use strict";

  var QG = window.QG || (window.QG = {});
  var U = QG.ui;

  var MODE_LABELS = {
    auto: "Auto (every provider the model has)",
    ml: "ML (classical providers)",
    qml: "QML (quantum provider only)",
    hyd: "HYD (classical + quantum fused)",
  };

  var STATUS_TONES = {
    available: "success",
    degraded: "warn",
    unavailable: "block",
    disabled: "low",
    not_configured: "neutral",
    unknown: "neutral",
  };

  var STATUS_TEXT = {
    available: "ML ran and every expected provider contributed.",
    degraded: "ML ran, but at least one expected provider did not contribute.",
    unavailable: "ML was expected but produced no valid inference. No score is reported.",
    disabled: "ML is switched off on purpose. This is not a failure.",
    not_configured: "No ML detector is registered (rule-based scan).",
    unknown: "This record was stored before availability reporting existed.",
  };

  var REASON_TEXT = {
    ml_model_not_found: "Model artifact not found",
    ml_model_integrity_failed: "Model artifact failed its integrity check",
    ml_model_load_failed: "Model artifact could not be loaded",
    ml_detector_not_registered: "No ML detector registered",
    ml_detector_error: "The ML detector crashed",
    ml_classifier_error: "A classifier failed",
    ml_all_providers_failed: "Every provider failed",
    ml_provider_failed: "A required provider failed",
    ml_optional_provider_failed: "The optional quantum provider failed",
    ml_inference_error: "Inference raised an error",
    ml_quantum_not_available: "The loaded model has no usable quantum provider",
    qml_not_available: "QML was requested but no quantum provider is available",
    quantum_backend_unavailable: "The requested quantum backend is not available; nothing else was substituted",
    quantum_backend_unsupported: "The requested quantum backend cannot run this model",
  };

  var BACKEND_LABELS = {
    auto: "Auto (the backend the model was built with)",
    "local-simulator": "Local simulator",
    "qiskit-aer": "Qiskit Aer simulator",
    pennylane: "PennyLane simulator",
  };

  function backendLabel(id) {
    if (!id) return "none";
    return BACKEND_LABELS[id] || String(id);
  }

  function quantumProvider(inference) {
    return (inference.providers || []).filter(function (p) {
      return p.provider_type === "quantum";
    })[0];
  }

  /* The backend that actually ran the quantum provider, or "" if none did. */
  function ranOn(inference) {
    var q = quantumProvider(inference || {});
    return q && q.executed ? q.backend_id || q.backend || "" : "";
  }

  var PROVIDER_STATE_TONES = {
    contributed: "success",
    failed: "block",
    not_requested: "low",
    not_available: "warn",
  };

  function modeLabel(mode) {
    if (!mode) return "none";
    return MODE_LABELS[mode] || String(mode);
  }

  function availabilityBadge(status) {
    var key = String(status || "unknown").toLowerCase();
    return U.badge(key.replace(/_/g, " "), STATUS_TONES[key] || "neutral");
  }

  function yesNo(value) {
    return value ? "yes" : "no";
  }

  function num(value, digits) {
    if (value == null || isNaN(value)) return "—";
    return Number(value).toFixed(digits == null ? 4 : digits);
  }

  function reasonChips(codes) {
    if (!codes || !codes.length) return '<span class="text-dim">none</span>';
    return codes
      .map(function (code) {
        return (
          '<span title="' + U.esc(REASON_TEXT[code] || code) + '">' + U.badge(code, "neutral") + "</span>"
        );
      })
      .join(" ");
  }

  function reasonSentences(codes) {
    return (codes || []).map(function (code) {
      return REASON_TEXT[code] || code;
    });
  }

  /* ---- Cards --------------------------------------------------------- */

  function card(title, sub, body) {
    return (
      '<div class="card"><div class="card-head"><div><div class="card-title">' + U.text(title) +
      "</div>" + (sub ? '<div class="card-sub">' + U.text(sub) + "</div>" : "") +
      "</div></div>" + body + "</div>"
    );
  }

  function modeCard(inference) {
    var mode = inference.mode || {};
    var rows = [
      { label: "Requested mode", value: modeLabel(mode.requested) },
      { label: "Executed mode", value: modeLabel(mode.executed) },
      {
        label: "Request fulfilled",
        html: U.badge(mode.fulfilled ? "yes" : "no", mode.fulfilled ? "success" : "warn"),
      },
    ];
    var q = quantumProvider(inference);
    if (mode.requested !== "ml") {
      rows.push({ label: "Requested quantum backend", value: backendLabel(mode.requested_backend || "auto") });
      rows.push({
        label: "Quantum backend that ran",
        value: q ? (ranOn(inference) ? backendLabel(ranOn(inference)) + " (not quantum hardware)" : "none ran") : "no quantum provider took part",
      });
    }
    var body = U.keyValue(rows);
    if (!mode.fulfilled) {
      var why = reasonSentences(mode.reason_codes).join("; ");
      body +=
        U.note(
          "The executed mode differs from the requested one" +
            (why ? ": " + why + "." : ".") +
            (mode.executed ? "" : " No provider produced a valid result.")
        );
    }
    return card("Inference mode", "Requested versus what actually ran", body);
  }

  function availabilityCard(inference, item) {
    var detection = inference.detection || (item && item.detection) || {};
    var status = detection.ml_status || (item && item.ml_status) || "unknown";
    var rows = [
      { label: "Status", html: availabilityBadge(status) },
      { label: "Meaning", value: STATUS_TEXT[status] || "" },
      { label: "Degraded", html: U.badge(yesNo(detection.degraded), detection.degraded ? "warn" : "success") },
      { label: "Reason codes", html: reasonChips(detection.reason_codes) },
      { label: "Detection layers", value: detection.detection_mode || "—", mono: true },
    ];
    return card("Detection availability", "Whether ML really ran for this scan", U.keyValue(rows));
  }

  function decisionCard(inference, item) {
    var risk = inference.risk || {};
    var confidence = inference.confidence || {};
    var policy = inference.policy || {};
    var payload = (item && item.payload) || {};
    var evaluation = policy.policy_evaluation || null;
    var policyText = "none applied";
    if (policy.degraded_policy_applied && policy.degraded_policy_applied.indexOf("none") !== 0) {
      policyText = "degraded-detection policy: " + policy.degraded_policy_applied +
        (policy.decision_floor ? " (floor " + policy.decision_floor + ")" : "");
    } else if (policy.degraded_policy_applied) {
      policyText = "degraded-detection policy: " + policy.degraded_policy_applied;
    }
    var rows = [
      { label: "Decision", html: U.decisionBadge(inference.decision) },
      {
        label: "Decision risk",
        value: num(risk.score) + " (from findings: severity-weighted confidence)",
        mono: true,
      },
      {
        label: "Model score",
        value:
          risk.model_score == null
            ? "— no valid inference, so no score is reported"
            : num(risk.model_score) + " (fused threat probability of the contributing providers)",
        mono: true,
      },
      {
        label: "Confidence",
        value:
          confidence.value == null
            ? "—"
            : num(confidence.value) + " (provider agreement; an uncalibrated estimate, not a probability)",
        mono: true,
      },
      { label: "Policy applied", value: policyText },
    ];
    if (evaluation && evaluation.action) {
      rows.push({
        label: "Policy engine",
        value: String(evaluation.policy_name || evaluation.policy_id || "policy") + " → " + evaluation.action +
          (policy.policy_override ? " (raised the decision)" : " (no change)"),
      });
    } else if (evaluation && evaluation.status) {
      rows.push({ label: "Policy engine", value: String(evaluation.status).replace(/_/g, " ") });
    }
    if (payload.recommendation) rows.push({ label: "Explanation", value: payload.recommendation });
    return card("Security decision", "Decision, risk and confidence are different quantities", U.keyValue(rows));
  }

  function providerCard(inference) {
    var providers = inference.providers || [];
    var rows = providers.map(function (p) {
      var weight =
        p.weight == null
          ? "—"
          : num(p.weight, 2) + (p.effective_weight != null ? " → " + num(p.effective_weight, 3) : "");
      var how = p.execution_kind
        ? p.execution_kind + (p.backend_id || p.backend ? " / " + (p.backend_id || p.backend) : "")
        : "—";
      return [
        { value: p.provider_id, cls: "cell-strong" },
        p.provider_type,
        { html: U.badge(String(p.state).replace(/_/g, " "), PROVIDER_STATE_TONES[p.state] || "neutral") },
        yesNo(p.attempted),
        yesNo(p.executed),
        { value: p.score == null ? "—" : num(p.score), cls: "cell-mono" },
        { value: weight, cls: "cell-mono" },
        yesNo(p.contributed),
        how,
        { value: p.reason_code || "", cls: "cell-mono" },
      ];
    });
    var body = rows.length
      ? U.table(
          ["Provider", "Type", "State", "Attempted", "Executed", "Score", "Weight → used", "Contributed", "Run on", "Reason"],
          rows
        )
      : U.emptyState("No provider ran for this scan.");
    return card(
      "Provider participation",
      "Weight → used is the configured weight, then its share after excluded providers are removed",
      body
    );
  }

  function fusionCard(inference) {
    var fusion = inference.fusion;
    if (!fusion || fusion.fused_score == null) {
      return card("Fusion", "", U.emptyState("No fused score: no provider contributed a valid result."));
    }
    var rows = [
      { label: "Strategy", value: fusion.strategy },
      { label: "Fused score", value: num(fusion.fused_score, 6), mono: true },
      { label: "Recomputed from provider scores", value: num(fusion.recomputed_score, 6), mono: true },
      {
        label: "Reproducible",
        html: U.badge(
          fusion.reproducible ? "yes" : "no",
          fusion.reproducible ? "success" : "block"
        ),
      },
      { label: "Threshold", value: fusion.threshold == null ? "—" : num(fusion.threshold, 2), mono: true },
      {
        label: "Excluded providers",
        value: (fusion.excluded || []).length ? fusion.excluded.join(", ") : "none",
      },
    ];
    return card("Fusion", "Weighted soft vote; recomputed independently as sum(weight x score)", U.keyValue(rows));
  }

  function quantumCard(inference) {
    var q = (inference.providers || []).filter(function (p) {
      return p.provider_type === "quantum";
    })[0];
    var model = inference.model || {};
    var rows = [
      { label: "Quantum in loaded model", value: model.quantum_state || "unknown" },
    ];
    if (!q) {
      rows.push({ label: "In this scan", value: "no quantum provider took part" });
    } else {
      rows.push({ label: "In this scan", html: U.badge(String(q.state).replace(/_/g, " "), PROVIDER_STATE_TONES[q.state] || "neutral") });
      rows.push({ label: "Executed", value: yesNo(q.executed) });
      rows.push({ label: "Contributed to the score", value: yesNo(q.contributed) });
      rows.push({
        label: "Run on",
        value: !q.executed
          ? "did not run"
          : (q.execution_kind || "unknown") + (q.backend_id || q.backend ? " / " + (q.backend_id || q.backend) : "") +
            (q.is_hardware ? " (real hardware)" : " (not quantum hardware)"),
      });
      var asked = (inference.mode || {}).requested_backend || "auto";
      rows.push({
        label: "Backend requested",
        value: backendLabel(asked) + (asked !== "auto" && q.executed && ranOn(inference) !== asked ? " — differs from what ran" : ""),
      });
      if (q.reason_code) rows.push({ label: "Reason", html: reasonChips([q.reason_code]) });
    }
    return card("Quantum status", "Participation in this scan, not backend capability", U.keyValue(rows));
  }

  function legacyNote(item) {
    var status = (item && item.ml_status) || "unknown";
    return card(
      "Inference report",
      "",
      U.note("This record was stored before the inference report existed, so per-provider participation was not recorded and is not reconstructed here.") +
        U.keyValue([{ label: "Detection availability", html: availabilityBadge(status) }])
    );
  }

  /* One-sentence outcome: success, degraded (asked for more than ran) or unavailable. */
  function outcomeCard(inference, item) {
    var mode = inference.mode || {};
    var detection = inference.detection || (item && item.detection) || {};
    var status = detection.ml_status || "unknown";
    var asked = String(mode.requested || "auto").toUpperCase();
    var ran = mode.executed ? String(mode.executed).toUpperCase() : null;
    var backend = ranOn(inference);
    var text;
    var tone;
    if (status === "unavailable" || !ran) {
      tone = "block";
      text = "Unavailable: no provider produced a valid result, so no model score is reported. Decision " +
        String(inference.decision || "").toUpperCase() + " follows the degraded-detection policy, not a model verdict." +
        (mode.reason_codes && mode.reason_codes.length ? " Reason: " + reasonSentences(mode.reason_codes).join("; ") + "." : "");
    } else if (!mode.fulfilled || status === "degraded") {
      tone = "warn";
      text = "Degraded: asked for " + asked + ", ran " + ran + "." +
        (mode.reason_codes && mode.reason_codes.length ? " " + reasonSentences(mode.reason_codes).join("; ") + "." : "");
    } else {
      tone = "success";
      text = "Success: " + ran + " ran as requested" +
        (backend ? ", quantum on " + backendLabel(backend) + " (not quantum hardware)" : "") + ".";
    }
    var label = { success: "success", warn: "degraded", block: "unavailable" }[tone];
    return (
      '<div class="card" id="inferenceOutcome" data-outcome="' + label + '">' +
      '<div class="row">' + U.badge(label, tone) + " <span>" + U.text(text) + "</span></div></div>"
    );
  }

  /* Compact cells for list pages. */
  function providersSummary(item) {
    var inference = item && item.inference;
    if (!inference) return "not recorded";
    var all = (inference.providers || []).filter(function (p) {
      return p.state !== "not_requested";
    });
    var ok = all.filter(function (p) {
      return p.contributed;
    });
    return ok.length + " / " + all.length + " contributed";
  }

  function backendSummary(item) {
    var inference = item && item.inference;
    if (!inference) return "not recorded";
    return ranOn(inference) ? backendLabel(ranOn(inference)) : "—";
  }

  /* All panels for one analysis item. */
  function render(item) {
    var inference = item && item.inference;
    if (!inference) return legacyNote(item);
    return (
      outcomeCard(inference, item) +
      modeCard(inference) +
      decisionCard(inference, item) +
      availabilityCard(inference, item) +
      providerCard(inference) +
      fusionCard(inference) +
      quantumCard(inference)
    );
  }

  /* Mode selector markup used by the scanner form. */
  function modeSelect() {
    var options = ["auto", "ml", "qml", "hyd"]
      .map(function (key) {
        return '<option value="' + U.esc(key) + '">' + U.text(MODE_LABELS[key]) + "</option>";
      })
      .join("");
    return (
      '<div class="field"><label for="scanMode">Inference mode</label>' +
      '<select id="scanMode">' + options + "</select></div>"
    );
  }

  /* Backend selector. `capabilities` (from /console/models quantum.scan_backends) marks
   * backends whose SDK is missing; they stay selectable so the scan reports "unavailable"
   * explicitly instead of the UI hiding the choice. */
  function backendSelect(capabilities) {
    var caps = {};
    (capabilities || []).forEach(function (c) {
      caps[c.id] = c;
    });
    var options = ["auto", "local-simulator", "qiskit-aer", "pennylane"]
      .map(function (key) {
        var c = caps[key];
        var suffix = c && !c.available ? " — SDK not installed (will report unavailable)" : "";
        return '<option value="' + U.esc(key) + '">' + U.text(BACKEND_LABELS[key] + suffix) + "</option>";
      })
      .join("");
    return (
      '<div class="field"><label for="scanBackend">Quantum backend</label>' +
      '<select id="scanBackend">' + options + "</select>" +
      '<div class="hint" id="scanBackendHint">Used only when the quantum provider runs (QML, HYD, Auto). ' +
      "An explicit choice is never replaced by another backend. All backends are simulators; none is quantum hardware.</div></div>"
    );
  }

  QG.inference = {
    render: render,
    backendSelect: backendSelect,
    backendLabel: backendLabel,
    ranOn: ranOn,
    providersSummary: providersSummary,
    backendSummary: backendSummary,
    modeSelect: modeSelect,
    modeLabel: modeLabel,
    availabilityBadge: availabilityBadge,
    reasonChips: reasonChips,
    reasonText: REASON_TEXT,
  };
})();
