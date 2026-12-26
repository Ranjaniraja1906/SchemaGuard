import pandas as pd
import pytest

from modules.change_analysis import analyze_changes, to_data_change
from modules.constraint_changes import add_constraint_changes
from modules.data_impact import analyze_impact


def table(columns=("a", "b"), defaults=None, uniques=(), checks=(), indexes=()):
    return {"columns": {c: {"type": "integer", "default": (defaults or {}).get(c)} for c in columns},
            "unique_constraints": list(uniques),
            "check_constraints": [{"definition": d} for d in checks],
            "indexes": list(indexes)}


def compare(old, new, sql, changes=()):
    return add_constraint_changes({"changes": list(changes)}, {"tables": {"t": old}},
                                  {"tables": {"t": new}}, sql)["changes"]


def test_composite_unique_is_detected_and_counted():
    changes = compare(table(), table(), "CREATE TABLE t (a INT, b INT, UNIQUE (a, b));")
    assert changes[0]["columns"] == ["a", "b"]
    rows = [{"a": 1, "b": 2}, {"a": 1, "b": 2}, {"a": 1, "b": 3}]
    result = analyze_changes(
        {"changes": changes},
        lambda name, limit, offset: {"records": rows[offset:offset + limit], "total_rows": 3})
    assert result["changes"][0]["data_impact"]["affected_rows"] == 2


def test_existing_composite_unique_is_not_reported_as_removed():
    index = {"index_name": "t_a_b_key", "unique": True,
             "definition": "CREATE UNIQUE INDEX t_a_b_key ON public.t USING btree (a, b)"}
    old = table(uniques=["a", "b"], indexes=[index])
    false_alarm = {"change_id": "CHG-001", "table_name": "t", "object_type": "UNIQUE_CONSTRAINT",
                   "change_type": "DELETED", "object_name": "t.a", "risk_level": "LOW"}
    assert compare(old, table(), "CREATE TABLE t (a INT, b INT, UNIQUE (a, b));", [false_alarm]) == []


def test_default_change():
    old = table(defaults={"a": "'x'::character varying"})
    assert compare(old, table(defaults={"a": "'x'"}), "") == []
    changes = compare(old, table(defaults={"a": "'y'"}), "")
    assert to_data_change(changes[0])["change_type"] == "NO_DATA_EFFECT"


def test_check_change_is_unsupported():
    old = table(checks=["CHECK ((a > 0))"])
    assert compare(old, table(), "CREATE TABLE t (a INT, b INT, CHECK (a > 0));") == []
    changes = compare(old, table(), "CREATE TABLE t (a INT, b INT, CHECK (a > 5));")
    assert to_data_change(changes[0])["change_type"] == "UNSUPPORTED"


@pytest.mark.parametrize("change, values, expected", [
    ({"change_type": "NARROW_NUMERIC", "precision": 5, "scale": 1}, [1.25, 10000, 3], 2),
    ({"change_type": "TIMESTAMP_TO_DATE"}, ["2026-01-01T00:00:00", "2026-01-01T09:30:00"], 1),
])
def test_number_and_date_narrowing(change, values, expected):
    df = pd.DataFrame({"a": values}, dtype=object)
    assert analyze_impact({**change, "column": "a"}, df)["affected_rows"] == expected


def test_with_real_parser():
    pytest.importorskip("sqlglot")
    from modules.comparison import compare_schemas
    from modules.schema_extractor import parse_sql_to_schema

    old = parse_sql_to_schema("CREATE TABLE t (a INT, b INT DEFAULT 1);")
    sql = "CREATE TABLE t (a INT CHECK (a > 0), b INT DEFAULT 2, UNIQUE (a, b));"
    new = parse_sql_to_schema(sql)
    result = add_constraint_changes(compare_schemas(old, new), old, new, sql)
    assert sorted(c["object_type"] for c in result["changes"]) == [
        "CHECK_CONSTRAINT", "DEFAULT", "UNIQUE_CONSTRAINT"]
