from pydantic_settings import BaseSettings
from functools import lru_cache
from dotenv import load_dotenv
import os

# Force-load .env so it overrides any stale OS-level env vars
# (e.g. a leftover GEMINI_API_KEY in the user's environment).
_env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
load_dotenv(_env_path, override=True)


class Settings(BaseSettings):
    # App
    app_name: str = "Spaceki BOQ AI Assistant"

    # ── Supabase ──────────────────────────────────────────────────────────────
    supabase_url: str = ""                # https://xxxx.supabase.co
    supabase_anon_key: str = ""           # public anon key
    supabase_service_key: str = ""        # service role key (server-side admin ops)

    # Supabase PostgreSQL direct connection (for SQLAlchemy + pgvector)
    # Format: postgresql://postgres:[PASSWORD]@db.[PROJECT_REF].supabase.co:5432/postgres
    supabase_db_url: str = ""

    # ── LLM ───────────────────────────────────────────────────────────────────
    openai_api_key: str = ""
    openai_model: str = "gpt-4o"
    embedding_model: str = "models/gemini-embedding-001"
    embedding_dimensions: int = 768      # gemini-embedding-001 with outputDimensionality=768

    # Gemini chat model (used by LangGraph agent + Spaceki analysis)
    gemini_chat_model: str = "gemini-2.5-flash"

    # Gemini (optional toggle)
    gemini_api_key: str = ""
    use_gemini: bool = True

    # ── Prompt versioning ─────────────────────────────────────────────────────
    prompt_version: str = "v1"

    class Config:
        env_file = ".env"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
