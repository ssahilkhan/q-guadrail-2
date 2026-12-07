"""SDK plugin exposing the ResponseCoordinator as interface ``response_engine`` (E7).

Registering it is opt-in; even then ``respond`` refuses unless the coordinator's config has
``enable_execution=True``, so the default stays decision-only/inactive.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from q_guardian.plugins.base import Plugin
from q_guardian.response.data import ResponseRequest

if TYPE_CHECKING:
    from q_guardian.framework.context import FrameworkContext
    from q_guardian.response.engine.coordinator import ResponseCoordinator


class ResponseEnginePlugin(Plugin):
    def __init__(self, coordinator: ResponseCoordinator) -> None:
        self._coordinator = coordinator

    @property
    def name(self) -> str:
        return "response-engine"

    @property
    def version(self) -> str:
        return "1.0.0"

    @property
    def interfaces(self) -> list[str]:
        return ["response_engine"]

    async def initialize(self, context: FrameworkContext) -> None:
        pass

    async def start(self) -> None:
        pass

    async def stop(self) -> None:
        pass

    async def respond(self, data: dict[str, Any]) -> dict[str, Any]:
        if not self._coordinator.enabled:
            raise RuntimeError("response execution is disabled (enable_execution=False)")
        result = self._coordinator.execute(ResponseRequest.model_validate(data))
        return {
            "action": result.action.value,
            "status": result.status.value,
            "steps_executed": result.steps_executed,
            "steps_failed": result.steps_failed,
        }
