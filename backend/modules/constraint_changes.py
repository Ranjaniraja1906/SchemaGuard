"""Changes the schema comparison does not report: DEFAULT, CHECK and table-level UNIQUE."""
import re
from decimal import Decimal

QUOTED = re.compile(r"('(?:[^']|'')*')")
CAST = re.compile(r'::\s*"?[a-z_]+(?: [a-z_]+)*"?(?:\(\d+(?:,\s*\d+)?\))?(?:\[\])?')


def _normal(sql):
    """Lower-case and drop casts and spaces, leaving quoted text as written."""
    parts = QUOTED.split(str(sql))
    for i in range(0, len(parts), 2):
        parts[i] = re.sub(r"\s+", "", CAST.sub("", parts[i].lower()))
    return "".join(parts)


def _default(value):
    if value is None:
        return None
    text = _normal(value).strip("()") if str(value).startswith("(") else _normal(value)
    text = {"current_timestamp": "now()", "now": "now()"}.get(text, text)
    number = re.fullmatch(r"'(-?\d+(?:\.\d+)?)'", text)
    return number[1] if number else text


def _same_default(before, after, column_type):
    a, b = _default(before), _default(after)
    if a == b:
        return True
    number = r"-?\d+(?:\.\d+)?"
    numeric = str(column_type).startswith(("smallint", "integer", "bigint", "numeric",
                                           "real", "double"))
    return bool(numeric and a and b and re.fullmatch(number, a) and re.fullmatch(number, b)
                and Decimal(a) == Decimal(b))


def _check(definition):
    return re.sub(r"[()]", "", _normal(definition))


def _split_tables(sql):
    """Return {table: [items inside CREATE TABLE ( ... )]}."""
    sql = re.sub(r"--[^\n]*|/\*.*?\*/", " ", sql, flags=re.S)
    tables = {}
    start = r'create\s+table\s+(?:if\s+not\s+exists\s+)?([\w."]+)\s*\('
    for match in re.finditer(start, sql, flags=re.I):
        name = match[1].replace('"', "").split(".")[-1].lower()
        depth, quoted, item, items = 1, False, "", []
        for char in sql[match.end():]:
            if char == "'":
                quoted = not quoted
            if not quoted:
                depth += {"(": 1, ")": -1}.get(char, 0)
                if depth == 0:
                    break
                if char == "," and depth == 1:
                    items.append(item.strip())
                    item = ""
                    continue
            item += char
        tables[name] = items + [item.strip()]
    return tables


def _columns(text):
    return tuple(sorted(c.strip().strip('"').lower() for c in text.split(",")))


def _table_constraints(items):
    uniques, checks = set(), []
    prefix = r'^(?:constraint\s+[\w"]+\s+)?'
    for item in items:
        unique = re.match(prefix + r"unique\s*(?:nulls\s+(?:not\s+)?distinct\s*)?\(([^)]*)\)",
                          item, flags=re.I)
        check = re.match(prefix + r"(check\s*\(.*)$", item, flags=re.I | re.S)
        if unique:
            uniques.add(_columns(unique[1]))
        elif check:
            checks.append(check[1])
    return uniques, checks


def _live_uniques(table):
    """{columns: index name} for unique indexes already in the database."""
    found = {}
    for index in table.get("indexes", []):
        match = re.search(r"\(([^()]*)\)", index.get("definition", ""))
        if index.get("unique") and match:
            found[_columns(match[1])] = index["index_name"]
    composite = {column for group in found if len(group) > 1 for column in group}
    for column in table.get("unique_constraints", []):
        if column not in composite:
            found.setdefault((column,), None)
    return found


def _change(table, name, object_type, action, old, new, risk, evidence, impact, advice,
            state="VERIFIED"):
    return {"object_name": name, "table_name": table, "object_type": object_type,
            "change_type": action,
            "flag_color": {"ADDED": "GREEN", "DELETED": "RED", "MODIFIED": "YELLOW"}[action],
            "old_definition": old, "new_definition": new, "evidence_state": state,
            "evidence": evidence, "risk_level": risk, "impact": impact,
            "recommendation": advice, "user_decision": "PENDING"}


