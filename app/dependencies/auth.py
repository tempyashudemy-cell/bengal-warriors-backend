"""
FastAPI authentication dependency.

Validates the Supabase JWT supplied in the Authorization: Bearer header,
then resolves the caller's profile (user_id, name, role) from public.profiles.

Key design points
-----------------
- Uses PyJWKClient to fetch and cache Supabase's public JWKS (ES256).
- Verifies signature, expiry, issuer, and audience.
- Does NOT trust any role claim in the JWT payload — roles are always
  re-read from public.profiles to prevent privilege escalation via a
  tampered or stale token.
- Uses the service-role client so the profile lookup always succeeds
  regardless of RLS (the lookup is entirely server-side, never exposed).
- Never logs or returns the raw JWT, secret key, or any credential.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import get_settings
from app.supabase import get_supabase_client

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Bearer token extractor — auto_error=False so we can return a clean 401
# ---------------------------------------------------------------------------
_bearer_scheme = HTTPBearer(auto_error=False)


# ---------------------------------------------------------------------------
# JWKS client — one instance per process, caches the key set for 5 minutes
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _get_jwks_client() -> jwt.PyJWKClient:
    settings = get_settings()
    return jwt.PyJWKClient(
        settings.SUPABASE_JWKS_URL,
        cache_keys=True,
        cache_jwk_set=True,
        lifespan=300,  # seconds — refresh JWKS every 5 min
    )


# ---------------------------------------------------------------------------
# Authenticated user dataclass
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class AuthenticatedUser:
    """
    Represents a successfully authenticated and authorised caller.

    auth_uid  — Supabase Auth UUID (profiles.id); used internally only.
    user_id   — application login ID (profiles.user_id), e.g. SUPER001.
    name      — display name from profiles.
    role      — verified role from profiles (NOT from JWT claims).
    """

    auth_uid: str
    user_id: str
    name: str
    role: str


# ---------------------------------------------------------------------------
# Core dependency
# ---------------------------------------------------------------------------
async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
) -> AuthenticatedUser:
    """
    FastAPI dependency that validates the Bearer JWT and returns the caller.

    Raises HTTP 401 for missing/invalid/expired tokens.
    Raises HTTP 403 if a valid token has no matching profile (orphaned auth user).
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if credentials is None:
        raise credentials_exception

    token = credentials.credentials
    settings = get_settings()

    # ── 1. Decode and verify the JWT ────────────────────────────────────────
    try:
        jwks_client = _get_jwks_client()
        signing_key = jwks_client.get_signing_key_from_jwt(token)

        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["ES256"],
            audience="authenticated",
            issuer=f"{settings.SUPABASE_URL}/auth/v1",
            options={"require": ["exp", "iat", "sub", "aud", "iss"]},
        )
    except jwt.ExpiredSignatureError:
        logger.warning("JWT validation failed: token expired")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    except jwt.InvalidTokenError as exc:
        # Log the error type but never the token value or secret key
        logger.warning("JWT validation failed: %s", type(exc).__name__)
        raise credentials_exception from None

    # ── 2. Extract the Supabase Auth UUID from 'sub' claim ─────────────────
    auth_uid: str = payload.get("sub", "")
    if not auth_uid:
        logger.warning("JWT missing 'sub' claim")
        raise credentials_exception

    # ── 3. Look up the profile — role is read from DB, NEVER from JWT ──────
    try:
        svc = get_supabase_client()
        result = (
            svc.table("profiles")
            .select("user_id, name, role")
            .eq("id", auth_uid)
            .single()
            .execute()
        )
        profile = result.data
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "Profile lookup failed for auth_uid (redacted): %s",
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User profile not found",
        ) from None

    if not profile:
        logger.warning("No profile row for auth_uid (redacted)")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User profile not found",
        )

    role: str = profile.get("role", "")
    if role not in {"superadmin", "admin", "captain", "user"}:
        logger.warning("Profile has unrecognised role: %r", role)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User profile has an invalid role",
        )

    return AuthenticatedUser(
        auth_uid=auth_uid,
        user_id=profile["user_id"],
        name=profile.get("name", ""),
        role=role,
    )
