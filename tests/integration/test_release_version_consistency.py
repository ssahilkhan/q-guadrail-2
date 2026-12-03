"""Release gate: every canonical version source must agree on one version.

The v2.0.0 release gates on a single source of truth. A forgotten source
(pyproject, package ``__version__``, ``APP_VERSION``, settings default, or
the live ``/api/v1/system/version`` payload) fails this module loudly.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from q_guardian.config.settings import get_settings
from q_guardian.core.constants import APP_VERSION

# JWT requests need a revocation store that answers (checks fail closed).
pytestmark = pytest.mark.usefixtures("in_memory_token_blocklist")

_REPO_ROOT = Path(__file__).resolve().parents[2]


def _pyproject_version() -> str:
    with open(_REPO_ROOT / "pyproject.toml", "rb") as f:
        project = tomllib.load(f)["project"]
    return project["version"]


@pytest.mark.parametrize(
    "source_name,getter",
    [
        ("pyproject.toml", _pyproject_version),
        (
            "package __version__",
            lambda: __import__("q_guardian", fromlist=["__version__"]).__version__,
        ),
        ("APP_VERSION constant", lambda: APP_VERSION),
        ("settings.app.version", lambda: get_settings().app.version),
    ],
)
def test_all_version_sources_agree(source_name: str, getter) -> None:
    assert getter() == _pyproject_version(), f"{source_name} drifted from pyproject.toml"


async def test_system_version_payload_matches_sources(authorized_client) -> None:
    response = await authorized_client.get("/api/v1/system/version")
    assert response.status_code == 200
    payload = response.json()["data"]
    expected = _pyproject_version()
    assert payload["version"] == expected
    assert payload["application"] == "Q-Guardian"
    assert payload["environment"] in {"development", "testing", "production"}


async def test_openapi_version_matches_sources(client) -> None:
    response = await client.get("/openapi.json")
    assert response.status_code == 200
    assert response.json()["info"]["version"] == _pyproject_version()