def add_constraint_changes(comparison, original, proposed, proposed_sql):
    """Return the comparison with the missing constraint changes added."""
    changes = list(comparison.get("changes", []))
    extra = []
    sql_tables = _split_tables(proposed_sql)

    for table, old in original.get("tables", {}).items():
        new = proposed.get("tables", {}).get(table)
        if new is None:
            continue

        for column, info in old.get("columns", {}).items():
            if column not in new.get("columns", {}):
                continue
            before, after = info.get("default"), new["columns"][column].get("default")
            if "nextval(" in str(before) and after is None:
                continue  # SERIAL columns
            if _same_default(before, after, info.get("type")):
                continue
            action = "ADDED" if before is None else "DELETED" if after is None else "MODIFIED"
            extra.append(_change(
                table, f"{table}.{column}", "DEFAULT", action, before, after, "LOW",
                f"DEFAULT of '{table}.{column}' changed.",
                "Stored rows stay the same; new rows may get a different value.",
                "Check code that relies on the default value."))

        uniques, sql_checks = _table_constraints(sql_tables.get(table, []))
        live = _live_uniques(old)
        for group in sorted(uniques - set(live)):
            label = ", ".join(group)
            item = _change(
                table, f"{table}.({label})", "UNIQUE_CONSTRAINT", "ADDED", None,
                f"UNIQUE({label})", "MEDIUM", f"UNIQUE constraint added on ({label}).",
                "Migration will fail if repeated values already exist.",
                "Check for repeated values first.")
            item["columns"] = list(group)
            extra.append(item)

        # A UNIQUE written at table level is kept, so it must not show as removed
        kept = [group for group in uniques if group in live]
        # Written alone, or only ever part of a composite that is still there
        kept_columns = {f"{table}.{column}" for group in kept for column in group
                        if (column,) in uniques or (column,) not in live}
        kept_indexes = {live[group] for group in kept}
        changes = [c for c in changes if not (
            c.get("table_name") == table and c.get("change_type") == "DELETED"
            and ((c.get("object_type") == "UNIQUE_CONSTRAINT" and c["object_name"] in kept_columns)
                 or (c.get("object_type") == "INDEX" and c["object_name"] in kept_indexes)))]

        old_checks = [c["definition"] for c in old.get("check_constraints", [])]
        written = [c["definition"] for c in new.get("check_constraints", [])] + sql_checks
        before = {_check(c) for c in old_checks}
        after = {_check(c) for c in written}
        if before != after:
            action = "ADDED" if before < after else "DELETED" if after < before else "MODIFIED"
            extra.append(_change(
                table, f"{table}.CHECK", "CHECK_CONSTRAINT", action,
                "; ".join(old_checks) or None, "; ".join(dict.fromkeys(written)) or None,
                "MEDIUM", f"CHECK rules of '{table}' look different.",
                "Existing rows are not tested against CHECK rules.",
                "Compare the rules and test the rows by hand.", state="UNSUPPORTED"))

    for table, new in proposed.get("tables", {}).items():
        if table in original.get("tables", {}):
            continue
        uniques, sql_checks = _table_constraints(sql_tables.get(table, []))
        found = [("DEFAULT", f"{table}.{column}", info["default"])
                 for column, info in new.get("columns", {}).items()
                 if info.get("default") is not None]
        found += [("UNIQUE_CONSTRAINT", f"{table}.({', '.join(group)})",
                   f"UNIQUE({', '.join(group)})") for group in sorted(uniques)]
        written = [c["definition"] for c in new.get("check_constraints", [])] + sql_checks
        found += [("CHECK_CONSTRAINT", f"{table}.CHECK", text) for text in dict.fromkeys(written)]
        for object_type, name, definition in found:
            item = _change(
                table, name, object_type, "ADDED", None, definition, "LOW",
                f"{object_type} is part of new table '{table}'.",
                "The table is new, so no stored rows are affected.",
                "Review the rule before creating the table.",
                state="UNSUPPORTED" if object_type == "CHECK_CONSTRAINT" else "INFERRED")
            item["new_table"] = True
            extra.append(item)

    number = max((int(c["change_id"].split("-")[1]) for c in comparison.get("changes", [])),
                 default=0)
    for offset, item in enumerate(extra, 1):
        item["change_id"] = f"CHG-{number + offset:03d}"
    changes += extra

    summary = dict(comparison.get("summary", {}))
    summary["total_changes"] = len(changes)
    for action in ("added", "deleted", "modified"):
        summary[action] = sum(c["change_type"] == action.upper() for c in changes)
    summary["risk_breakdown"] = {
        level: sum(c["risk_level"] == level for c in changes)
        for level in ("CRITICAL", "HIGH", "MEDIUM", "LOW")}
    touched = {c["table_name"] for c in changes}
    unchanged = [t for t in comparison.get("unchanged_objects", []) if t not in touched]
    summary["unchanged_count"] = len(unchanged)
    return {**comparison, "changes": changes, "summary": summary, "unchanged_objects": unchanged}
