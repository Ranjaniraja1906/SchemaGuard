"""Primary Key endpoints, kept separate so existing modules stay unchanged."""
import re

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from database.supabase_connection import get_readonly_pg_connection
from modules.comparison import compare_schemas
from modules.dependency_analysis import analyze_schema_dependencies
from modules.fetch_data import fetch_table_records_via_rest
from modules.primary_key_analysis import (
    add_primary_key_analysis, analyze_row_changes, list_foreign_keys,
)
from modules.schema_extractor import (
    extract_live_schema, extract_view_referenced_tables, parse_sql_to_schema,
)

router = APIRouter(prefix="/api/primary-key")

# The existing parser skips constraints written as "CONSTRAINT name PRIMARY KEY"
CONSTRAINT_NAME = re.compile(
    r'\bCONSTRAINT\s+(?:"[^"]+"|\w+)\s+(?=PRIMARY\s+KEY|FOREIGN\s+KEY)', re.IGNORECASE)


def load_live_schema():
    """The usual live schema, plus foreign key rules and view dependencies (SELECT only)."""
    try:
        schema = extract_live_schema()
        with get_readonly_pg_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT rel.relname, con.conname, pg_catalog.pg_get_constraintdef(con.oid)
                    FROM pg_catalog.pg_constraint con
                    JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                    JOIN pg_catalog.pg_namespace n ON n.oid = rel.relnamespace
                    WHERE n.nspname = 'public' AND con.contype = 'f';
                """)
                rules = {(table, name): text for table, name, text in cur.fetchall()}
                cur.execute("""
                    SELECT c.relname, pg_catalog.pg_get_viewdef(c.oid)
                    FROM pg_catalog.pg_class c
                    JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname = 'public' AND c.relkind = 'v';
                """)
                views = cur.fetchall()
    except Exception as error:
        print(f"Schema read failed: {error}")
        raise HTTPException(status_code=500, detail="Failed to read live schema")
    for table, info in schema["tables"].items():
        for fk in info["foreign_keys"]:
            fk["definition"] = rules.get((table, fk.get("constraint_name")))
    for name, definition in views:
        schema["views"][name] = {
            "definition": definition,
            "referenced_tables": extract_view_referenced_tables(definition or "")}
    return schema


class KeyChange(BaseModel):
    old: dict
    new: dict


class RowChanges(BaseModel):
    table: str
    modified_rows: list[dict]
    is_complete_dataset: bool = False
    key_changes: list[KeyChange] = Field(default_factory=list)


class SQLInput(BaseModel):
    sql: str


@router.post("/row-impact")
def row_impact(payload: RowChanges):
    if not payload.is_complete_dataset:
        raise HTTPException(status_code=400,
                            detail="Send every row of the table and set is_complete_dataset")
    try:
        return analyze_row_changes(load_live_schema(), payload.table, payload.modified_rows,
                                   fetch_table_records_via_rest,
                                   [pair.model_dump() for pair in payload.key_changes])
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post("/schema-impact")
def schema_impact(payload: SQLInput):
    original = load_live_schema()
    proposed = parse_sql_to_schema(CONSTRAINT_NAME.sub("", payload.sql))
    if not proposed["tables"]:
        raise HTTPException(status_code=400, detail="No CREATE TABLE statement could be parsed")
    result = add_primary_key_analysis(compare_schemas(original, proposed), original, proposed)
    return {
        "changes": [c for c in result["changes"] if c["object_type"] == "PRIMARY_KEY"],
        "unsupported_statements": result["unsupported_statements"],
    }


@router.get("/dependencies")
def dependencies():
    schema = load_live_schema()
    result = analyze_schema_dependencies(schema)
    result["relationships"] = list_foreign_keys(schema)
    return result
