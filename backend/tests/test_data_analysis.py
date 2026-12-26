import pandas as pd
import pytest

from modules.data_impact import analyze_impact, load_table
from modules.recoverability import check_reversibility
from modules.risk_scoring import score_risk

DF = pd.DataFrame({"email": ["a@x.com", "a@x.com", None, None, "longer@example.com"]})


def run(kind, **extra):
    change = {"change_type": kind, "table": "t", "column": "email", **extra}
    return analyze_impact(change, DF)["affected_rows"]


def test_counts():
    assert run("SET_NOT_NULL") == 2
    assert run("ADD_UNIQUE") == 2
    assert run("SHRINK_VARCHAR", new_length=10) == 1
    assert run("DROP_COLUMN") == 3
    assert run("DROP_TABLE") == 5


def test_pagination():
    data = [{"id": i} for i in range(25)]
    df = load_table(lambda t, limit, offset: data[offset:offset + limit], "t", 10)
    assert len(df) == 25


def test_missing_data_is_not_low_risk():
    assert score_risk("SET_NOT_NULL")["risk_level"] == "UNKNOWN"


def test_drop_needs_backup():
    assert check_reversibility("DROP_COLUMN")["data_recoverable"] is False


def test_bad_or_missing_new_length():
    for extra in ({}, {"new_length": None}, {"new_length": 0}, {"new_length": "5"}):
        result = analyze_impact({"change_type": "SHRINK_VARCHAR", "column": "email", **extra}, DF)
        assert result["evidence"] == "UNAVAILABLE"


def test_whole_numbers_stay_whole():
    df = load_table(lambda t, limit, offset: [{"a": 1}, {"a": None}][offset:offset + limit], "t")
    change = {"change_type": "SHRINK_VARCHAR", "column": "a", "new_length": 1}
    assert analyze_impact(change, df)["affected_rows"] == 0


def test_empty_table_and_missing_column():
    empty = load_table(lambda *args: [], "t", columns=["email"])
    assert list(empty.columns) == ["email"]
    change = {"change_type": "DROP_COLUMN", "column": "email"}
    assert analyze_impact(change, empty)["affected_rows"] == 0
    change["column"] = "missing"
    assert analyze_impact(change, DF)["evidence"] == "UNAVAILABLE"


def test_unexpected_response():
    with pytest.raises(ValueError):
        load_table(lambda *args: {"error": "no"}, "t")


def test_composite_unique_and_foreign_key():
    df = pd.DataFrame({"a": [1, 1, 1], "b": [2, 2, 3]})
    assert analyze_impact({"change_type": "ADD_UNIQUE", "columns": ["a", "b"]}, df)["affected_rows"] == 2
    parent = pd.DataFrame({"id": [2]})
    change = {"change_type": "ADD_FOREIGN_KEY", "column": "b", "ref_column": "id"}
    assert analyze_impact(change, df, parent)["affected_rows"] == 1


def test_backup_and_zero_rows():
    assert check_reversibility("DROP_TABLE", has_backup=True)["status"] == "PARTIALLY_RECOVERABLE"
    assert check_reversibility("DROP_TABLE")["status"] == "NOT_RECOVERABLE"
    assert check_reversibility("DROP_COLUMN", affected_rows=0)["data_recoverable"] is True
    assert check_reversibility("NO_DATA_EFFECT")["status"] == "RECOVERABLE"


def test_risk_levels():
    assert score_risk("DROP_TABLE", dependency_count=3)["risk_level"] == "UNKNOWN"
    assert score_risk("DROP_COLUMN", 3, 10, 10)["risk_level"] == "CRITICAL"
    assert score_risk("NO_DATA_EFFECT", 0, 0, 0)["risk_level"] == "LOW"
