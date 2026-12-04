"""Application configuration using pydantic-settings.

Reads environment variables from .env files and supports
multiple environment profiles (development, testing, production).
"""

from __future__ import annotations

import ipaddress
import os
from enum import StrEnum
from functools import lru_cache
from typing import Any, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# NOTE: no global ``load_dotenv()`` here. ``AUTH_USERS`` / ``API_KEYS`` are read through
# ``q_guardian.secret_management`` (see ``secret_management/wiring.py``), which resolves the
# environment first and ``.env`` second *without* copying every ``.env`` entry into
# ``os.environ``. A process-wide ``load_dotenv()`` would make the whole file visible to every
# library and subprocess.


class Environment(StrEnum):
    """Supported application environments."""

    DEVELOPMENT = "development"
    TESTING = "testing"
    PRODUCTION = "production"


_PRODUCTION_ENV_VARS = ("APP_ENVIRONMENT", "ENVIRONMENT")
_PRODUCTION_JWT_ALGORITHMS = frozenset({"HS256", "HS384", "HS512"})


def is_production_environment() -> bool:
    """Return whether the runtime selects the production environment.

    ``AppSettings`` reads ``APP_ENVIRONMENT`` (prefix-based), while
    legacy code paths read bare ``ENVIRONMENT``. Treat either signalling
    production as production so security hardening (e.g. rejecting the
    placeholder secret key) can never be silently bypassed by setting
    only one of the two variables.

    Returns:
        True when either variable is set to ``production``.
    """
    return any(
        os.getenv(name, "").strip().lower() == Environment.PRODUCTION.value
        for name in _PRODUCTION_ENV_VARS
    )


