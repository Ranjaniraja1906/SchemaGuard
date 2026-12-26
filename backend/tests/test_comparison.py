from modules.schema_extractor import parse_sql_to_schema
from modules.comparison import compare_schemas


def test_employees_add_email_delete_salary():
    original_sql = """
    CREATE TABLE employees (
        id INT PRIMARY KEY,
        name VARCHAR(100),
        department VARCHAR(50),
        salary DECIMAL(10,2)
    );
    """
    proposed_sql = """
    CREATE TABLE employees (
        id INT PRIMARY KEY,
        name VARCHAR(100),
        department VARCHAR(50),
        email VARCHAR(100)
    );
    """

    orig = parse_sql_to_schema(original_sql)
    prop = parse_sql_to_schema(proposed_sql)
    result = compare_schemas(orig, prop)

    changes_by_obj = {c["object_name"]: c for c in result["changes"]}

    assert "employees.email" in changes_by_obj
    assert changes_by_obj["employees.email"]["change_type"] == "ADDED"
    assert changes_by_obj["employees.email"]["flag_color"] == "GREEN"

    assert "employees.salary" in changes_by_obj
    assert changes_by_obj["employees.salary"]["change_type"] == "DELETED"
    assert changes_by_obj["employees.salary"]["flag_color"] == "RED"
    assert changes_by_obj["employees.salary"]["risk_level"] == "CRITICAL"


def test_datatype_modification_and_table_deletion():
    original_sql = """
    CREATE TABLE departments (dept_id INT PRIMARY KEY, dept_name VARCHAR(50));
    CREATE TABLE temp_logs (log_id INT PRIMARY KEY);
    """
    proposed_sql = """
    CREATE TABLE departments (dept_id INT PRIMARY KEY, dept_name VARCHAR(150));
    """

    result = compare_schemas(
        parse_sql_to_schema(original_sql),
        parse_sql_to_schema(proposed_sql),
    )

    types = {(c["object_name"], c["change_type"], c["flag_color"]) for c in result["changes"]}
    assert ("departments.dept_name", "MODIFIED", "YELLOW") in types
    assert ("temp_logs", "DELETED", "RED") in types