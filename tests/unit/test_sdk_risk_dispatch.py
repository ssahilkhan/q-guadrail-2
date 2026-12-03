"""The SDK's calculate_risk() must reach the real RiskAnalysisPlugin."""

from __future__ import annotations

from q_guardian.risk.plugin import RiskAnalysisPlugin
from q_guardian.sdk.guardian import Guardian


async def _run(data: dict) -> dict:
    guardian = Guardian()
    guardian.register_plugin(RiskAnalysisPlugin())
    await guardian.start()
    try:
        return await guardian.calculate_risk(data)
    finally:
        await guardian.shutdown()


async def test_calculate_risk_runs_the_risk_pipeline() -> None:
    results = await _run(
        {
            "predicted_label": "prompt_injection",
            "source_type": "rule",
            "confidence": 0.9,
            "risk_score": 0.95,
        }
    )

    outcome = results["risk-analysis"]
    assert outcome.success is True, outcome.error
    assert set(outcome.data) >= {"assessment", "decision", "action", "explanation"}
    assert 0.0 <= outcome.data["assessment"]["risk_score"] <= 1.0


async def test_calculate_risk_rejects_unrecognised_data_without_echoing_it() -> None:
    results = await _run({"prompt": "SENSITIVE-PROMPT-TEXT", "confidence": 7})

    outcome = results["risk-analysis"]
    assert outcome.success is False
    assert "predicted_label" in outcome.error.message
    assert "confidence" in outcome.error.message
    assert "SENSITIVE-PROMPT-TEXT" not in outcome.error.message
