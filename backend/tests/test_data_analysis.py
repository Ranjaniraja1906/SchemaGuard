import pandas as pd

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
