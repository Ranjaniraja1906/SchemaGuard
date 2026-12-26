import os
import random
from pathlib import Path
import psycopg
from dotenv import load_dotenv

# Load backend/.env
ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)

random.seed(42)  # Reproducible dataset for team testing and research evaluation

DEPARTMENT_NAMES = [
    ("Engineering", "Chennai"),
    ("Data Science", "Bengaluru"),
    ("Cloud Operations", "Hyderabad"),
    ("Cybersecurity", "Chennai"),
    ("Product Management", "Bengaluru"),
    ("Quality Assurance", "Pune"),
    ("DevOps", "Hyderabad"),
    ("UI/UX Design", "Mumbai"),
    ("Finance", "Mumbai"),
    ("Human Resources", "Chennai"),
    ("Legal & Compliance", "Delhi"),
    ("Customer Success", "Bengaluru"),
    ("Enterprise Sales", "Mumbai"),
    ("Marketing Analytics", "Delhi"),
    ("Supply Chain", "Pune"),
    ("Database Reliability", "Chennai"),
    ("AI Research", "Bengaluru"),
    ("IT Support", "Hyderabad"),
    ("Internal Audit", "Mumbai"),
    ("Business Intelligence", "Pune"),
]

FIRST_NAMES = [
    "Aarav", "Divya", "Karthik", "Meera", "Rohan", "Ananya", "Vikram", "Priya",
    "Siddharth", "Kavya", "Arjun", "Sneha", "Nikhil", "Lakshmi", "Pranav", "Nisha",
    "Varun", "Deepika", "Harish", "Swathi", "Aditya", "Shruti", "Rahul", "Pooja",
]

LAST_NAMES = [
    "Kumar", "Nair", "Raj", "Iyer", "Sharma", "Menon", "Patel", "Reddy",
    "Krishnan", "Verma", "Subramanian", "Gupta", "Rao", "Pillai", "Joshi", "Das",
]

ROLES = ["Backend Engineer", "Data Analyst", "Tech Lead", "QA Engineer", "Architect", "DBA"]
PAY_MONTHS = ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12"]


DDL_SQL = """
DROP VIEW IF EXISTS department_payroll_summary CASCADE;
DROP VIEW IF EXISTS high_earner_projects CASCADE;
DROP TABLE IF EXISTS payroll_records CASCADE;
DROP TABLE IF EXISTS assignments CASCADE;
DROP TABLE IF EXISTS projects CASCADE;
DROP TABLE IF EXISTS employees CASCADE;
DROP TABLE IF EXISTS departments CASCADE;

CREATE TABLE departments (
    dept_id INT PRIMARY KEY,
    dept_name VARCHAR(100) UNIQUE NOT NULL,
    location VARCHAR(100) DEFAULT 'Chennai'
);

CREATE TABLE employees (
    id INT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    department_id INT REFERENCES departments(dept_id),
    department VARCHAR(50),
    salary DECIMAL(10, 2) NOT NULL CHECK (salary > 0)
);

CREATE TABLE projects (
    project_id INT PRIMARY KEY,
    project_name VARCHAR(120) NOT NULL,
    dept_id INT REFERENCES departments(dept_id),
    lead_employee_id INT REFERENCES employees(id),
    budget DECIMAL(12, 2) DEFAULT 0.00
);

CREATE TABLE assignments (
    assignment_id INT PRIMARY KEY,
    employee_id INT NOT NULL REFERENCES employees(id),
    project_id INT NOT NULL REFERENCES projects(project_id),
    role VARCHAR(60) NOT NULL,
    hours_allocated INT NOT NULL CHECK (hours_allocated > 0)
);

CREATE TABLE payroll_records (
    payroll_id INT PRIMARY KEY,
    employee_id INT NOT NULL REFERENCES employees(id),
    pay_month VARCHAR(7) NOT NULL,
    gross_pay DECIMAL(10, 2) NOT NULL CHECK (gross_pay > 0),
    bonus DECIMAL(10, 2) DEFAULT 0.00
);

CREATE INDEX idx_employees_department ON employees(department_id);
CREATE INDEX idx_assignments_employee ON assignments(employee_id);
CREATE INDEX idx_assignments_project ON assignments(project_id);
CREATE INDEX idx_payroll_employee ON payroll_records(employee_id);

CREATE VIEW high_earner_projects AS
SELECT
    e.id AS employee_id,
    e.name,
    e.salary,
    p.project_name
FROM employees e
JOIN projects p ON e.id = p.lead_employee_id
WHERE e.salary >= 70000;

CREATE VIEW department_payroll_summary AS
SELECT
    d.dept_id,
    d.dept_name,
    COUNT(DISTINCT e.id) AS employee_count,
    SUM(pr.gross_pay + COALESCE(pr.bonus, 0)) AS total_payout
FROM departments d
JOIN employees e ON d.dept_id = e.department_id
JOIN payroll_records pr ON e.id = pr.employee_id
GROUP BY d.dept_id, d.dept_name;
"""


