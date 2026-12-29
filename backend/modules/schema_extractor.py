import re
import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError
from database.supabase_connection import get_readonly_pg_connection


def normalize_pg_type(raw_type: str) -> str:
    """Normalize PostgreSQL datatype aliases so live metadata and SQLGlot match."""
    if not raw_type:
        return "unknown"
    t = raw_type.strip().lower()
    # Remove spaces inside parentheses, e.g. 'numeric(10, 2)' -> 'numeric(10,2)'
    t = re.sub(r"\s*,\s*", ",", t)
    t = re.sub(r"\s*\(\s*", "(", t)
    t = re.sub(r"\s*\)", ")", t)

    # Map common PostgreSQL aliases to canonical forms
    t = re.sub(r"^varchar\b", "character varying", t)
    t = re.sub(r"^decimal\b", "numeric", t)
    if t in ("int", "int4", "serial"):
        return "integer"
    if t in ("int8", "bigserial"):
        return "bigint"
    if t in ("int2", "smallserial"):
        return "smallint"
    if t == "bool":
        return "boolean"
    return t


def extract_view_referenced_tables(view_sql: str) -> list[str]:
    """Use SQLGlot to find which tables a SQL VIEW reads from."""
    try:
        parsed = sqlglot.parse_one(view_sql, read="postgres")
        return sorted({tbl.name.lower() for tbl in parsed.find_all(exp.Table) if tbl.name})
    except Exception:
        return []


