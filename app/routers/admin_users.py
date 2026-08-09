"""
Admin user management router.

Endpoints
---------
POST /api/admin/users  — create a new user (admin/superadmin only, with hierarchy)
GET  /api/admin/users  — list all users   (admin/superadmin only)

Authorization rules (enforced in this layer, business logic in user_service)
---------------------------------------------------------------------------
superadmin  → may create admin, captain, user
admin       → may create captain, user
captain     → denied on all write and list operations
user        → denied on all write and list operations
unauthenticated → 401 on every endpoint

No endpoint creates a superadmin — 'superadmin' is rejected at the model
validation layer before this router is even reached.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status

from app.dependencies.auth import AuthenticatedUser, get_current_user
from app.models.users import (
    CreateUserRequest,
    CreateUserResponse,
    UserListResponse,
    UserResponse,
)
from app.services.user_service import (
    check_creation_permission,
    create_user,
    list_users,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/admin", tags=["User Management"])


# ---------------------------------------------------------------------------
# POST /api/admin/users — create a new user
# ---------------------------------------------------------------------------
@router.post(
    "/users",
    response_model=CreateUserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new user",
    description=(
        "Creates a Supabase Auth account and a matching profiles row. "
        "Requires superadmin or admin role. "
        "Role hierarchy is enforced server-side — the frontend cannot escalate privileges."
    ),
)
async def create_user_endpoint(
    body: CreateUserRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> CreateUserResponse:
    """
    Create a new application user.

    The requester's role is read from public.profiles (never from the JWT
    payload), then checked against the role hierarchy before any user is
    created.
    """
    logger.info(
        "POST /api/admin/users: requester=%r role=%r requesting to create role=%r",
        current_user.user_id,
        current_user.role,
        body.role,
    )

    # Role hierarchy check — raises 403 if not permitted
    check_creation_permission(
        requester_role=current_user.role,
        target_role=body.role,
    )

    # Create auth user + profile (raises 409 on duplicate, 500 on failure)
    result = create_user(
        user_id=body.userId,
        name=body.name,
        password=body.password,   # passed through; never logged here or downstream
        role=body.role,
    )

    return CreateUserResponse(**result)


# ---------------------------------------------------------------------------
# GET /api/admin/users — list all users
# ---------------------------------------------------------------------------
@router.get(
    "/users",
    response_model=UserListResponse,
    status_code=status.HTTP_200_OK,
    summary="List all users",
    description=(
        "Returns a safe list of all application users (userId, name, role). "
        "Requires superadmin or admin role. "
        "Never returns passwords, emails, JWTs, or service keys."
    ),
)
async def list_users_endpoint(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> UserListResponse:
    """
    Return all users from public.profiles.

    captain and user roles are denied (403).
    superadmin and admin see all users.
    """
    logger.info(
        "GET /api/admin/users: requester=%r role=%r",
        current_user.user_id,
        current_user.role,
    )

    if current_user.role not in {"superadmin", "admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions to list users",
        )

    users_raw = list_users()
    users = [UserResponse(**u) for u in users_raw]
    return UserListResponse(users=users, total=len(users))
