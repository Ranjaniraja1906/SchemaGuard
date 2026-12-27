import pandas as pd
import pytest

from modules.change_analysis import to_data_change
from modules.constraint_changes import add_constraint_changes
from modules.data_impact import analyze_impact


def df(values):
    return pd.DataFrame({"a": values}, dtype=object)


@pytest.mark.parametrize("new_type, low, high", [
    ("smallint", -32768, 32767), ("integer", -2147483648, 2147483647)])
def test_integer_boundaries(new_type, low, high):
    change = {"change_type": "NARROW_INTEGER", "column": "a", "new_type": new_type}
    assert analyze_impact(change, df([low, high]))["affected_rows"] == 0
    assert analyze_impact(change, df([low - 1, high + 1]))["affected_rows"] == 2


@pytest.mark.parametrize("kind", ["ADD_UNIQUE", "SET_PRIMARY_KEY"])
def test_one_and_one_point_zero_are_repeats(kind):
    assert analyze_impact({"change_type": kind, "column": "a"}, df([1, 1.0]))["affected_rows"] == 2


def test_fraction_of_a_second_is_a_time():
    values = ["2026-01-01T00:00:00", "2026-01-01T00:00:00.000", "2026-01-01T00:00:00.5",
              "2026-01-01T00:00:00+05:30"]
    change = {"change_type": "TIMESTAMP_TO_DATE", "column": "a"}
    assert analyze_impact(change, df(values))["affected_rows"] == 1


def run(old, sql, new_checks=(), prior=()):
    new = {"columns": {}, "check_constraints": [{"definition": d} for d in new_checks]}
    return add_constraint_changes(
        {"changes": list(prior)}, {"tables": {"t": {"columns": {}, **old}}},
        {"tables": {"t": new}}, sql)["changes"]


def test_dropped_single_unique_is_kept_when_composite_remains():
    indexes = [{"unique": True, "index_name": name, "definition": f"ON t ({cols})"}
               for name, cols in (("t_a_key", "a"), ("t_a_b_key", "a, b"))]
    dropped = {"change_id": "CHG-001", "table_name": "t", "object_type": "UNIQUE_CONSTRAINT",
               "object_name": "t.a", "change_type": "DELETED", "risk_level": "LOW"}
    old = {"indexes": indexes, "unique_constraints": ["a", "b"]}
    assert run(old, "CREATE TABLE t (a INT, b INT, UNIQUE (a, b));", prior=[dropped]) == [dropped]


@pytest.mark.parametrize("before, after, action", [
    ([], ["CHECK (a > 0)"], "ADDED"),
    (["CHECK (a > 0)"], [], "DELETED"),
    (["CHECK (a > 0)"], ["CHECK (a > 5)"], "MODIFIED")])
def test_check_action_and_evidence(before, after, action):
    old = {"check_constraints": [{"definition": d} for d in before]}
    change = run(old, "", after)[0]
    assert (change["change_type"], change["evidence_state"]) == (action, "UNSUPPORTED")


@pytest.mark.parametrize("column_type, same", [("numeric(10,2)", True), ("text", False)])
def test_numeric_default(column_type, same):
    def table(value):
        return {"tables": {"t": {"columns": {"a": {"type": column_type, "default": value}}}}}
    result = add_constraint_changes({"changes": []}, table("0.00"), table("0"), "")
    assert (result["changes"] == []) is same


def test_new_table_constraints_are_listed():
    proposed = {"tables": {"n": {"columns": {"a": {"default": "1"}}}}}
    sql = "CREATE TABLE n (a INT DEFAULT 1, UNIQUE (a), CHECK (a > 0));"
    changes = add_constraint_changes({"changes": []}, {"tables": {}}, proposed, sql)["changes"]
    kinds = {c["object_type"]: to_data_change(c)["change_type"] for c in changes}
    assert kinds == {"DEFAULT": "NO_DATA_EFFECT", "UNIQUE_CONSTRAINT": "NO_DATA_EFFECT",
                     "CHECK_CONSTRAINT": "UNSUPPORTED"}


def test_api_accepts_the_extra_fields(monkeypatch):
    routes = pytest.importorskip("modules.analysis_routes")
    rows = {"child": [{"a": 1}, {"a": 9}], "parent": [{"id": 1}]}
    monkeypatch.setattr(routes, "fetch_page",
                        lambda name, limit, offset: rows[name][offset:offset + limit])
    change = routes.Change(change_type="ADD_FOREIGN_KEY", table="child", column="a",
                           ref_table="parent", ref_column="id")
    assert routes.analyze(change)["affected_rows"] == 1
    assert routes.reversibility("DROP_COLUMN", affected_rows=0)["evidence"] == "USER-REPORTED"
