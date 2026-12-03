"""F-09 (step/playbook timeouts) and F-10 (request-id idempotency) regression tests."""

from __future__ import annotations

import time

from q_guardian.response import ResponseEngine
from q_guardian.response.data import (
    PlaybookDefinition,
    PlaybookStep,
    PolicyDecision,
    ResponseRequest,
)
from q_guardian.response.engine.orchestration_engine import OrchestrationEngine
from q_guardian.response.enums import FailureStrategy, ResponseAction, ResponseStatus, StepStatus


def _slow(seconds: float):
    def handler(step: PlaybookStep, context: dict) -> str:
        time.sleep(seconds)
        return "done"

    return handler


def _engine(handler) -> OrchestrationEngine:
    engine = OrchestrationEngine()
    engine.register_handler("action", handler)
    return engine


class TestStepTimeout:
    def test_slow_step_times_out_and_stops(self) -> None:
        pb = PlaybookDefinition(
            name="t",
            steps=[
                PlaybookStep(step_id="a", name="a", timeout_seconds=0.1),
                PlaybookStep(step_id="b", name="b"),
            ],
        )
        started = time.monotonic()
        result = _engine(_slow(1.0)).execute_playbook(pb, {})
        assert time.monotonic() - started < 0.8
        assert result.status == ResponseStatus.FAILED
        assert [r.status for r in result.step_results] == [StepStatus.TIMED_OUT]
        assert "timed out" in result.step_results[0].error

    def test_fast_step_unaffected(self) -> None:
        pb = PlaybookDefinition(name="t", steps=[PlaybookStep(name="a", timeout_seconds=1.0)])
        result = _engine(_slow(0.0)).execute_playbook(pb, {})
        assert result.status == ResponseStatus.COMPLETED

    def test_skip_strategy_continues_after_timeout(self) -> None:
        pb = PlaybookDefinition(
            name="t",
            steps=[
                PlaybookStep(
                    step_id="a",
                    name="a",
                    timeout_seconds=0.05,
                    failure_strategy=FailureStrategy.SKIP,
                ),
                PlaybookStep(step_id="b", name="b", timeout_seconds=1.0),
            ],
        )
        calls = []

        def handler(step: PlaybookStep, context: dict) -> str:
            calls.append(step.step_id)
            if step.step_id == "a":
                time.sleep(0.5)
            return "ok"

        result = _engine(handler).execute_playbook(pb, {})
        assert result.status == ResponseStatus.PARTIAL
        assert result.step_results[0].status == StepStatus.TIMED_OUT
        assert result.step_results[1].status == StepStatus.COMPLETED


class TestPlaybookTimeout:
    def test_budget_exhausted_halts_remaining_steps(self) -> None:
        pb = PlaybookDefinition(
            name="t",
            timeout_seconds=0.15,
            steps=[
                PlaybookStep(
                    step_id="a",
                    name="a",
                    timeout_seconds=5.0,
                    failure_strategy=FailureStrategy.SKIP,
                ),
                PlaybookStep(step_id="b", name="b", timeout_seconds=5.0),
            ],
        )
        result = _engine(_slow(0.3)).execute_playbook(pb, {})
        assert result.status == ResponseStatus.TIMED_OUT
        assert result.step_results[0].status == StepStatus.TIMED_OUT  # clamped to the budget
        assert all(
            r.step_id != "b" or r.status == StepStatus.TIMED_OUT for r in result.step_results
        )


def _req(rid: str, action: str, outcome: str = "x") -> ResponseRequest:
    return ResponseRequest(
        request_id=rid,
        policy_decision=PolicyDecision(action=action, outcome=outcome, risk_score=0.5),
    )


class TestIdempotency:
    def test_replay_returns_original_result(self) -> None:
        engine = ResponseEngine()
        first = engine.process(_req("r1", "block"))
        assert engine.process(_req("r1", "block")) is first

    def test_reused_id_with_different_decision_is_not_served_stale(self) -> None:
        engine = ResponseEngine()
        assert engine.process(_req("r1", "allow")).action == ResponseAction.ALLOW
        assert engine.process(_req("r1", "block")).action == ResponseAction.BLOCK

    def test_cache_is_bounded(self, monkeypatch) -> None:
        from q_guardian.response.engine import response_engine as mod

        monkeypatch.setattr(mod, "_MAX_IDEMPOTENCY_ENTRIES", 3)
        engine = ResponseEngine()
        for i in range(10):
            engine.process(_req(f"r{i}", "allow"))
        assert len(engine._idempotency_cache) == 3
