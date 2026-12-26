import copy

import pytest

from modules.change_analysis import analyze_changes, to_data_change


def change(obj, action, old=None, new=None, name="e.name"):
    return {"change_id": "CHG-001", "object_type": obj, "change_type": action,
            "old_definition": old, "new_definition": new, "table_name": "e",
            "object_name": name, "dependencies": {"total_affected_objects": 0}}


def fetcher(rows):
    return lambda table, limit, offset: {"records": rows[offset:offset + limit],
                                         "total_rows": len(rows)}


def run(item, rows):
    return analyze_changes({"changes": [item]}, fetcher(rows))["changes"][0]


@pytest.mark.parametrize("item, expected", [
    (change("TABLE", "DELETED", name="e"), "DROP_TABLE"),
    (change("TABLE", "ADDED", name="e"), "NO_DATA_EFFECT"),
    (change("COLUMN", "DELETED"), "DROP_COLUMN"),
    (change("COLUMN", "ADDED", new={"nullable": True}), "NO_DATA_EFFECT"),
    (change("COLUMN", "ADDED", new={"nullable": False, "default": None}), "ADD_REQUIRED_COLUMN"),
    (change("COLUMN_TYPE", "MODIFIED", "character varying(50)", "character varying(3)"), "SHRINK_VARCHAR"),
    (change("COLUMN_TYPE", "MODIFIED", "character varying(3)", "character varying(50)"), "NO_DATA_EFFECT"),
    (change("COLUMN_TYPE", "MODIFIED", "character varying(3)", "text"), "NO_DATA_EFFECT"),
    (change("COLUMN_TYPE", "MODIFIED", "character varying", "character varying(3)"), "SHRINK_VARCHAR"),
    (change("COLUMN_TYPE", "MODIFIED", "bigint", "integer"), "NARROW_INTEGER"),
    (change("COLUMN_TYPE", "MODIFIED", "timestamp without time zone", "date"), "UNSUPPORTED"),
    (change("NOT_NULL_CONSTRAINT", "MODIFIED", "NULLABLE", "NOT NULL"), "SET_NOT_NULL"),
    (change("NOT_NULL_CONSTRAINT", "MODIFIED", "NOT NULL", "NULLABLE"), "NO_DATA_EFFECT"),
    (change("UNIQUE_CONSTRAINT", "ADDED"), "ADD_UNIQUE"),
    (change("PRIMARY_KEY", "MODIFIED", ["id"], ["name"]), "SET_PRIMARY_KEY"),
    (change("CHECK_CONSTRAINT", "ADDED"), "UNSUPPORTED"),
])
def test_classification(item, expected):
    assert to_data_change(item)["change_type"] == expected


def test_duplicate_rows_are_allowed():
    result = run(change("COLUMN", "DELETED"), [{"name": "a"}, {"name": "a"}])
    assert result["data_impact"]["affected_rows"] == 2


def test_input_is_not_changed():
    original = {"changes": [change("COLUMN", "DELETED")]}
    before = copy.deepcopy(original)
    analyze_changes(original, fetcher([{"name": "a"}]))
    assert original == before


def test_unreadable_data_is_unknown():
    result = analyze_changes({"changes": [change("COLUMN", "DELETED")]},
                             lambda *args: {})["changes"][0]
    assert result["support_status"] == "UNAVAILABLE"
    assert result["risk_score"]["risk_level"] == "UNKNOWN"


def test_member1_changes_are_analyzed():
    pytest.importorskip("sqlglot")
    from modules.comparison import compare_schemas
    from modules.dependency_analysis import enrich_changes_with_dependencies
    from modules.schema_extractor import parse_sql_to_schema

    old = parse_sql_to_schema("CREATE TABLE e (id INT PRIMARY KEY, name VARCHAR(50), salary INT);")
    new = parse_sql_to_schema("CREATE TABLE e (id INT PRIMARY KEY, name VARCHAR(3) NOT NULL);")
    rows = [{"id": 1, "name": "Asha", "salary": 10}, {"id": 2, "name": None, "salary": None}]
    comparison = enrich_changes_with_dependencies(compare_schemas(old, new), old)
    result = analyze_changes(comparison, fetcher(rows))
    counts = {c["analysis_type"]: c["data_impact"]["affected_rows"] for c in result["changes"]}
    assert counts == {"SHRINK_VARCHAR": 1, "SET_NOT_NULL": 1, "DROP_COLUMN": 1}