def extract_live_schema() -> dict:
    """Extract tables, columns, keys, constraints, indexes, and views from Supabase PostgreSQL."""
    schema = {
        "source": "live_postgresql",
        "dialect": "postgres",
        "tables": {},
        "views": {},
        "unsupported_statements": [],
    }

    with get_readonly_pg_connection() as conn:
        with conn.cursor() as cur:
            # 1. Fetch all base tables in 'public'
            cur.execute(
                """
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
                ORDER BY table_name;
                """
            )
            table_names = [row[0] for row in cur.fetchall()]

            for tname in table_names:
                schema["tables"][tname] = {
                    "columns": {},
                    "primary_keys": [],
                    "foreign_keys": [],
                    "unique_constraints": [],
                    "check_constraints": [],
                    "indexes": [],
                }

            # 2. Fetch columns with canonical PostgreSQL datatypes, nullability, and defaults
            cur.execute(
                """
                SELECT
                    c.relname AS table_name,
                    a.attname AS column_name,
                    pg_catalog.format_type(a.atttypid, a.atttypmod) AS data_type,
                    NOT a.attnotnull AS is_nullable,
                    pg_catalog.pg_get_expr(d.adbin, d.adrelid) AS column_default
                FROM pg_catalog.pg_attribute a
                JOIN pg_catalog.pg_class c ON a.attrelid = c.oid
                JOIN pg_catalog.pg_namespace n ON c.relnamespace = n.oid
                LEFT JOIN pg_catalog.pg_attrdef d ON a.attrelid = d.adrelid AND a.attnum = d.adnum
                WHERE n.nspname = 'public'
                  AND c.relkind = 'r'
                  AND a.attnum > 0
                  AND NOT a.attisdropped
                ORDER BY c.relname, a.attnum;
                """
            )
            for table_name, col_name, data_type, is_nullable, col_default in cur.fetchall():
                if table_name in schema["tables"]:
                    schema["tables"][table_name]["columns"][col_name] = {
                        "type": normalize_pg_type(data_type),
                        "nullable": bool(is_nullable),
                        "default": col_default,
                        "primary_key": False,
                        "unique": False,
                    }

            # 3. Fetch Primary Keys, Foreign Keys, Unique, and Check constraints
            cur.execute(
                """
                SELECT
                    con.conname AS constraint_name,
                    con.contype AS constraint_type,
                    rel.relname AS table_name,
                    att.attname AS column_name,
                    frel.relname AS ref_table,
                    fatt.attname AS ref_column,
                    pg_catalog.pg_get_constraintdef(con.oid) AS definition
                FROM pg_catalog.pg_constraint con
                JOIN pg_catalog.pg_class rel ON con.conrelid = rel.oid
                JOIN pg_catalog.pg_namespace nsp ON rel.relnamespace = nsp.oid
                LEFT JOIN UNNEST(con.conkey) WITH ORDINALITY AS ck(attnum, ord) ON TRUE
                LEFT JOIN pg_catalog.pg_attribute att
                    ON att.attrelid = con.conrelid AND att.attnum = ck.attnum
                LEFT JOIN pg_catalog.pg_class frel ON con.confrelid = frel.oid
                LEFT JOIN UNNEST(con.confkey) WITH ORDINALITY AS fk(attnum, ord) ON fk.ord = ck.ord
                LEFT JOIN pg_catalog.pg_attribute fatt
                    ON fatt.attrelid = con.confrelid AND fatt.attnum = fk.attnum
                WHERE nsp.nspname = 'public'
                ORDER BY rel.relname, con.conname, ck.ord;
                """
            )
            seen_checks = set()
            for con_name, con_type, tname, col_name, ref_table, ref_col, definition in cur.fetchall():
                if tname not in schema["tables"]:
                    continue
                tinfo = schema["tables"][tname]

                if con_type == "p" and col_name:
                    if col_name not in tinfo["primary_keys"]:
                        tinfo["primary_keys"].append(col_name)
                    if col_name in tinfo["columns"]:
                        tinfo["columns"][col_name]["primary_key"] = True
                elif con_type == "f" and col_name and ref_table and ref_col:
                    tinfo["foreign_keys"].append(
                        {
                            "constraint_name": con_name,
                            "column": col_name,
                            "references_table": ref_table,
                            "references_column": ref_col,
                        }
                    )
                elif con_type == "u" and col_name:
                    if col_name not in tinfo["unique_constraints"]:
                        tinfo["unique_constraints"].append(col_name)
                    if col_name in tinfo["columns"]:
                        tinfo["columns"][col_name]["unique"] = True
                elif con_type == "c":
                    key = (tname, con_name)
                    if key not in seen_checks:
                        seen_checks.add(key)
                        tinfo["check_constraints"].append(
                            {"constraint_name": con_name, "definition": definition}
                        )

            # 4. Fetch non-primary indexes
            cur.execute(
                """
                SELECT
                    t.relname AS table_name,
                    i.relname AS index_name,
                    ix.indisunique AS is_unique,
                    pg_catalog.pg_get_indexdef(ix.indexrelid) AS definition
                FROM pg_catalog.pg_index ix
                JOIN pg_catalog.pg_class t ON t.oid = ix.indrelid
                JOIN pg_catalog.pg_class i ON i.oid = ix.indexrelid
                JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
                WHERE n.nspname = 'public' AND NOT ix.indisprimary
                ORDER BY t.relname, i.relname;
                """
            )
            for tname, idx_name, is_unique, idx_def in cur.fetchall():
                if tname in schema["tables"]:
                    schema["tables"][tname]["indexes"].append(
                        {
                            "index_name": idx_name,
                            "unique": bool(is_unique),
                            "definition": idx_def,
                        }
                    )

            # 5. Fetch views and detect which tables each view depends on
            cur.execute(
                """
                SELECT table_name, view_definition
                FROM information_schema.views
                WHERE table_schema = 'public'
                ORDER BY table_name;
                """
            )
            for view_name, view_def in cur.fetchall():
                schema["views"][view_name] = {
                    "definition": (view_def or "").strip(),
                    "referenced_tables": extract_view_referenced_tables(view_def or ""),
                }

    return schema