class AppSettings(BaseSettings):
    """General application settings."""

    model_config = SettingsConfigDict(
        env_prefix="APP_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    name: str = Field(default="Q-Guardian", description="Application name")
    version: str = Field(default="2.0.0", description="Application version")
    environment: Environment = Field(
        default=Environment.DEVELOPMENT, description="Runtime environment"
    )
    debug: bool = Field(default=True, description="Enable debug mode")
    host: str = Field(default="0.0.0.0", description="Server host")
    port: int = Field(default=8000, description="Server port")
    log_level: str = Field(default="INFO", description="Logging level")
    log_dir: str = Field(default="logs", description="Log file directory")

    @model_validator(mode="after")
    def require_debug_disabled_in_production(self) -> AppSettings:
        """Refuse to start production with debug mode enabled."""
        if (
            self.environment == Environment.PRODUCTION or is_production_environment()
        ) and self.debug:
            msg = "DEBUG must be false in production"
            raise ValueError(msg)
        return self

    @property
    def is_development(self) -> bool:
        """Check if running in development mode."""
        return self.environment == Environment.DEVELOPMENT

    @property
    def is_testing(self) -> bool:
        """Check if running in testing mode."""
        return self.environment == Environment.TESTING

    @property
    def is_production(self) -> bool:
        """Check if running in production mode."""
        return self.environment == Environment.PRODUCTION


class DatabaseSettings(BaseSettings):
    """MongoDB database configuration."""

    model_config = SettingsConfigDict(
        env_prefix="MONGODB_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        hide_input_in_errors=True,
    )

    url: str = Field(
        default="mongodb://localhost:27017", description="MongoDB connection URL", repr=False
    )
    database: str = Field(default="q_guardian", description="Database name")
    min_pool_size: int = Field(default=1, description="Minimum connection pool size")
    max_pool_size: int = Field(default=10, description="Maximum connection pool size")
    timeout_ms: int = Field(default=5000, description="Connection timeout in milliseconds")
    history_collection: str = Field(
        default="analysis_history",
        description="Collection used to persist the analysis scan history",
    )
    user_collection: str = Field(
        default="users",
        description="Collection used to persist registered user accounts",
    )
    token_blocklist_collection: str = Field(
        default="token_blocklist",
        description="Collection used to persist revoked token identifiers",
    )
    api_key_collection: str = Field(
        default="api_keys",
        description="Collection used to persist API key records",
    )

    @property
    def client_kwargs(self) -> dict[str, Any]:
        """Return kwargs for Motor async client."""
        return {
            "serverSelectionTimeoutMS": self.timeout_ms,
            "minPoolSize": self.min_pool_size,
            "maxPoolSize": self.max_pool_size,
        }


class SecuritySettings(BaseSettings):
    """Security and authentication configuration."""

    model_config = SettingsConfigDict(
        env_prefix="",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        hide_input_in_errors=True,
    )

    secret_key: str = Field(
        default="change-me-to-a-random-secret-key",
        description="Application secret key",
        repr=False,
    )
    jwt_algorithm: str = Field(default="HS256", description="JWT signing algorithm")
    jwt_expiration_minutes: int = Field(default=30, description="JWT token expiration")
    jwt_refresh_expiration_days: int = Field(default=7, description="JWT refresh expiration")
    api_key_header: str = Field(default="X-API-Key", description="API key header name")
    authz_mode: Literal["report", "enforce"] = Field(
        default="enforce",
        description=(
            "Route authorization mode (AUTHZ_MODE). 'enforce' (default) returns 403 for a "
            "missing permission; 'report' is an explicit diagnostic mode that only logs "
            "would-be denials and enforces nothing. Any other value fails validation."
        ),
    )

    @model_validator(mode="after")
    def require_enforced_authz_in_production(self) -> SecuritySettings:
        """Refuse to run production with authorization in report-only mode.

        Report mode enforces nothing, so production must not select it. The default is
        ``enforce``; ``report`` is a deliberate diagnostic opt-in and is refused here.
        """
        if self.authz_mode != "enforce" and is_production_environment():
            msg = "AUTHZ_MODE must be 'enforce' in production (report mode enforces nothing)"
            raise ValueError(msg)
        return self

    @field_validator("secret_key")
    @classmethod
    def validate_secret_key(cls, value: str) -> str:
        """Refuse example, placeholder, default and weak signing secrets in production.

        Production is detected through :func:`is_production_environment`,
        which honours both ``APP_ENVIRONMENT`` (the variable the
        application reads for its ``environment`` setting) and the bare
        ``ENVIRONMENT`` used by the security env helpers. The rules live in
        :mod:`q_guardian.security.secret_policy` so the settings check and the
        runtime signing-secret guard cannot drift apart.
        """
        if is_production_environment():
            from q_guardian.security.secret_policy import production_secret_problem

            problem = production_secret_problem(value, name="SECRET_KEY")
            if problem is not None:
                raise ValueError(problem)
        return value

    @field_validator("jwt_algorithm")
    @classmethod
    def validate_jwt_algorithm(cls, value: str) -> str:
        """Restrict production signing algorithms to the supported HMAC family."""
        if is_production_environment() and value not in _PRODUCTION_JWT_ALGORITHMS:
            msg = f"JWT_ALGORITHM must be one of {sorted(_PRODUCTION_JWT_ALGORITHMS)} in production"
            raise ValueError(msg)
        return value


class SecretSettings(BaseSettings):
    """Secret provider selection.

    Read by ``q_guardian.secret_management.wiring`` when it builds the
    application manager, so it is not part of the composite settings object.
    """

    model_config = SettingsConfigDict(
        env_prefix="SECRETS_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    provider: str | None = Field(
        default=None,
        description="Secret provider name. Unset means 'env'; production must set it.",
    )
    cache_ttl_seconds: float = Field(
        default=300, ge=0, description="Secret cache lifetime; 0 disables caching"
    )


class CORSSettings(BaseSettings):
    """CORS configuration."""

    model_config = SettingsConfigDict(
        env_prefix="CORS_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    origins: list[str] = Field(
        default=["http://localhost:3000", "http://localhost:8080"],
        description="Allowed CORS origins",
    )
    allow_credentials: bool = Field(default=True, description="Allow credentials")
    allow_methods: list[str] = Field(default=["*"], description="Allowed HTTP methods")
    allow_headers: list[str] = Field(default=["*"], description="Allowed HTTP headers")

    @model_validator(mode="after")
    def validate_production_cors(self) -> CORSSettings:
        """Reject empty or wildcard CORS configuration in production."""
        if is_production_environment():
            if not self.origins:
                msg = "CORS_ORIGINS must be set in production"
                raise ValueError(msg)
            if "*" in self.origins and self.allow_credentials:
                msg = (
                    "CORS_ORIGINS must not contain '*' when "
                    "CORS_ALLOW_CREDENTIALS is true in production"
                )
                raise ValueError(msg)
        return self


class AllowedHostsSettings(BaseSettings):
    """Trusted Host header allowlist for ``TrustedHostMiddleware``."""

    model_config = SettingsConfigDict(
        env_prefix="ALLOWED_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    hosts: list[str] = Field(
        default=["*"],
        description="Allowed Host header values. Production must list explicit hostnames.",
    )

    @model_validator(mode="after")
    def require_explicit_hosts_in_production(self) -> AllowedHostsSettings:
        """Refuse to run production with a missing or wildcard host allowlist."""
        if is_production_environment():
            if not self.hosts:
                msg = "ALLOWED_HOSTS must be set in production"
                raise ValueError(msg)
            if "*" in self.hosts:
                msg = "ALLOWED_HOSTS must not contain '*' in production"
                raise ValueError(msg)
        return self


class RateLimitSettings(BaseSettings):
    """API rate limiting configuration."""

    model_config = SettingsConfigDict(
        env_prefix="RATE_LIMIT_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    enabled: bool = Field(default=False, description="Enable API rate limiting")
    requests: int = Field(default=100, ge=1, description="Max requests per window")
    window_seconds: int = Field(default=60, ge=1, description="Sliding window in seconds")
    trusted_proxies: list[str] = Field(
        default_factory=list,
        description=(
            "IP addresses or CIDR networks of reverse proxies whose X-Forwarded-For "
            "entries are believed. Empty means the header is ignored."
        ),
    )

    @field_validator("trusted_proxies")
    @classmethod
    def validate_trusted_proxies(cls, value: list[str]) -> list[str]:
        """Reject entries that are not IP networks, or that trust every address."""
        for entry in value:
            if ipaddress.ip_network(entry).prefixlen == 0:
                msg = f"RATE_LIMIT_TRUSTED_PROXIES must not trust every address: {entry}"
                raise ValueError(msg)
        return value


class LoggingSettings(BaseSettings):
    """Logging configuration."""

    model_config = SettingsConfigDict(
        env_prefix="",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    level: str = Field(default="INFO", description="Global log level")
    dir: str = Field(default="logs", description="Log directory path")
    max_bytes: int = Field(default=10_485_760, description="Max log file size (10MB)")
    backup_count: int = Field(default=30, description="Number of log backups to keep")
    format: str = Field(default="json", description="Log format: json or console")


@lru_cache(maxsize=1)
def get_settings() -> _SettingsComposite:
    """Return a composite settings object.

    This function is cached to ensure settings are loaded only once.
    Uses lru_cache to act as a singleton for the settings object.

    Returns:
        _SettingsComposite: Combined settings from all categories.
    """
    return _SettingsComposite()


class _SettingsComposite:
    """Composite settings object that aggregates all configuration categories.

    Provides a single access point for all application settings.
    """

    def __init__(self) -> None:
        self.app = AppSettings()
        self.database = DatabaseSettings()
        self.security = SecuritySettings()
        self.cors = CORSSettings()
        self.allowed_hosts = AllowedHostsSettings()
        self.rate_limit = RateLimitSettings()
        self.logging = LoggingSettings()
