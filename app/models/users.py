"""
Pydantic models for user management endpoints.

Security rules enforced here:
- Passwords are never returned in any response model.
- Internal email addresses are never in any response model.
- Supabase Auth UUIDs are never returned (use userId for frontend identity).
- role is validated to the exact allowed set before reaching business logic.
"""

from __future__ import annotations

import re
from typing import List, Literal

from pydantic import BaseModel, Field, field_validator

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Roles the frontend is ever allowed to request when creating a user.
# 'superadmin' is intentionally absent — no endpoint creates superadmins.
CREATABLE_ROLES = {"admin", "captain", "user"}

# All roles that exist in the system (used for list/display).
ALL_ROLES = {"superadmin", "admin", "captain", "user"}

# userId: 3–32 chars, alphanumeric, underscore, hyphen only.
_USER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{3,32}$")


# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------

class CreateUserRequest(BaseModel):
    """
    Body for POST /api/admin/users.

    The frontend supplies:
      userId   — application login identifier (e.g. CAPTAIN001)
      name     — display name
      password — initial password (never logged, never returned)
      role     — one of: admin | captain | user
    """

    userId: str = Field(..., description="Application login ID, e.g. CAPTAIN001")
    name: str   = Field(..., description="Display name")
    password: str = Field(..., description="Initial password — never returned")
    role: str   = Field(..., description="One of: admin | captain | user")

    @field_validator("userId")
    @classmethod
    def validate_user_id(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("userId must not be empty")
        if not _USER_ID_RE.match(v):
            raise ValueError(
                "userId must be 3–32 characters and contain only "
                "letters, numbers, underscores, or hyphens"
            )
        return v  # preserve original casing — stored as-is in profiles.user_id

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name must not be empty")
        if len(v) > 100:
            raise ValueError("name must not exceed 100 characters")
        return v

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        # Do not strip — leading/trailing spaces in a password are intentional.
        if len(v) < 8:
            raise ValueError("password must be at least 8 characters")
        if len(v) > 128:
            raise ValueError("password must not exceed 128 characters")
        return v

    @field_validator("role")
    @classmethod
    def validate_role(cls, v: str) -> str:
        v = v.strip().lower()
        if v not in CREATABLE_ROLES:
            raise ValueError(
                f"role must be one of: {', '.join(sorted(CREATABLE_ROLES))}"
            )
        return v


# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------

class UserResponse(BaseModel):
    """
    Safe user record returned to the frontend.

    Intentionally omits:
      - password / password hash
      - Supabase Auth email (internal implementation detail)
      - Supabase Auth UUID
      - service keys / JWTs
      - raw Auth metadata
    """

    userId: str
    name: str
    role: str


class CreateUserResponse(BaseModel):
    """Response body for a successful POST /api/admin/users."""

    userId: str
    name: str
    role: str
    message: str = "User created successfully"


class UserListResponse(BaseModel):
    """Response body for GET /api/admin/users."""

    users: List[UserResponse]
    total: int