def main():
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        raise ValueError("Missing DATABASE_URL in backend/.env")

    print("1/4 Connecting to Supabase PostgreSQL...")
    with psycopg.connect(database_url, connect_timeout=15) as conn:
        with conn.cursor() as cur:
            print("2/4 Creating 5 tables, 4 indexes, and 2 views...")
            cur.execute(DDL_SQL)

            # Generate data in memory
            dept_rows = [
                (i + 1, name, loc) for i, (name, loc) in enumerate(DEPARTMENT_NAMES)
            ]

            emp_rows = []
            for emp_id in range(1, 2501):
                dept_id, dept_name, _ = random.choice(dept_rows)
                full_name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
                salary = round(random.uniform(42000, 145000), 2)
                emp_rows.append((emp_id, full_name, dept_id, dept_name, salary))

            proj_rows = []
            for proj_id in range(1, 151):
                dept_id, dept_name, _ = random.choice(dept_rows)
                lead_id = random.randint(1, 2500)
                budget = round(random.uniform(50000, 950000), 2)
                proj_rows.append((proj_id, f"{dept_name} Initiative {proj_id}", dept_id, lead_id, budget))

            assign_rows = []
            for assign_id in range(1, 4001):
                assign_rows.append(
                    (
                        assign_id,
                        random.randint(1, 2500),
                        random.randint(1, 150),
                        random.choice(ROLES),
                        random.choice([10, 15, 20, 30, 40]),
                    )
                )

            payroll_rows = []
            for pay_id in range(1, 5001):
                emp_id = random.randint(1, 2500)
                gross = round(random.uniform(3500, 12000), 2)
                bonus = round(random.choice([0, 0, 0, 500, 1200, 2500]), 2)
                payroll_rows.append((pay_id, emp_id, random.choice(PAY_MONTHS), gross, bonus))

            print("3/4 Bulk-loading 11,670 rows using PostgreSQL COPY...")
            with cur.copy("COPY departments (dept_id, dept_name, location) FROM STDIN") as copy:
                for r in dept_rows:
                    copy.write_row(r)

            with cur.copy("COPY employees (id, name, department_id, department, salary) FROM STDIN") as copy:
                for r in emp_rows:
                    copy.write_row(r)

            with cur.copy("COPY projects (project_id, project_name, dept_id, lead_employee_id, budget) FROM STDIN") as copy:
                for r in proj_rows:
                    copy.write_row(r)

            with cur.copy("COPY assignments (assignment_id, employee_id, project_id, role, hours_allocated) FROM STDIN") as copy:
                for r in assign_rows:
                    copy.write_row(r)

            with cur.copy("COPY payroll_records (payroll_id, employee_id, pay_month, gross_pay, bonus) FROM STDIN") as copy:
                for r in payroll_rows:
                    copy.write_row(r)

            # Refresh Supabase REST API schema cache
            cur.execute("NOTIFY pgrst, 'reload schema';")

        conn.commit()

    print("4/4 Done! Loaded 11,670 rows across 5 tables + 2 views in Supabase.")


if __name__ == "__main__":
    main()