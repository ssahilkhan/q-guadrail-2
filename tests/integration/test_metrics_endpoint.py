"""Integration tests for the /metrics endpoint (F-15 fix)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from q_guardian.api.metrics import reset_metrics

if TYPE_CHECKING:
    from httpx import AsyncClient


@pytest.fixture(autouse=True)
def _clean_registry() -> None:
    reset_metrics()


@pytest.fixture(autouse=True)
def _set_metrics_token(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set metrics token for all tests in this module."""
    monkeypatch.setenv("QGUARDIAN_METRICS_TOKEN", "test-metrics-token")


@pytest.mark.asyncio
class TestMetricsEndpoint:
    async def test_metrics_returns_200_text(self, client: AsyncClient) -> None:
        response = await client.get(
            "/metrics", headers={"Authorization": "Bearer test-metrics-token"}
        )
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/plain")

    async def test_metrics_exposes_uptime_gauge(self, client: AsyncClient) -> None:
        response = await client.get(
            "/metrics", headers={"Authorization": "Bearer test-metrics-token"}
        )
        assert "qg_process_uptime_seconds" in response.text

    async def test_metrics_counts_requests_via_middleware(
        self, authorized_client: AsyncClient
    ) -> None:
        await authorized_client.get("/api/v1/health")
        response = await authorized_client.get(
            "/metrics", headers={"Authorization": "Bearer test-metrics-token"}
        )
        assert (
            'qg_http_requests_total{method="GET",route="/api/v1/health",status="200"} 1'
            in response.text
        )

    async def test_metrics_hidden_from_openapi(self, client: AsyncClient) -> None:
        response = await client.get("/openapi.json")
        assert response.status_code == 200
        assert "/metrics" not in response.json()["paths"]


@pytest.mark.asyncio
class TestMetricsAccessControl:
    async def test_token_required_when_configured(
        self, client: AsyncClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("QGUARDIAN_METRICS_TOKEN", "s3cret-token")
        assert (await client.get("/metrics")).status_code == 401
        bad = await client.get("/metrics", headers={"Authorization": "Bearer nope"})
        assert bad.status_code == 401
        good = await client.get("/metrics", headers={"Authorization": "Bearer s3cret-token"})
        assert good.status_code == 200

    async def test_non_ascii_header_does_not_crash(
        self, client: AsyncClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("QGUARDIAN_METRICS_TOKEN", "s3cret-token")
        response = await client.get(
            "/metrics", headers={"Authorization": "Bearer café".encode("latin-1")}
        )
        assert response.status_code == 401

    async def test_production_without_token_is_refused(
        self, client: AsyncClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv("QGUARDIAN_METRICS_TOKEN", raising=False)
        monkeypatch.setenv("APP_ENVIRONMENT", "production")
        assert (await client.get("/metrics")).status_code == 403

    async def test_metrics_include_database_readiness(
        self, client: AsyncClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("QGUARDIAN_METRICS_TOKEN", "s3cret-token")

        async def healthy() -> dict[str, str]:
            return {"status": "healthy"}

        monkeypatch.setattr("q_guardian.api.app.check_database_health", healthy)
        response = await client.get("/metrics", headers={"Authorization": "Bearer s3cret-token"})
        assert response.status_code == 200
        assert "qg_database_ready 1" in response.text
