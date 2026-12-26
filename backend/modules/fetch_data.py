import re
import httpx
from fastapi import HTTPException
from database.supabase_connection import (
    get_supabase_config,
    get_supabase_headers,
    get_readonly_pg_connection,
)

VALID_TABLE_PATTERN = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")


def fetch_table_records_via_rest(table_name: str, limit: int = 50, offset: int = 0) -> dict:
    """Fetch paginated rows + exact total count from a Supabase table via HTTP GET."""
    if not VALID_TABLE_PATTERN.match(table_name):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid table name '{table_name}'. Use letters, numbers, and underscores only.",
        )

    safe_limit = max(1, min(limit, 500))
    safe_offset = max(0, offset)

    config = get_supabase_config()
    headers = get_supabase_headers()
    headers["Prefer"] = "count=exact"  # Ask Supabase for exact total row count
    endpoint = f"{config['url']}/rest/v1/{table_name}?select=*&limit={safe_limit}&offset={safe_offset}"

    try:
        with httpx.Client(timeout=15.0) as client:
            response = client.get(endpoint, headers=headers)
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Could not reach Supabase REST API: {exc}",
        )

    if response.status_code in (200, 206):
        records = response.json()
        # Parse total row count from Content-Range header (e.g. '0-49/2500')
        total_rows = len(records)
        content_range = response.headers.get("content-range", "")
        if "/" in content_range:
            total_part = content_range.split("/")[-1]
            if total_part.isdigit():
                total_rows = int(total_part)

        return {
            "table": table_name,
            "http_status": 200,
            "limit": safe_limit,
            "offset": safe_offset,
            "row_count": len(records),
            "total_rows": total_rows,
            "records": records,
        }
    elif response.status_code == 400:
        raise HTTPException(status_code=400, detail=f"Bad request (400): {response.text}")
    elif response.status_code == 401:
        raise HTTPException(
            status_code=401,
            detail="Unauthorized (401): Check SUPABASE_ANON_KEY in backend/.env.",
        )
    elif response.status_code == 403:
        raise HTTPException(
            status_code=403,
            detail="Forbidden (403): Check table permissions or Row Level Security in Supabase.",
        )
    elif response.status_code == 404:
        raise HTTPException(
            status_code=404,
            detail=f"Table '{table_name}' not found (404) at {endpoint}. Supabase says: {response.text}",
        )
    else:
        raise HTTPException(
            status_code=500,
            detail=f"Supabase server error ({response.status_code}): {response.text}",
        )


def test_postgres_readonly_connection() -> dict:
    """Verify read-only PostgreSQL connectivity and list public tables."""
    with get_readonly_pg_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database(), current_user, current_setting('transaction_read_only');")
            db_name, db_user, is_read_only = cur.fetchone()

            cur.execute(
                """
                SELECT table_name, table_type
                FROM information_schema.tables
                WHERE table_schema = 'public'
                ORDER BY table_name;
                """
            )
            objects = [{"name": row[0], "type": row[1]} for row in cur.fetchall()]

    return {
        "connected": True,
        "database": db_name,
        "user": db_user,
        "read_only_enforced": is_read_only == "on",
        "public_objects": objects,
    }