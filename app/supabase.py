"""
Supabase client factory.

Provides a single, reusable server-side Supabase client built from the
application's validated settings.  All access to Supabase within this
backend must go through get_supabase_client().

Security notes
--------------
- The client is initialised with SUPABASE_SECRET_KEY (service-role key).
- This key MUST remain server-side only — never return it in any API
  response, never log it, never expose it to the frontend.
- No authentication client is created here.
- No admin user APIs are created here.
"""

from __future__ import annotations

from functools import lru_cache

from supabase import Client, create_client

from app.config import get_settings


@lru_cache(maxsize=1)
def get_supabase_client() -> Client:
    """
    Return a cached, server-side Supabase client.

    The client is created once per process.  The lru_cache means repeated
    calls return the same object without re-reading environment variables.
    """
    settings = get_settings()
    client: Client = create_client(settings.SUPABASE_URL, settings.SUPABASE_SECRET_KEY)
    return client
