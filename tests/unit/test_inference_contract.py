"""Canonical ML/QML/HYD inference contract: pure-logic tests with independent reference maths.

No model is loaded here. The contract builder is driven with hand-made detector metadata, and the
fusion numbers are checked against (a) arithmetic done by hand in the test and (b) the real
``WeightedVotingStrategy`` fed synthetic predictions, so the recomputation the API reports is not
verified against itself.
"""

from __future__ import annotations

import math
from typing import Any

import pytest

from q_guardian.quantum.fusion.prediction import ThreatPrediction
from q_guardian.quantum.fusion.strategies.weighted_voting import WeightedVotingStrategy
from q_guardian.security.detection_status import (
    ML_OPTIONAL_PROVIDER_FAILED,
    ML_QUANTUM_NOT_AVAILABLE,
    DetectionStatus,
    MLStatus,
    ProviderStatus,
)
from q_guardian.security.inference_contract import (
    FUSION_TOLERANCE,
    InferenceMode,
    build_inference_report,
    derive_executed_mode,
    provider_type,
    providers_for_mode,
)

WEIGHTS = {
    "rule-engine": 0.15,
    "isolation-forest": 0.10,
    "random-forest": 0.35,
    "xgboost": 0.25,
    "qsvm": 0.15,
}
SCORES = {
    "rule-engine": 0.0,
    "isolation-forest": 0.4,
    "random-forest": 0.2,
    "xgboost": 0.1,
    "qsvm": 0.7,
}
CLASSICAL = ["rule-engine", "isolation-forest", "random-forest", "xgboost"]


