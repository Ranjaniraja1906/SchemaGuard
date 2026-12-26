from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from modules.fetch_data import (
    fetch_table_records_via_rest,
    test_postgres_readonly_connection,
)
from modules.schema_extractor import extract_live_schema, parse_sql_to_schema
from modules.comparison import compare_schemas

app = FastAPI(
    title="SchemaGuard API",
    description="Data-Aware Database Migration Impact, Risk and Reversibility Analyzer",
    version="0.3.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class SQLParseRequest(BaseModel):
    sql: str


class CompareSQLRequest(BaseModel):
    original_sql: str
    proposed_sql: str


@app.get("/")
def health_check():
    return {
        "status": "ok",
        "project": "SchemaGuard",
        "module": "Milestone 5 - Schema Comparison Engine",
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


@app.post("/api/schema/compare-live")
def compare_live_with_proposed_sql(payload: SQLParseRequest):
    """Compare the live Supabase PostgreSQL schema against proposed SQL."""
    try:
        original_schema = extract_live_schema()
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to extract live schema: {exc}",
        )
    proposed_schema = parse_sql_to_schema(payload.sql)
    return compare_schemas(original_schema, proposed_schema)


@app.post("/api/schema/compare-sql")
def compare_two_sql_schemas(payload: CompareSQLRequest):
    """Compare an original SQL schema against a proposed SQL schema."""
    original_schema = parse_sql_to_schema(payload.original_sql)
    proposed_schema = parse_sql_to_schema(payload.proposed_sql)
    return compare_schemas(original_schema, proposed_schema)