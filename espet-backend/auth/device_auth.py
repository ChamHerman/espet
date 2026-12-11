"""
Device Authentication Middleware

Validates the ESP32 device API key from the Authorization header.
Applied to all tool-execution and service endpoints to ensure
only authorized ESP32 devices can use the backend.
"""

import hashlib
import logging
import secrets

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from config import settings

logger = logging.getLogger("espet-backend.auth")


def is_valid_device_key(candidate: str | None) -> bool:
    """Constant-time validation of a presented device Bearer/query API key."""
    expected = settings.device_api_key
    if not expected or not candidate:
        return False
    return secrets.compare_digest(
        hashlib.sha256(candidate.encode("utf-8")).digest(),
        hashlib.sha256(expected.encode("utf-8")).digest(),
    )

# Bearer token scheme
_bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="DeviceAPIKey",
    description="Shared API key between ESP32 and backend server",
)


async def verify_device_key(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> str:
    """
    FastAPI dependency that validates the device API key.

    Usage:
        @router.post("/api/mcp/execute")
        async def execute_tool(..., _key: str = Depends(verify_device_key)):
            ...

    The ESP32 sends:
        Authorization: Bearer <device_api_key>

    Returns the validated key string if successful.
    Raises HTTP 401 if the key is missing or incorrect.
    """
    if getattr(request.state, "dashboard_authenticated", False):
        return settings.device_api_key
    if credentials is None or not is_valid_device_key(credentials.credentials):
        logger.warning("Rejected request with invalid device API key")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid device API key",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return credentials.credentials
