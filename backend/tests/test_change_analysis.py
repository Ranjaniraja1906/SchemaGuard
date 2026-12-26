from modules.change_analysis import analyze_changes
from modules.comparison import compare_schemas
from modules.dependency_analysis import enrich_changes_with_dependencies
from modules.schema_extractor import parse_sql_to_schema

OLD = "CREATE TABLE e (id INT PRIMARY KEY, name VARCHAR(50), salary INT);"
NEW = "CREATE TABLE e (id INT PRIMARY KEY, name VARCHAR(3) NOT NULL);"
ROWS = [{"id": 1, "name": "Asha", "salary": 10}, {"id": 2, "name": None, "salary": None}]


def fake_fetch(table, limit, offset):
    return {"records": ROWS[offset:offset + limit], "total_rows": len(ROWS)}


def test_member1_changes_are_analyzed():
    old = parse_sql_to_schema(OLD)
    result = compare_schemas(old, parse_sql_to_schema(NEW))
    result = analyze_changes(enrich_changes_with_dependencies(result, old), fake_fetch)
    counts = {c["analysis_type"]: c["data_impact"]["affected_rows"] for c in result["changes"]}
    assert counts == {"SHRINK_VARCHAR": 1, "SET_NOT_NULL": 1, "DROP_COLUMN": 1}
