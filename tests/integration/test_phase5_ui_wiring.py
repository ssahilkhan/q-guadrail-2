"""Phase 5: Security and Threat console views are wired end-to-end.

These are source-contract tests (the console is a dependency-free SPA served as
static assets). They verify that each Phase 5 view is loaded by the shell,
reachable from the navigation, backed by a real API client endpoint, and
consumes the same payload fields the backend returns.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from httpx import AsyncClient

pytestmark = pytest.mark.usefixtures("in_memory_token_blocklist")

SECURITY_DASHBOARD_PATH = "/api/v1/security/dashboard"


async def _asset(client: AsyncClient, path: str) -> str:
    response = await client.get(path)
    assert response.status_code == 200, response.text
    return response.text


@pytest.mark.asyncio
class TestSecurityViewWiring:
    """The Security Dashboard view must be reachable and real."""

    async def test_script_loaded(self, client: AsyncClient) -> None:
        html = await _asset(client, "/ui/index.html")
        assert "js/views/security.js" in html

    async def test_navigation_entry(self, client: AsyncClient) -> None:
        shell = await _asset(client, "/ui/js/console.js")
        assert 'id: "security"' in shell
        assert "security:" in shell

    async def test_api_client_endpoint(self, client: AsyncClient) -> None:
        source = await _asset(client, "/ui/js/api.js")
        assert "securityDashboard:" in source
        assert SECURITY_DASHBOARD_PATH in source

    async def test_view_consumes_real_payload(self, client: AsyncClient) -> None:
        view = await _asset(client, "/ui/js/views/security.js")
        assert "QG.views.security" in view
        assert "api.endpoints.securityDashboard" in view
        for field in (
            "posture",
            "threats",
            "risk_distribution",
            "system_health",
            "recent_security_events",
        ):
            assert field in view, f"security view does not render {field}"

    async def test_severity_width_is_not_not_a_number(self, client: AsyncClient) -> None:
        """The severity bar must guard against a zero-finding division."""
        view = await _asset(client, "/ui/js/views/security.js")
        assert "findingTotal > 0" in view
        assert "count / findingTotal" in view

    async def test_retry_action_present(self, client: AsyncClient) -> None:
        view = await _asset(client, "/ui/js/views/security.js")
        assert 'id="refreshSecurity"' in view
        assert "Retry" in view

    async def test_decision_widths_use_the_final_total(self, client: AsyncClient) -> None:
        """Percentages must divide by the total, not a running subtotal."""
        view = await _asset(client, "/ui/js/views/security.js")
        assert "entries.reduce" in view
        assert "count / total" in view


@pytest.mark.asyncio
class TestThreatsViewWiring:
    """The Threat Monitoring view must read the persisted analysis history."""

    async def test_script_loaded(self, client: AsyncClient) -> None:
        html = await _asset(client, "/ui/index.html")
        assert "js/views/threats.js" in html

    async def test_navigation_entry(self, client: AsyncClient) -> None:
        shell = await _asset(client, "/ui/js/console.js")
        assert 'id: "threats"' in shell
        assert "threats:" in shell

    async def test_view_consumes_analysis_history(self, client: AsyncClient) -> None:
        view = await _asset(client, "/ui/js/views/threats.js")
        assert "QG.views.threats" in view
        assert "api.endpoints.analysis" in view
        assert "var LIST_LIMIT = 200;" in view
        assert '"?limit=" + LIST_LIMIT' in view

    async def test_filters_and_sorting(self, client: AsyncClient) -> None:
        view = await _asset(client, "/ui/js/views/threats.js")
        assert "data-severity" in view
        assert "data-decision" in view
        assert "highest_risk" in view
        assert "most_findings" in view

    async def test_search_does_not_rebuild_page(self, client: AsyncClient) -> None:
        """Typing in the search box updates only the list (keeps focus)."""
        view = await _asset(client, "/ui/js/views/threats.js")
        assert "function updateList" in view
        assert "state.query = searchInput.value;" in view
        assert "searchInput.value;\n          updateList();" in view.replace("\r", "")

    async def test_search_text_survives_sort_and_chip_renders(self, client: AsyncClient) -> None:
        view = (await _asset(client, "/ui/js/views/threats.js")).replace("\r", "")
        assert 'value="' in view
        assert "U.esc(state.query)" in view
        assert "syncControls();\n          updateList();" in view
        assert "state.sort = sortSelect.value;\n          syncControls();" in view
        assert "render();\n        });\n\n        el.querySelectorAll" not in view

    async def test_error_state_offers_retry(self, client: AsyncClient) -> None:
        view = await _asset(client, "/ui/js/views/threats.js")
        assert "function renderError" in view
        assert 'id="retryThreats"' in view
        assert 'retry.addEventListener("click", refresh)' in view.replace("'", '"')
