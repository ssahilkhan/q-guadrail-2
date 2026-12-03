"""Static checks for the production deployment surface."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def test_render_uses_readiness_and_enforced_authorization() -> None:
    render = _read("render.yaml")
    assert "healthCheckPath: /api/v1/ready" in render
    assert "key: AUTHZ_MODE\n        value: enforce" in render
    assert "value: report" not in render
    assert "QGUARDIAN_METRICS_TOKEN" in render


def test_dockerfile_uses_readiness_and_runtime_only_stage() -> None:
    dockerfile = _read("docker/Dockerfile")
    assert "FROM python:3.12-slim AS builder" in dockerfile
    assert "FROM python:3.12-slim AS runtime" in dockerfile
    assert "requirements-runtime.txt" in dockerfile
    assert "/api/v1/ready" in dockerfile
    assert "USER appuser" in dockerfile


def test_runtime_requirements_exclude_test_and_quality_tools() -> None:
    runtime = _read("requirements-runtime.txt")
    assert "fastapi==" in runtime
    assert "pytest" not in runtime
    assert "ruff" not in runtime
    assert "mypy" not in runtime


def test_production_compose_has_no_public_mongo_or_demo_credentials() -> None:
    compose = _read("docker-compose.prod.yml")
    assert "AUTHZ_MODE: enforce" in compose
    assert "/api/v1/ready" in compose
    assert 'command: ["--auth"]' in compose
    assert "27017:27017" not in compose
    assert "Dp5gn8RlBG" not in compose
    assert "MONGO_INITDB_ROOT_PASSWORD" in compose


def test_env_example_defaults_to_enforced_authorization() -> None:
    example = _read(".env.example")
    assert "AUTHZ_MODE=enforce" in example
    assert "ALLOWED_HOSTS=" in example
    assert "QGUARDIAN_METRICS_TOKEN" in example


def test_production_env_example_has_no_demo_password_hash() -> None:
    example = _read(".env.production.example")
    assert "Dp5gn8RlBG" not in example
    assert "SECRET_KEY=replace-with-a-long-random-secret" in example
    assert "ALLOWED_HOSTS=" in example


def test_development_compose_waits_for_readiness() -> None:
    compose = _read("docker-compose.yml")
    assert "/api/v1/ready" in compose
