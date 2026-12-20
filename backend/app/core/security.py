"""Authentication helpers, rate limiter, and resource ownership checks."""

from dataclasses import dataclass
import uuid

import httpx
from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger("ai_medical.security")
limiter = Limiter(key_func=get_remote_address)
_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthenticatedUser:
    """Represents either a Supabase-authenticated user or an explicit demo guest."""

    user_id: str
    email: str | None
    is_guest: bool = False


async def _verify_supabase_token(token: str, settings: Settings) -> AuthenticatedUser:
    """Verify a Supabase access token directly against Supabase Auth API."""
    if not settings.supabase_url or not settings.supabase_anon_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase authentication is not configured on the server.",
        )

    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/user"
    headers = {
        "Authorization": f"Bearer {token}",
        "apikey": settings.supabase_anon_key,
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url, headers=headers)
    except httpx.RequestError as exc:
        logger.warning("Auth verification network error: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to reach authentication service.",
        ) from exc

    if resp.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        )

    try:
        payload = resp.json()
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        ) from exc
    user_id = payload.get("id") if isinstance(payload, dict) else None
    if not user_id or not isinstance(user_id, str):
        # A 200 without a user id is not a verified identity; never invent one.
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        )
    return AuthenticatedUser(
        user_id=user_id,
        email=payload.get("email"),
        is_guest=False,
    )


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    x_guest_session: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedUser:
    """Resolve authenticated user; allows guest mode only when explicitly enabled."""
    if credentials and credentials.credentials:
        return await _verify_supabase_token(credentials.credentials, settings)

    if settings.allow_demo_guest:
        if x_guest_session:
            try:
                guest_id = str(uuid.UUID(x_guest_session))
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Guest session identifier is invalid.",
                ) from exc
            return AuthenticatedUser(
                user_id=f"guest-{guest_id}",
                email=None,
                is_guest=True,
            )
        # No IP-based identity: everyone behind one NAT/proxy would share
        # one medical history. A guest session UUID is required.
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Guest session identifier required (X-Guest-Session header).",
        )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required. Provide a valid Bearer token.",
    )


async def require_authenticated_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedUser:
    """Strict auth guard for user-owned persistence routes."""
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer token required for this endpoint.",
        )
    return await _verify_supabase_token(credentials.credentials, settings)