def _meta(
    *,
    valid: dict[str, float],
    failed: dict[str, str] | None = None,
    registered: list[str] | None = None,
    fused: float | None = None,
    extra_entries: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Detector metadata the way ``HybridEvaluatorPromptDetector`` reports it."""
    failed = failed or {}
    registered = registered or list(WEIGHTS)
    entries = [
        {
            "provider_id": pid,
            "is_valid": True,
            "execution_kind": "simulated" if pid == "qsvm" else "unknown",
            "backend": "local" if pid == "qsvm" else "",
            "is_hardware": False,
            "error": "",
        }
        for pid in valid
    ] + [
        {
            "provider_id": pid,
            "is_valid": False,
            "execution_kind": "unknown",
            "backend": "",
            "is_hardware": False,
            "error": err,
        }
        for pid, err in failed.items()
    ]
    entries += extra_entries or []
    total = sum(WEIGHTS[p] for p in valid)
    reference = sum(WEIGHTS[p] * s for p, s in valid.items()) / total if total else 0.0
    return {
        "status": "loaded",
        "model": "training_xgboost_fix/model",
        "providers": entries,
        "per_provider_scores": dict(valid),
        "configured_weights": {pid: WEIGHTS[pid] for pid in registered},
        "registered_providers": registered,
        "quantum_state": "active" if "qsvm" in registered else "absent",
        "fused_score": reference if fused is None else fused,
        "threshold": 0.5,
        "confidence": 1.0,
    }


def _report(
    meta: dict[str, Any] | None,
    *,
    requested: InferenceMode | None = None,
    detection: DetectionStatus | None = None,
    reported: bool = True,
    decision: str = "allow",
):
    return build_inference_report(
        requested=requested,
        detection=detection or DetectionStatus.build(MLStatus.AVAILABLE),
        detectors_meta={"hybrid-evaluator": meta} if meta is not None else {},
        decision=decision,
        decision_risk=0.0,
        findings_count=0,
        processing_time_ms=1.0,
        ml_risk_reported=reported,
    )


# ── mode selection ─────────────────────────────────────────────────────────────────────────────


class TestModeSelection:
    def test_ml_runs_only_classical_providers(self) -> None:
        assert providers_for_mode(InferenceMode.ML, list(WEIGHTS)) == CLASSICAL

    def test_qml_runs_only_the_quantum_provider(self) -> None:
        assert providers_for_mode(InferenceMode.QML, list(WEIGHTS)) == ["qsvm"]

    @pytest.mark.parametrize("mode", [None, InferenceMode.AUTO, InferenceMode.HYD])
    def test_auto_and_hyd_run_every_registered_provider(self, mode: InferenceMode | None) -> None:
        assert providers_for_mode(mode, list(WEIGHTS)) == list(WEIGHTS)

    def test_qml_on_a_classical_only_model_selects_nothing_rather_than_substituting(self) -> None:
        assert providers_for_mode(InferenceMode.QML, CLASSICAL) == []

    @pytest.mark.parametrize(
        ("contributing", "expected"),
        [
            (CLASSICAL, InferenceMode.ML),
            (["qsvm"], InferenceMode.QML),
            ([*CLASSICAL, "qsvm"], InferenceMode.HYD),
            (["rule-engine"], InferenceMode.ML),
            ([], None),
        ],
    )
    def test_executed_mode_is_derived_from_who_contributed(
        self, contributing: list[str], expected: InferenceMode | None
    ) -> None:
        assert derive_executed_mode(contributing) == expected

    def test_provider_types_are_stable_and_unknown_ids_are_not_guessed(self) -> None:
        assert provider_type("qsvm") == "quantum"
        assert provider_type("xgboost") == "classical_ml"
        assert provider_type("rule-engine") == "rule"
        assert provider_type("some-new-model") == "other"


# ── fusion: independent reference ──────────────────────────────────────────────────────────────


def _prediction(provider_id: str, threat: float) -> ThreatPrediction:
    return ThreatPrediction(
        provider_id=provider_id,
        predicted_label="threat" if threat >= 0.5 else "benign",
        confidence=max(threat, 1.0 - threat),
        probabilities={"threat": threat, "benign": 1.0 - threat},
        risk_score=threat,
        is_valid=True,
    )


class TestFusionReference:
    def test_recomputed_score_matches_hand_arithmetic(self) -> None:
        # 0.15*0 + 0.10*0.4 + 0.35*0.2 + 0.25*0.1 + 0.15*0.7 = 0.24 ; weights sum to 1.0
        report = _report(_meta(valid=SCORES, fused=0.24))
        assert report.fusion is not None
        assert report.fusion.recomputed_score == pytest.approx(0.24, abs=1e-9)
        assert report.fusion.reproducible is True
        assert sum(report.fusion.effective_weights.values()) == pytest.approx(1.0, abs=1e-5)

    def test_failed_provider_weights_are_renormalized_over_the_survivors(self) -> None:
        valid = {k: v for k, v in SCORES.items() if k != "qsvm"}
        # survivors weigh 0.85 in total: (0.04 + 0.07 + 0.025) / 0.85
        expected = (0.10 * 0.4 + 0.35 * 0.2 + 0.25 * 0.1) / 0.85
        report = _report(_meta(valid=valid, failed={"qsvm": "boom"}, fused=expected))
        assert report.fusion is not None
        assert report.fusion.recomputed_score == pytest.approx(expected, abs=1e-6)
        assert report.fusion.effective_weights["random-forest"] == pytest.approx(
            0.35 / 0.85, abs=1e-5
        )
        assert "qsvm" not in report.fusion.effective_weights
        assert report.fusion.excluded == ["qsvm"]

    def test_report_agrees_with_the_real_weighted_voting_strategy(self) -> None:
        predictions = [_prediction(pid, score) for pid, score in SCORES.items()]
        fused = WeightedVotingStrategy().fuse(predictions, weights=WEIGHTS)
        report = _report(_meta(valid=SCORES, fused=fused.risk_score))
        assert report.fusion is not None
        assert report.fusion.recomputed_score == pytest.approx(fused.risk_score, abs=1e-5)
        assert report.fusion.reproducible is True

    def test_report_agrees_with_the_strategy_after_a_provider_is_dropped(self) -> None:
        valid = {k: v for k, v in SCORES.items() if k not in {"qsvm", "xgboost"}}
        fused = WeightedVotingStrategy().fuse(
            [_prediction(pid, s) for pid, s in valid.items()], weights=WEIGHTS
        )
        report = _report(
            _meta(valid=valid, failed={"qsvm": "x", "xgboost": "y"}, fused=fused.risk_score)
        )
        assert report.fusion is not None
        assert report.fusion.recomputed_score == pytest.approx(fused.risk_score, abs=1e-5)

    def test_a_fused_score_that_does_not_follow_from_the_inputs_is_flagged(self) -> None:
        report = _report(_meta(valid=SCORES, fused=0.9))
        assert report.fusion is not None
        assert report.fusion.reproducible is False
        assert report.fusion.max_abs_difference > FUSION_TOLERANCE

    def test_scores_stay_inside_the_unit_interval(self) -> None:
        report = _report(_meta(valid=SCORES))
        for provider in report.providers:
            assert provider.score is None or 0.0 <= provider.score <= 1.0
        assert 0.0 <= report.risk.model_score <= 1.0


# ── never invent a result ──────────────────────────────────────────────────────────────────────


class TestNoInventedResults:
    def test_unavailable_inference_has_no_score_and_no_confidence(self) -> None:
        detection = DetectionStatus.build(MLStatus.UNAVAILABLE, ["ml_all_providers_failed"])
        meta = _meta(valid={}, failed=dict.fromkeys(WEIGHTS, "x"), fused=0.0)
        report = _report(meta, detection=detection, reported=False, decision="review")
        assert report.risk.model_score is None
        assert report.confidence.value is None
        assert report.mode.executed is None
        assert report.mode.fulfilled is False
        assert report.fusion is not None and report.fusion.fused_score is None
        assert all(p.score is None and not p.contributed for p in report.providers)

    def test_a_withheld_score_is_never_reported_even_if_the_metadata_carries_one(self) -> None:
        detection = DetectionStatus.build(MLStatus.UNAVAILABLE, ["ml_inference_error"])
        report = _report(_meta(valid=SCORES), detection=detection, reported=False)
        assert report.risk.model_score is None
        assert report.confidence.value is None

    @pytest.mark.parametrize("bad", [math.nan, math.inf, -0.1, 1.5, "n/a", None])
    def test_a_provider_with_a_non_finite_or_out_of_range_score_does_not_contribute(
        self, bad: Any
    ) -> None:
        meta = _meta(valid=SCORES)
        meta["per_provider_scores"] = {**SCORES, "xgboost": bad}
        report = _report(meta)
        xgb = next(p for p in report.providers if p.provider_id == "xgboost")
        assert xgb.contributed is False and xgb.score is None
        assert "xgboost" not in (report.fusion.effective_weights if report.fusion else {})

    def test_no_detector_means_no_providers_and_no_executed_mode(self) -> None:
        detection = DetectionStatus.build(MLStatus.DISABLED)
        report = _report(None, requested=InferenceMode.HYD, detection=detection, reported=False)
        assert report.providers == []
        assert report.mode.executed is None and report.mode.fulfilled is False
        assert report.detection["ml_status"] == "disabled"
        assert report.risk.model_score is None

    def test_missing_provider_entry_is_not_reported_as_a_score(self) -> None:
        meta = _meta(valid={k: v for k, v in SCORES.items() if k != "qsvm"})
        meta["providers"] = [e for e in meta["providers"] if e["provider_id"] != "qsvm"]
        report = _report(meta, requested=InferenceMode.HYD)
        q = next(p for p in report.providers if p.provider_id == "qsvm")
        assert q.score is None and q.contributed is False and q.attempted is False


# ── requested versus executed ──────────────────────────────────────────────────────────────────


class TestRequestedVersusExecuted:
    def test_hyd_with_every_provider_is_fulfilled(self) -> None:
        report = _report(_meta(valid=SCORES), requested=InferenceMode.HYD)
        assert report.mode.executed == InferenceMode.HYD and report.mode.fulfilled is True

    def test_ml_request_marks_the_quantum_provider_not_requested(self) -> None:
        valid = {k: v for k, v in SCORES.items() if k != "qsvm"}
        meta = _meta(valid=valid)  # qsvm registered but outside the ML run: no report entry
        report = _report(meta, requested=InferenceMode.ML)
        q = next(p for p in report.providers if p.provider_id == "qsvm")
        assert q.state == "not_requested" and q.attempted is False and q.executed is False
        assert report.mode.executed == InferenceMode.ML and report.mode.fulfilled is True

    def test_qml_request_marks_classical_providers_not_requested(self) -> None:
        meta = _meta(valid={"qsvm": 0.7}, fused=0.7)
        meta["providers"] = [e for e in meta["providers"] if e["provider_id"] == "qsvm"]
        report = _report(meta, requested=InferenceMode.QML)
        assert report.mode.executed == InferenceMode.QML and report.mode.fulfilled is True
        assert {p.state for p in report.providers if p.provider_id != "qsvm"} == {"not_requested"}
        assert report.fusion.effective_weights == {"qsvm": 1.0}

    def test_hyd_served_by_classical_only_reports_the_shortfall(self) -> None:
        valid = {k: v for k, v in SCORES.items() if k != "qsvm"}
        gap = {
            "provider_id": "qsvm",
            "is_valid": False,
            "execution_kind": "unknown",
            "backend": "",
            "is_hardware": False,
            "not_in_model": True,
            "reason_code": ML_QUANTUM_NOT_AVAILABLE,
            "error": "the loaded model was trained without a quantum provider",
        }
        detection = DetectionStatus.build(
            MLStatus.DEGRADED,
            [ML_QUANTUM_NOT_AVAILABLE],
            [
                ProviderStatus(
                    provider_id="qsvm", status="failed", reason_code=ML_QUANTUM_NOT_AVAILABLE
                )
            ],
            required_failed=False,
        )
        meta = _meta(valid=valid, registered=CLASSICAL, extra_entries=[gap])
        report = _report(meta, requested=InferenceMode.HYD, detection=detection)
        assert report.mode.requested == InferenceMode.HYD
        assert report.mode.executed == InferenceMode.ML
        assert report.mode.fulfilled is False
        assert report.mode.reason_codes == [ML_QUANTUM_NOT_AVAILABLE]
        q = next(p for p in report.providers if p.provider_id == "qsvm")
        assert q.state == "not_available" and q.attempted is False and q.score is None
        assert q.reason_code == ML_QUANTUM_NOT_AVAILABLE

    def test_failed_optional_provider_is_attempted_not_contributing_and_coded(self) -> None:
        valid = {k: v for k, v in SCORES.items() if k != "qsvm"}
        meta = _meta(valid=valid, failed={"qsvm": "simulator exploded"})
        report = _report(meta, requested=InferenceMode.HYD)
        q = next(p for p in report.providers if p.provider_id == "qsvm")
        assert q.state == "failed" and q.attempted is True and q.succeeded is False
        assert q.contributed is False and q.score is None
        assert q.reason_code == ML_OPTIONAL_PROVIDER_FAILED
        assert report.mode.executed == InferenceMode.ML and report.mode.fulfilled is False

    def test_auto_request_is_fulfilled_by_whatever_ran(self) -> None:
        valid = {k: v for k, v in SCORES.items() if k != "qsvm"}
        report = _report(_meta(valid=valid, registered=CLASSICAL), requested=None)
        assert report.mode.requested == InferenceMode.AUTO
        assert report.mode.executed == InferenceMode.ML and report.mode.fulfilled is True

    def test_classical_providers_say_they_are_classical_not_blank(self) -> None:
        report = _report(_meta(valid=SCORES))
        by_id = {p.provider_id: p for p in report.providers}
        assert by_id["xgboost"].execution_kind == "classical"
        assert by_id["qsvm"].execution_kind == "simulated" and by_id["qsvm"].is_hardware is False


# ── risk and confidence have different meanings ────────────────────────────────────────────────


class TestScoreSemantics:
    def test_decision_risk_and_model_score_are_separate_fields(self) -> None:
        report = build_inference_report(
            requested=None,
            detection=DetectionStatus.build(MLStatus.AVAILABLE),
            detectors_meta={"hybrid-evaluator": _meta(valid=SCORES, fused=0.24)},
            decision="allow",
            decision_risk=0.0,
            findings_count=0,
            processing_time_ms=2.0,
            ml_risk_reported=True,
        )
        assert report.risk.score == 0.0  # no finding, so the decision risk is zero ...
        assert report.risk.model_score == pytest.approx(0.24)  # ... while the model saw 0.24
        assert "finding" in report.risk.decision_score_meaning
        assert "soft-vote" in report.risk.model_score_meaning

    def test_confidence_is_labelled_uncalibrated_and_names_its_basis(self) -> None:
        report = _report(_meta(valid=SCORES))
        assert report.confidence.kind == "ensemble_agreement_uncalibrated"
        assert report.confidence.basis == list(SCORES)
        assert 0.0 <= report.confidence.value <= 1.0

    def test_report_round_trips_through_json(self) -> None:
        report = _report(_meta(valid=SCORES), requested=InferenceMode.HYD)
        dumped = report.model_dump(mode="json")
        assert dumped["mode"]["requested"] == "hyd"
        assert dumped["contract_version"] == "1.0"
        assert type(report).model_validate(dumped) == report
