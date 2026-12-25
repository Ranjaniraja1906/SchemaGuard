from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from modules.fetch_data import (
    fetch_table_records_via_rest,
    test_postgres_readonly_connection,
)
from modules.schema_extractor import extract_live_schema, parse_sql_to_schema

app = FastAPI(
    title="SchemaGuard API",
    description="Data-Aware Database Migration Impact, Risk and Reversibility Analyzer",
    version="0.2.0",
)

# Allow Member 3's React + Vite frontend (localhost:5173) to call this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class SQLParseRequest(BaseModel):
    sql: str


@app.get("/")
def health_check():
    return {
        "status": "ok",
        "project": "SchemaGuard",
        "module": "Milestone 4 - Schema Extraction & SQLGlot Parsing",
    }


@app.get("/api/connection/test")
def test_connections():
    """Test both Supabase REST API and Read-Only PostgreSQL connection."""
    rest_result = fetch_table_records_via_rest("employees")

    try:
        pg_result = test_postgres_readonly_connection()
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"PostgreSQL connection failed: {exc}",
        )

    return {
        "status": "connected",
        "supabase_rest": {
            "http_status": rest_result["http_status"],
            "sample_table": "employees",
            "row_count": rest_result["row_count"],
        },
        "postgresql_readonly": pg_result,
    }


@app.get("/api/tables/{table_name}/records")
def get_table_records(table_name: str):
    """Fetch records from a Supabase table via REST API."""
    return fetch_table_records_via_rest(table_name)


@app.get("/api/schema/live")
def get_live_schema():
    """Extract normalized schema metadata from the live Supabase PostgreSQL database."""
    try:
        return extract_live_schema()
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to extract live schema: {exc}",
        )


@app.post("/api/schema/parse-sql")
def parse_proposed_sql(payload: SQLParseRequest):
    """Parse proposed PostgreSQL DDL SQL using SQLGlot into normalized schema JSON."""
    return parse_sql_to_schema(payload.sql)