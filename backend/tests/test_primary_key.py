import pytest

from modules.comparison import compare_schemas
from modules.dependency_analysis import analyze_schema_dependencies
from modules.primary_key_analysis import add_primary_key_analysis, analyze_row_changes
from modules.schema_extractor import parse_sql_to_schema

USERS = "CREATE TABLE users (id int PRIMARY KEY, name text);"
ORDERS = "CREATE TABLE orders (id int PRIMARY KEY, user_id int REFERENCES users(id) {rule});"
ITEMS = ("CREATE TABLE items (id int PRIMARY KEY, "
         "order_id int REFERENCES orders(id) ON DELETE CASCADE);")
DATA = {
    "users": [{"id": 1, "name": "A"}, {"id": 2, "name": "B"}],
    "orders": [{"id": 10, "user_id": 1}, {"id": 11, "user_id": 1}],
    "items": [{"id": 100, "order_id": 10}],
}


def schema(rule=""):
    parsed = parse_sql_to_schema(USERS + ORDERS.format(rule=rule) + ITEMS)
    # The live database supplies each rule; the SQL parser does not keep it
    for table, text in (("orders", rule), ("items", "ON DELETE CASCADE")):
        for fk in parsed["tables"][table]["foreign_keys"]:
            fk["definition"] = f"FOREIGN KEY {text}"
    return parsed


def fetch(broken=()):
    def page(table, limit, offset):
        if table in broken:
            raise RuntimeError("forbidden")
        rows = DATA[table]
        return {"records": rows[offset:offset + limit], "total_rows": len(rows)}
    return page


def run(rows, rule="", broken=(), **kwargs):
    return analyze_row_changes(schema(rule), "users", rows, fetch(broken), **kwargs)


def test_deleted_key_reports_dependent_records():
    result = run([DATA["users"][1]])
    assert result["deleted_rows"][0]["primary_key"] == {"id": 1}
    assert result["affected_tables"] == {"orders": 2}
    assert result["risk_level"] == "HIGH"
    assert result["deleted_rows"][0]["dependencies"][0]["effect"] == "DATABASE_WOULD_BLOCK"


def test_cascade_is_followed():
    result = run([DATA["users"][1]], "ON DELETE CASCADE")
    assert result["affected_tables"] == {"items": 1, "orders": 2}
    assert result["total_affected_records"] == 3
    assert result["risk_level"] == "CRITICAL"


def test_no_dependent_records():
    result = run([DATA["users"][0]])
    assert result["total_affected_records"] == 0
    assert result["risk_level"] == "MEDIUM"


def test_unreadable_dependency_is_unknown_not_zero():
    result = run([DATA["users"][1]], broken=("orders",))
    assert result["status"] == "PARTIAL"
    assert result["total_affected_records"] is None
    assert result["affected_tables"] == {"orders": None}
    assert result["risk_level"] == "UNKNOWN"


def test_unreadable_table_is_unavailable():
    assert run([], broken=("users",))["status"] == "UNAVAILABLE"


def test_string_values_are_not_changes():
    result = run([{"id": "1", "name": "A"}, {"id": "2", "name": "B"}])
    assert not result["deleted_rows"] and not result["modified_keys"]


def test_key_edit_is_not_a_deletion():
    result = run([{"id": 9, "name": "A"}, DATA["users"][1]])
    assert result["deleted_rows"] == []
    assert result["modified_keys"][0]["new_primary_key"] == {"id": 9}
    assert result["affected_tables"] == {"orders": 2}


def test_declared_key_change_with_other_edits():
    result = run([{"id": 9, "name": "Z"}, DATA["users"][1]],
                 key_changes=[{"old": {"id": 1}, "new": {"id": 9}}])
    assert result["modified_keys"][0]["detection"] == "USER-REPORTED"


def test_duplicate_key_is_reported():
    result = run([{"id": 2, "name": "A"}, DATA["users"][1]])
    assert result["key_violations"] and result["modified_keys"]


def test_missing_key_column_is_rejected():
    with pytest.raises(ValueError):
        run([{"name": "A"}])


@pytest.mark.parametrize("new_users, kind", [
    ("CREATE TABLE users (id int, name text);", "PRIMARY_KEY_REMOVED"),
    ("CREATE TABLE users (id int, name text PRIMARY KEY);", "PRIMARY_KEY_COLUMNS_CHANGED"),
    ("CREATE TABLE users (name text);", "PRIMARY_KEY_COLUMN_REMOVED"),
])
def test_primary_key_schema_changes(new_users, kind):
    old = schema()
    new = parse_sql_to_schema(new_users + ORDERS.format(rule="") + ITEMS)
    result = add_primary_key_analysis(compare_schemas(old, new), old, new)
    change = next(c for c in result["changes"] if c["object_type"] == "PRIMARY_KEY")
    details = change["primary_key_analysis"]
    assert details["kind"] == kind
    assert [d["table"] for d in details["dependent_foreign_keys"]] == ["orders"]
    assert change["risk_level"] == "CRITICAL" and details["recommendations"]


def test_endpoints(monkeypatch):
    from fastapi.testclient import TestClient
    import main
    import modules.primary_key_routes as routes
    monkeypatch.setattr(routes, "load_live_schema", schema)
    monkeypatch.setattr(routes, "fetch_table_records_via_rest", fetch())
    client = TestClient(main.app)
    body = {"table": "users", "modified_rows": DATA["users"][1:]}
    assert client.post("/api/primary-key/row-impact", json=body).status_code == 400
    body["is_complete_dataset"] = True
    response = client.post("/api/primary-key/row-impact", json=body)
    assert response.json()["affected_tables"] == {"orders": 2}
    sql = ("CREATE TABLE users (id int, name text, CONSTRAINT pk PRIMARY KEY (id));"
           + ORDERS.format(rule="") + ITEMS)
    response = client.post("/api/primary-key/schema-impact", json={"sql": sql})
    assert response.json()["changes"] == []
    assert client.get("/api/primary-key/dependencies").json()["relationships"]
