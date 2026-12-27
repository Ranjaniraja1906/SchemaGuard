"""Milestone 13: API endpoints."""
from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from modules.change_analysis import analyze_changes
from modules.comparison import compare_schemas
from modules.constraint_changes import add_constraint_changes
from modules.data_impact import analyze_impact, load_table
from modules.dependency_analysis import enrich_changes_with_dependencies
from modules.fetch_data import fetch_table_records_via_rest
from modules.recoverability import check_reversibility
from modules.risk_scoring import score_risk
from modules.schema_extractor import extract_live_schema, parse_sql_to_schema

router = APIRouter()


def fetch_page(table, limit, offset):
    return fetch_table_records_via_rest(table, limit=limit, offset=offset)["records"]


class Change(BaseModel):
    change_type: str
    table: str
    column: Optional[str] = None
    columns: Optional[list[str]] = None
    new_length: Optional[int] = Field(None, gt=0)
    new_type: Optional[str] = None
    precision: Optional[int] = Field(None, gt=0)
    scale: Optional[int] = Field(None, ge=0)
    ref_table: Optional[str] = None
    ref_column: Optional[str] = None


class RiskInput(BaseModel):
    change_type: str
    dependency_count: Optional[int] = Field(None, ge=0)
    affected_rows: Optional[int] = Field(None, ge=0)
    total_rows: Optional[int] = Field(None, ge=0)


@router.post("/api/data/analyze-impact")
def analyze(change: Change):
    if change.change_type == "SHRINK_VARCHAR" and change.new_length is None:
        return {"evidence": "UNAVAILABLE", "note": "new_length is required"}
    try:
        df = load_table(fetch_page, change.table)
        ref_df = None
        if change.change_type == "ADD_FOREIGN_KEY" and change.ref_table:
            ref_df = load_table(fetch_page, change.ref_table)
    except Exception as error:
        print(f"Fetch failed: {error}")
        return {"evidence": "UNAVAILABLE", "note": "Could not read table data"}
    return analyze_impact(change.model_dump(exclude_none=True), df, ref_df)


@router.post("/api/risk/score")
def risk(data: RiskInput):
    # Numbers sent by the caller are not verified by us
    return score_risk(**data.model_dump(), evidence="USER-REPORTED")


@router.get("/api/reversibility/check")
def reversibility(change_type: str, has_backup: bool = False,
                  affected_rows: Optional[int] = None):
    result = check_reversibility(change_type, has_backup, affected_rows)
    if affected_rows is not None and result["evidence"] != "UNAVAILABLE":
        result["evidence"] = "USER-REPORTED"  # the count was not checked by us
    return result


class SQLInput(BaseModel):
    sql: str


@router.post("/api/data/analyze-sql")
def analyze_sql(payload: SQLInput):
    """Compare live schema with proposed SQL, then measure impact on real rows."""
    try:
        original = extract_live_schema()
    except Exception as error:
        print(f"Schema read failed: {error}")
        raise HTTPException(status_code=500, detail="Failed to read live schema")
    proposed = parse_sql_to_schema(payload.sql)
    if not proposed["tables"]:
        # Otherwise every live table would be reported as deleted
        raise HTTPException(status_code=400, detail="No CREATE TABLE statement could be parsed")
    comparison = add_constraint_changes(compare_schemas(original, proposed),
                                        original, proposed, payload.sql)
    comparison = enrich_changes_with_dependencies(comparison, original)
    return analyze_changes(comparison, fetch_table_records_via_rest, schema=original)
