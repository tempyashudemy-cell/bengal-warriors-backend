"""
User management service layer.

All Supabase Auth admin operations and profile writes happen here.
The router layer only handles HTTP concerns; all business logic lives here.

Email mapping
-------------
Supabase Auth requires an email address. We construct a deterministic
internal email from the userId that is:
  - Never exposed to the frontend in any response
  - Never logged
  - Consistent so the same userId always maps to the same Auth account
  - Not a real email domain (prevents accidental delivery)

Pattern: {userId.lower()}@bengalwarriors.internal

Security notes
--------------
- Passwords are never logged, never returned.
- On partial failure (Auth user created, profile write failed), the Auth
  user is deleted to prevent orphaned accounts.
- Raw Supabase/Postgres error messages are never forwarded to the caller.
- The service-role client is used for all operations (server-side only).
"""

from __future__ import annotations

import logging
from typing import List

from fastapi import HTTPException, status

from app.supabase import get_supabase_client

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Role hierarchy — which roles a given requester may create
# ---------------------------------------------------------------------------
# 'superadmin' is intentionally absent from all value sets:
# no endpoint allows creating a superadmin.
_CAN_CREATE: dict[str, set[str]] = {
    "superadmin": {"admin", "captain", "user"},
    "admin":      {"captain", "user"},
    "captain":    set(),
    "user":       set(),
}


def check_creation_permission(requester_role: str, target_role: str) -> None:
    """
    Raise HTTP 403 if requester_role is not allowed to create target_role.

    This is the single authoritative place for role hierarchy enforcement.
    Called before any Supabase operation.
    """
    allowed = _CAN_CREATE.get(requester_role, set())
    if target_role not in allowed:
        logger.info(
            "Creation denied: requester_role=%r cannot create target_role=%r",
            requester_role,
            target_role,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Your role ({requester_role!r}) is not permitted to "
                f"create users with role {target_role!r}"
            ),
        )


def _internal_email(user_id: str) -> str:
    """
    Derive the internal Supabase Auth email from the application userId.

    This email is never returned to the frontend or logged.
    """
    return f"{user_id.lower()}@bengalwarriors.internal"


def check_user_id_available(user_id: str) -> None:
    """
    Raise HTTP 409 Conflict if the userId is already taken in profiles.

    Checks profiles.user_id (the application login ID), not Auth email,
    because profiles is the source of truth for application identities.
    """
    svc = get_supabase_client()
    try:
        result = (
            svc.table("profiles")
            .select("user_id", count="exact")
            .eq("user_id", user_id)
            .execute()
        )
        if result.count and result.count > 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"userId {user_id!r} is already taken",
            )
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.error(
            "userId availability check failed: %s", type(exc).__name__
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to verify userId availability",
        ) from None


def create_user(
    user_id: str,
    name: str,
    password: str,
    role: str,
) -> dict:
    """
    Create a Supabase Auth user and a corresponding profiles row.

    Steps
    -----
    1. Check userId uniqueness (fast fail before touching Auth).
    2. Create the Supabase Auth user with email_confirm=True so no
       confirmation email is sent and the account is immediately active.
    3. Insert the profiles row linking auth UUID → application identity.
    4. On profile insert failure, delete the Auth user to avoid orphans,
       then raise a safe HTTP 500.

    Returns a safe dict with userId, name, role — no secrets.
    """
    svc = get_supabase_client()

    # ── Step 1: userId uniqueness ────────────────────────────────────────────
    check_user_id_available(user_id)

    # ── Step 2: Create Supabase Auth user ────────────────────────────────────
    internal_email = _internal_email(user_id)
    new_auth_uid: str | None = None

    try:
        auth_response = svc.auth.admin.create_user(
            {
                "email": internal_email,
                "password": password,
                "email_confirm": True,   # immediately active, no confirmation email
                "user_metadata": {
                    # user_metadata is visible to the user in their own JWT;
                    # we store only non-sensitive display data here.
                    "user_id": user_id,
                    "name": name,
                    "role": role,
                },
            }
        )
        auth_user = auth_response.user
        if auth_user is None:
            raise RuntimeError("Auth user creation returned no user object")
        new_auth_uid = str(auth_user.id)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        exc_msg = str(exc).lower()
        # Detect duplicate email (userId already registered in Auth)
        if "already" in exc_msg or "duplicate" in exc_msg or "exists" in exc_msg:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"userId {user_id!r} is already taken",
            ) from None
        logger.error(
            "Auth user creation failed: %s", type(exc).__name__
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create user account",
        ) from None

    # ── Step 3: Create profiles row ──────────────────────────────────────────
    try:
        svc.table("profiles").insert(
            {
                "id":      new_auth_uid,   # profiles.id = Supabase Auth UUID
                "user_id": user_id,        # application login ID
                "name":    name,
                "role":    role,
            }
        ).execute()
    except Exception as exc:  # noqa: BLE001
        logger.error(
            "Profile creation failed after Auth user created "
            "(will attempt cleanup): %s",
            type(exc).__name__,
        )

        # ── Step 4: Cleanup — delete orphaned Auth user ──────────────────────
        try:
            svc.auth.admin.delete_user(new_auth_uid)
            logger.info("Orphaned Auth user cleaned up successfully")
        except Exception as cleanup_exc:  # noqa: BLE001
            # Cleanup failed — log for manual remediation (auth_uid redacted)
            logger.error(
                "CLEANUP FAILED — orphaned Auth user may exist. "
                "Manual remediation required. "
                "cleanup_error=%s",
                type(cleanup_exc).__name__,
            )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="User account created but profile setup failed. "
                   "The operation was rolled back.",
        ) from None

    logger.info(
        "User created: user_id=%r role=%r by service layer",
        user_id,
        role,
    )
    return {"userId": user_id, "name": name, "role": role}


def list_users() -> List[dict]:
    """
    Return all profiles as safe dicts: userId, name, role only.

    Intentionally omits: Auth email, Auth UUID, created_at, and any
    other internal fields.
    """
    svc = get_supabase_client()
    try:
        result = (
            svc.table("profiles")
            .select("user_id, name, role")
            .order("created_at", desc=False)
            .execute()
        )
        return [
            {
                "userId": row["user_id"],
                "name":   row.get("name", ""),
                "role":   row.get("role", ""),
            }
            for row in (result.data or [])
        ]
    except Exception as exc:  # noqa: BLE001
        logger.error("list_users failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve user list",
        ) from None