def parse_sql_to_schema(sql_text: str) -> dict:
    """Parse PostgreSQL DDL SQL using SQLGlot into the same normalized schema format."""
    schema = {
        "source": "sqlglot_parsed",
        "dialect": "postgres",
        "tables": {},
        "views": {},
        "unsupported_statements": [],
    }

    try:
        statements = sqlglot.parse(sql_text, read="postgres")
    except ParseError as exc:
        schema["unsupported_statements"].append(
            {"reason": f"SQL syntax parse error: {exc}", "sql": sql_text[:200]}
        )
        return schema

    for stmt in statements:
        if stmt is None:
            continue

        if isinstance(stmt, exp.Create):
            kind = (stmt.args.get("kind") or "").upper()

            # Handle CREATE TABLE
            if kind == "TABLE" and isinstance(stmt.this, exp.Schema):
                table_name = stmt.this.this.name.lower()
                tinfo = {
                    "columns": {},
                    "primary_keys": [],
                    "foreign_keys": [],
                    "unique_constraints": [],
                    "check_constraints": [],
                    "indexes": [],
                }

                for item in stmt.this.expressions:
                    if isinstance(item, exp.ColumnDef):
                        col_name = item.name.lower()
                        col_type = normalize_pg_type(
                            item.kind.sql(dialect="postgres") if item.kind else "unknown"
                        )
                        col_info = {
                            "type": col_type,
                            "nullable": True,
                            "default": None,
                            "primary_key": False,
                            "unique": False,
                        }

                        for constraint in item.constraints:
                            ck = constraint.kind
                            if isinstance(ck, exp.PrimaryKeyColumnConstraint):
                                col_info["primary_key"] = True
                                col_info["nullable"] = False
                                if col_name not in tinfo["primary_keys"]:
                                    tinfo["primary_keys"].append(col_name)
                            elif isinstance(ck, exp.NotNullColumnConstraint):
                                if not ck.args.get("allow_null"):
                                    col_info["nullable"] = False
                            elif isinstance(ck, exp.UniqueColumnConstraint):
                                col_info["unique"] = True
                                if col_name not in tinfo["unique_constraints"]:
                                    tinfo["unique_constraints"].append(col_name)
                            elif isinstance(ck, exp.DefaultColumnConstraint):
                                col_info["default"] = ck.this.sql(dialect="postgres")
                            elif isinstance(ck, exp.Reference):
                                ref_schema = ck.this
                                if isinstance(ref_schema, exp.Schema) and ref_schema.expressions:
                                    tinfo["foreign_keys"].append(
                                        {
                                            "constraint_name": f"fk_{table_name}_{col_name}",
                                            "column": col_name,
                                            "references_table": ref_schema.this.name.lower(),
                                            "references_column": ref_schema.expressions[0].name.lower(),
                                        }
                                    )
                            elif isinstance(ck, exp.CheckColumnConstraint):
                                tinfo["check_constraints"].append(
                                    {
                                        "constraint_name": f"chk_{table_name}_{col_name}",
                                        "definition": f"CHECK ({ck.this.sql(dialect='postgres')})",
                                    }
                                )

                        tinfo["columns"][col_name] = col_info

                    elif isinstance(item, exp.PrimaryKey):
                        for pk_col in item.expressions:
                            pk_name = pk_col.find(exp.Identifier).name.lower()
                            if pk_name not in tinfo["primary_keys"]:
                                tinfo["primary_keys"].append(pk_name)
                            if pk_name in tinfo["columns"]:
                                tinfo["columns"][pk_name]["primary_key"] = True
                                tinfo["columns"][pk_name]["nullable"] = False

                    elif isinstance(item, exp.ForeignKey):
                        ref = item.args.get("reference")
                        if ref and isinstance(ref.this, exp.Schema) and item.expressions and ref.this.expressions:
                            col_name = item.expressions[0].name.lower()
                            tinfo["foreign_keys"].append(
                                {
                                    "constraint_name": f"fk_{table_name}_{col_name}",
                                    "column": col_name,
                                    "references_table": ref.this.this.name.lower(),
                                    "references_column": ref.this.expressions[0].name.lower(),
                                }
                            )

                schema["tables"][table_name] = tinfo

            # Handle CREATE VIEW
            elif kind == "VIEW":
                view_name = stmt.this.name.lower()
                view_sql = stmt.expression.sql(dialect="postgres") if stmt.expression else ""
                schema["views"][view_name] = {
                    "definition": view_sql,
                    "referenced_tables": extract_view_referenced_tables(view_sql),
                }

            # Handle CREATE INDEX
            elif kind == "INDEX" and isinstance(stmt.this, exp.Index):
                idx_name = stmt.this.name.lower()
                tbl = stmt.this.args.get("table")
                tname = tbl.name.lower() if tbl else None
                if tname and tname in schema["tables"]:
                    schema["tables"][tname]["indexes"].append(
                        {
                            "index_name": idx_name,
                            "unique": bool(stmt.args.get("unique")),
                            "definition": stmt.sql(dialect="postgres"),
                        }
                    )
                else:
                    schema["unsupported_statements"].append(
                        {
                            "reason": f"Index '{idx_name}' references unknown table '{tname}'",
                            "sql": stmt.sql(dialect="postgres"),
                        }
                    )
            else:
                schema["unsupported_statements"].append(
                    {
                        "reason": f"Unsupported CREATE {kind or 'statement'}",
                        "sql": stmt.sql(dialect="postgres"),
                    }
                )
        else:
            schema["unsupported_statements"].append(
                {
                    "reason": f"Unsupported SQL statement type: {type(stmt).__name__}",
                    "sql": stmt.sql(dialect="postgres"),
                }
            )

    return schema