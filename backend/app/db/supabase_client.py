from supabase import create_client, Client
from functools import lru_cache
from app.config import get_settings

settings = get_settings()


@lru_cache()
def get_supabase() -> Client:
    """Anon-key client — used for auth operations (sign up, sign in)."""
    return create_client(settings.supabase_url, settings.supabase_anon_key)


@lru_cache()
def get_supabase_admin() -> Client:
    """Service-role client — bypasses RLS, used for server-side admin operations."""
    return create_client(settings.supabase_url, settings.supabase_service_key)
