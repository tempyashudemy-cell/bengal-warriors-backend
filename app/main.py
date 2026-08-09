"""
Bengal Warriors Backend — FastAPI application entry point.

Available endpoints
-------------------
GET  /                      — service identity check
GET  /health                — basic liveness probe
GET  /health/supabase       — Supabase connectivity probe (no data returned)
POST /api/admin/users       — create a user (superadmin/admin only)
GET  /api/admin/users       — list users    (superadmin/admin only)
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import admin_users
from app.supabase import get_supabase_client

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------------- #
# Application factory                                                          #
# --------------------------------------------------------------------------- #

def create_app() -> FastAPI:
    settings = get_settings()

    application = FastAPI(
        title="Bengal Warriors Backend",
        description="Server-side API for the Bengal Warriors cricket tournament.",
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # ----------------------------------------------------------------------- #
    # CORS                                                                     #
    # ----------------------------------------------------------------------- #
    # Origins are read from the CORS_ORIGINS environment variable.
    # Wildcard "*" is intentionally NOT used — credentials require explicit origins.
    # Production: CORS_ORIGINS=https://b-warriors.vercel.app,http://localhost:3000
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    # ----------------------------------------------------------------------- #
    # Routers                                                                  #
    # ----------------------------------------------------------------------- #
    application.include_router(admin_users.router)

    return application


app = create_app()


# --------------------------------------------------------------------------- #
# Routes                                                                       #
# --------------------------------------------------------------------------- #

@app.get("/", tags=["Root"])
async def root() -> dict:
    """Service identity check."""
    return {"status": "ok", "service": "bengal-warriors-backend"}


@app.get("/health", tags=["Health"])
async def health() -> dict:
    """Basic liveness probe — confirms the process is running."""
    return {"status": "healthy"}


@app.get("/health/supabase", tags=["Health"])
async def health_supabase() -> dict:
    """
    Supabase connectivity probe.

    Performs the minimal safe check: attempts to obtain the Supabase client
    (which validates credentials at construction time) and executes a
    lightweight query that returns no user data.

    Returns
    -------
    200  {"status": "healthy",   "supabase": "connected"}
    503  {"detail": "Supabase connectivity check failed"}  — no secret info
    """
    try:
        client = get_supabase_client()
        client.table("_health_check_nonexistent_table_").select("id").limit(0).execute()

    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "Supabase health probe exception: type=%s code=%s",
            type(exc).__name__,
            getattr(exc, "code", None),
        )

        exc_name = type(exc).__name__.lower()
        exc_str  = str(exc).lower()
        err_code = str(getattr(exc, "code", "") or "").upper()

        if (
            "42p01"             in exc_str
            or "does not exist" in exc_str
            or "schema cache"   in exc_str
            or err_code == "PGRST205"
            or "postgrest"      in exc_name
        ):
            return {"status": "healthy", "supabase": "connected"}

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase connectivity check failed",
        ) from None

    return {"status": "healthy", "supabase": "connected"}
