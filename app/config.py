"""
Application configuration.

Uses pydantic-settings to validate and load environment variables at startup.
The application will fail immediately with a clear error if any required
variable is missing — without revealing the actual secret values.
"""

from __future__ import annotations

from functools import lru_cache
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central settings object loaded from environment / .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        # Extra fields in .env (e.g. NEXT_PUBLIC_* frontend vars) are ignored
        extra="ignore",
    )

    # ------------------------------------------------------------------ #
    # Supabase — server-side only                                          #
    # ------------------------------------------------------------------ #
    SUPABASE_URL: str
    SUPABASE_SECRET_KEY: str

    # JWKS endpoint for verifying Supabase-issued JWTs (ES256).
    # Format: https://<project-ref>.supabase.co/auth/v1/.well-known/jwks.json
    SUPABASE_JWKS_URL: str

    # ------------------------------------------------------------------ #
    # CORS                                                                 #
    # ------------------------------------------------------------------ #
    # Comma-separated list of allowed origins, e.g.:
    #   CORS_ORIGINS=http://localhost:3000,https://example.vercel.app
    CORS_ORIGINS: str = "http://localhost:3000"

    @field_validator("SUPABASE_URL")
    @classmethod
    def supabase_url_must_not_be_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("SUPABASE_URL must not be empty")
        return v.strip()

    @field_validator("SUPABASE_SECRET_KEY")
    @classmethod
    def supabase_secret_key_must_not_be_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("SUPABASE_SECRET_KEY must not be empty")
        return v.strip()

    @field_validator("SUPABASE_JWKS_URL")
    @classmethod
    def supabase_jwks_url_must_not_be_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("SUPABASE_JWKS_URL must not be empty")
        return v.strip()

    # ------------------------------------------------------------------ #
    # Derived helpers                                                      #
    # ------------------------------------------------------------------ #
    @property
    def cors_origins_list(self) -> List[str]:
        """Return CORS_ORIGINS as a list of stripped origin strings."""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
    Return a cached Settings instance.

    The lru_cache ensures we only parse environment variables once per
    process lifetime.  Call get_settings() anywhere in the application
    instead of constructing Settings() directly.
    """
    return Settings()
