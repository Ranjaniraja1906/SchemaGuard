from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from modules.fetch_data import (
    fetch_table_records_via_rest,
    test_postgres_readonly_connection,
)
from modules.schema_extractor import extract_live_schema, parse_sql_to_schema
from modules.comparison import compare_schemas
from modules.dependency_analysis import (
    analyze_schema_dependencies,
    enrich_changes_with_dependencies,
)

app = FastAPI(
    title="SchemaGuard API",
    description="Data-Aware Database Migration Impact, Risk and Reversibility Analyzer",
    version="1.1.0",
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
        "module": "Milestone 7 - Large Dataset Pagination & Full Schema Analysis API",
    }


@app.get("/api/connection/test")
def test_connections():
    """Test both Supabase REST API and Read-Only PostgreSQL connection."""
    rest_result = fetch_table_records_via_rest("employees", limit=5, offset=0)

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
            "total_rows": rest_result["total_rows"],
        },
        "postgresql_readonly": pg_result,
    }


@app.get("/api/tables/{table_name}/records")
def get_table_records(table_name: str, limit: int = 50, offset: int = 0):
    """Fetch paginated records + total row count from a Supabase table via REST API."""
    return fetch_table_records_via_rest(table_name, limit=limit, offset=offset)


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


@app.get("/api/schema/dependencies/live")
def get_live_dependencies():
    """Analyze direct & indirect dependencies in the live Supabase PostgreSQL database."""
    try:
        live_schema = extract_live_schema()
        return analyze_schema_dependencies(live_schema)
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to analyze live dependencies: {exc}",
        )


@app.post("/api/schema/compare-live")
def compare_live_with_proposed_sql(payload: SQLParseRequest):
    """Compare live Supabase schema against proposed SQL and attach NetworkX dependency impact."""
    try:
        original_schema = extract_live_schema()
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to extract live schema: {exc}",
        )
    proposed_schema = parse_sql_to_schema(payload.sql)
    comparison = compare_schemas(original_schema, proposed_schema)
    return enrich_changes_with_dependencies(comparison, original_schema)


@app.post("/api/schema/compare-sql")
def compare_two_sql_schemas(payload: CompareSQLRequest):
    """Compare two SQL schemas and attach NetworkX direct & indirect dependency impact."""
    original_schema = parse_sql_to_schema(payload.original_sql)
    proposed_schema = parse_sql_to_schema(payload.proposed_sql)
    comparison = compare_schemas(original_schema, proposed_schema)
    return enrich_changes_with_dependencies(comparison, original_schema)

from modules.analysis_routes import router as analysis_router
app.include_router(analysis_router)

from modules.primary_key_routes import router as primary_key_router
app.include_router(primary_key_router)

from modules.primary_key_routes import router as primary_key_router
app.include_router(primary_key_router)
