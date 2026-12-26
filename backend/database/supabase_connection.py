import os
from pathlib import Path
import psycopg
from dotenv import load_dotenv

# Always load backend/.env reliably
ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)


def get_supabase_config() -> dict:
    """Return Supabase REST URL and API key from environment variables."""
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    anon_key = os.getenv("SUPABASE_ANON_KEY", "").strip()

    if not url or not anon_key:
        raise ValueError(
            "Missing SUPABASE_URL or SUPABASE_ANON_KEY in backend/.env"
        )

    return {"url": url, "anon_key": anon_key}


def get_supabase_headers() -> dict:
    """Build HTTP headers compatible with both Publishable and Legacy anon keys."""
    config = get_supabase_config()
    key = config["anon_key"]

    headers = {
        "apikey": key,
        "Accept": "application/json",
    }
    # Legacy JWT anon keys start with 'eyJ' and also use Authorization Bearer
    if key.startswith("eyJ"):
        headers["Authorization"] = f"Bearer {key}"

    return headers


def get_readonly_pg_connection() -> psycopg.Connection:
    """Open a strictly READ-ONLY PostgreSQL connection to Supabase."""
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        raise ValueError("Missing DATABASE_URL in backend/.env")

    conn = psycopg.connect(database_url, connect_timeout=10)
    # Enforce read-only mode so original source data can never be altered
    conn.read_only = True
    return conn