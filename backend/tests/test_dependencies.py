from modules.schema_extractor import parse_sql_to_schema
from modules.dependency_analysis import analyze_schema_dependencies


def test_direct_and_indirect_dependencies():
    sample_sql = """
    CREATE TABLE departments (dept_id INT PRIMARY KEY, dept_name VARCHAR(100));
    CREATE TABLE employees (
        id INT PRIMARY KEY,
        name VARCHAR(100),
        department_id INT REFERENCES departments(dept_id),
        salary DECIMAL(10, 2)
    );
    CREATE TABLE projects (
        project_id INT PRIMARY KEY,
        dept_id INT REFERENCES departments(dept_id),
        lead_employee_id INT REFERENCES employees(id)
    );
    CREATE VIEW high_earner_projects AS
    SELECT e.id, e.name, e.salary, p.project_id
    FROM employees e
    JOIN projects p ON e.id = p.lead_employee_id;
    """

    schema = parse_sql_to_schema(sample_sql)
    analysis = analyze_schema_dependencies(schema)

    dept_impact = analysis["impact_by_object"]["departments"]
    # Direct dependents of departments: employees and projects
    assert dept_impact["direct_dependents"] == ["employees", "projects"]
    # Indirect dependent of departments (2 hops away): high_earner_projects
    assert dept_impact["indirect_dependents"] == ["high_earner_projects"]
    assert dept_impact["total_affected_objects"] == 3

    # React Flow payload ready for Member 3
    assert len(analysis["react_flow"]["nodes"]) == 4
    assert len(analysis["react_flow"]["edges"]) == 5