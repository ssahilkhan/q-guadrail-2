"""Q-Guardian SDK package.

Provides the public in-process facade (:class:`Guardian`) and the remote REST
API client (:class:`QGuardianAPIClient`) with its typed error hierarchy.
"""

from q_guardian.sdk.client import (
    APIAuthenticationError,
    APIAuthorizationError,
    APINetworkError,
    APINotFoundError,
    APIRateLimitError,
    APIServerError,
    APIValidationError,
    QGuardianAPIClient,
    QGuardianAPIError,
)
from q_guardian.sdk.guardian import Guardian

__all__ = [
    "APIAuthenticationError",
    "APIAuthorizationError",
    "APINetworkError",
    "APINotFoundError",
    "APIRateLimitError",
    "APIServerError",
    "APIValidationError",
    "Guardian",
    "QGuardianAPIClient",
    "QGuardianAPIError",
]
