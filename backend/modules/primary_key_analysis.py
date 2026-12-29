"""Primary Key analysis: row deletions, key value edits and key schema changes.

Everything here only compares data in memory. Nothing is written to the database.
"""
from collections import Counter
from decimal import Decimal, InvalidOperation

from modules.data_impact import load_table
from modules.dependency_analysis import build_dependency_graph, get_object_impact

NUMBERS = ("smallint", "integer", "bigint", "numeric", "real", "double")
SAMPLE = 20


def list_foreign_keys(schema):
    """One entry per constraint, with composite keys kept together."""
    grouped = {}
    for table, info in schema.get("tables", {}).items():
        for fk in info.get("foreign_keys", []):
            name = fk.get("constraint_name") or f"{fk['column']}->{fk['references_table']}"
            item = grouped.setdefault((table, name, fk["references_table"]), {
                "table": table, "constraint_name": fk.get("constraint_name"),
                "references_table": fk["references_table"], "columns": [],
                "references_columns": [], "definition": fk.get("definition")})
            item["columns"].append(fk["column"])
            item["references_columns"].append(fk["references_column"])
    return list(grouped.values())


def _value(value, kind):
    """Comparable form of a value, so that '7' from a file equals 7 from the database."""
    kind = str(kind or "")
    if value is None or (value == "" and not kind.startswith(("text", "character"))):
        return None
    if kind.startswith(NUMBERS):
        try:
            number = Decimal(str(value))
            return format(number.normalize(), "f")
        except InvalidOperation:
            return str(value)
    if kind == "boolean":
        return {"t": "true", "1": "true", "f": "false", "0": "false"}.get(
            str(value).lower(), str(value).lower())
    return str(value).lower() if kind == "uuid" else str(value)


def _key(row, columns, types):
    return tuple(_value(row.get(c), types.get(c)) for c in columns)


def _types(schema, table):
    columns = schema["tables"].get(table, {}).get("columns", {})
    return {name: info.get("type") for name, info in columns.items()}


def _named(row, columns):
    return {c: row.get(c) for c in columns}


def _load(schema, fetch_page, table):
    """All visible rows of a table, or an error if they cannot be trusted."""
    totals = []

    def page(name, limit, offset):
        response = fetch_page(name, limit, offset)
        totals.append(response["total_rows"])
        return response["records"]

    info = schema["tables"][table]
    frame = load_table(page, table, page_size=500, columns=list(info.get("columns", {})))
    rows = frame.to_dict("records")
    if len(rows) != totals[0] or len(set(totals)) > 1:
        raise ValueError("Rows are incomplete or changed while reading")
    keys = info.get("primary_keys", [])
    if keys and len({_key(r, keys, _types(schema, table)) for r in rows}) != len(rows):
        raise ValueError("Pages overlapped while reading")
    return rows


def _action(definition, event):
    """ON DELETE / ON UPDATE rule of a foreign key. None when it is not known."""
    if not definition:
        return None
    text = definition.upper()
    for action in ("CASCADE", "SET NULL", "SET DEFAULT", "RESTRICT"):
        if f"ON {event} {action}" in text:
            return action
    return "NO ACTION"


EFFECTS = {
    "CASCADE": {"DELETE": "WOULD_ALSO_BE_DELETED", "UPDATE": "KEY_REFERENCE_WOULD_CHANGE"},
    "SET NULL": {"DELETE": "REFERENCE_WOULD_BE_CLEARED", "UPDATE": "REFERENCE_WOULD_BE_CLEARED"},
    "SET DEFAULT": {"DELETE": "REFERENCE_WOULD_BE_RESET", "UPDATE": "REFERENCE_WOULD_BE_RESET"},
}


def _effect(action, event):
    if action is None:
        return "POTENTIALLY_ORPHANED"
    return EFFECTS.get(action, {}).get(event, "DATABASE_WOULD_BLOCK")


class _Tracer:
    """Finds rows that point at a changed row, following cascades."""

    def __init__(self, schema, fetch_page):
        self.schema, self.fetch_page, self.cache = schema, fetch_page, {}
        self.foreign_keys = list_foreign_keys(schema)
        self.unavailable = set()

    def rows(self, table):
        if table not in self.cache:
            try:
                self.cache[table] = _load(self.schema, self.fetch_page, table)
            except Exception:
                self.cache[table] = None
        return self.cache[table]

    def trace(self, table, parents, event, removed, new_row=None):
        """removed: {table: set of row positions} that are already being deleted."""
        found, queue = [], [(table, parents, 1)]
        seen = {name: set(positions) for name, positions in removed.items()}
        while queue:
            parent, parent_rows, depth = queue.pop(0)
            for fk in self.foreign_keys:
                if fk["references_table"] != parent:
                    continue
                refs = fk["references_columns"]
                types = _types(self.schema, parent)
                values = {_key(r, refs, types) for r in parent_rows
                          if new_row is None or _key(r, refs, types) != _key(new_row, refs, types)}
                values = {v for v in values if None not in v}
                if not values:
                    continue
                child = fk["table"]
                action = _action(fk.get("definition"), event)
                item = {"table": child, "constraint_name": fk.get("constraint_name"),
                        "columns": fk["columns"], "referenced_table": parent,
                        "referenced_columns": refs, "depth": depth,
                        f"on_{event.lower()}": action or "UNKNOWN",
                        "effect": _effect(action, event)}
                rows = self.rows(child)
                if rows is None or any(rows and c not in rows[0] for c in fk["columns"]):
                    self.unavailable.add(child)
                    found.append({**item, "affected_rows": None, "sample_records": [],
                                  "effect": "UNAVAILABLE"})
                    continue
                hits = [(i, r) for i, r in enumerate(rows)
                        if _key(r, fk["columns"], types_for(self.schema, child, fk, types)) in values
                        and i not in seen.get(child, set())]
                if not hits:
                    continue
                keys = self.schema["tables"][child].get("primary_keys") or fk["columns"]
                found.append({**item, "affected_rows": len(hits),
                              "sample_records": [_named(r, keys) for _, r in hits[:SAMPLE]],
                              "_positions": [i for i, _ in hits]})
                # Only a cascading (or unknown) delete removes the children too
                if event == "DELETE" and action in ("CASCADE", None):
                    seen.setdefault(child, set()).update(i for i, _ in hits)
                    queue.append((child, [r for _, r in hits], depth + 1))
        return found


def types_for(schema, child, fk, parent_types):
    """Compare a child column using the type of the column it references."""
    own = _types(schema, child)
    return {**own, **{c: parent_types.get(r) or own.get(c)
                      for c, r in zip(fk["columns"], fk["references_columns"])}}


def analyze_row_changes(schema, table, modified_rows, fetch_page, key_changes=None):
    """modified_rows must be the COMPLETE edited table. key_changes: [{old:{}, new:{}}]."""
    info = schema.get("tables", {}).get(table)

    def unavailable(note):
        return {"table": table, "status": "UNAVAILABLE", "evidence": "UNAVAILABLE",
                "risk_level": "UNKNOWN", "note": note, "deleted_rows": [],
                "modified_keys": [], "affected_tables": {}, "total_affected_records": None,
                "recommendations": ["Do not apply these edits until they can be checked."]}

    if info is None:
        return unavailable("Table was not found in the live schema")
    pk = info.get("primary_keys", [])
    if not pk:
        return unavailable("Table has no Primary Key, so rows cannot be identified")
    if any(c not in row for row in modified_rows for c in pk):
        raise ValueError(f"Every row needs the Primary Key column(s): {', '.join(pk)}")
    types = _types(schema, table)
    tracer = _Tracer(schema, fetch_page)
    original = tracer.rows(table)
    if original is None:
        return unavailable("Could not read the current rows of this table")

    columns = [c for c in info["columns"]
               if c not in pk and all(c in row for row in modified_rows)]

    def content(row):
        return tuple(_value(row.get(c), types.get(c)) for c in columns)

    edited = {}
    for row in modified_rows:
        edited.setdefault(_key(row, pk, types), []).append(row)
    missing, extra = [], []
    for position, row in enumerate(original):
        matches = edited.pop(_key(row, pk, types), [])
        if not matches:
            missing.append(position)
            continue
        matches.sort(key=lambda m: content(m) != content(row))
        extra += matches[1:]  # repeated key: possibly another row given this key
    extra += [row for rows in edited.values() for row in rows]

    changed = {}  # original position -> (new row, evidence)
    for pair in key_changes or []:
        old = _key(pair.get("old", {}), pk, types)
        new = _key(pair.get("new", {}), pk, types)
        source = next((i for i in missing if _key(original[i], pk, types) == old), None)
        target = next((n for n, r in enumerate(extra) if _key(r, pk, types) == new), None)
        if source is None or target is None or source in changed:
            raise ValueError(f"key_changes does not match the dataset: {pair}")
        changed[source] = extra.pop(target), "USER-REPORTED"

    # Same non-key content under a new key is treated as an edit, only if unambiguous
    old_count = Counter(content(original[i]) for i in missing if i not in changed)
    new_count = Counter(content(row) for row in extra)
    for position in missing:
        fingerprint = content(original[position])
        if (position not in changed and any(v is not None for v in fingerprint)
                and old_count[fingerprint] == 1 and new_count[fingerprint] == 1):
            target = next(n for n, r in enumerate(extra) if content(r) == fingerprint)
            changed[position] = extra.pop(target), "INFERRED"

    removed = {table: {i for i in missing if i not in changed}}
    deleted = [{"primary_key": _named(original[i], pk),
                "dependencies": tracer.trace(table, [original[i]], "DELETE", removed)}
               for i in sorted(removed[table])]
    modified = [{"old_primary_key": _named(original[i], pk),
                 "new_primary_key": _named(row, pk), "detection": how,
                 "dependencies": tracer.trace(table, [original[i]], "UPDATE", {}, row)}
                for i, (row, how) in sorted(changed.items())]

    affected, effects = {}, set()
    for entry in deleted + modified:
        for item in entry["dependencies"]:
            affected.setdefault(item["table"], set()).update(item.pop("_positions", []))
            effects.add(item["effect"])
    counts = {name: None if name in tracer.unavailable else len(rows)
              for name, rows in sorted(affected.items())}
    total = None if tracer.unavailable else sum(counts.values())

    keys = [_key(row, pk, types) for row in modified_rows]
    violations = []
    if any(None in k for k in keys):
        violations.append("Some rows have an empty Primary Key")
    if len(set(keys)) != len(keys):
        violations.append("Some Primary Key values are repeated")

    reasons, advice = list(violations), []
    linked = any(counts.values())
    if "WOULD_ALSO_BE_DELETED" in effects:
        level = "CRITICAL"
        reasons.append("Deleting these rows would cascade and delete related records.")
        advice.append("Export the dependent records first, or remove the cascade rule.")
    elif tracer.unavailable:
        level = "UNKNOWN"
        reasons.append("Some dependent tables could not be read.")
        advice.append("Grant read access to these tables and run the check again: "
                      + ", ".join(sorted(tracer.unavailable)))
    elif linked or violations:
        level = "HIGH"
        if linked:
            reasons.append("Other records reference the old key values, so the change would "
                           "be blocked or would break or alter those relationships.")
            advice.append("Reassign or handle the referencing records before changing the key.")
    elif deleted:
        level = "MEDIUM"
        reasons.append("Rows would be removed. No referencing records were found.")
        advice.append("Back up the rows before deleting them.")
    elif modified:
        level = "MEDIUM"
        reasons.append("Key values change. No referencing records were found.")
        advice.append("Check external systems and saved links that use the old key.")
    else:
        level = "LOW"
        reasons.append("No Primary Key deletions or value changes were found.")
    if violations:
        advice.append("Make every Primary Key value filled in and unique.")

    partial = bool(tracer.unavailable)
    return {"table": table, "primary_key_columns": pk,
            "status": "PARTIAL" if partial else "COMPLETE",
            "evidence": "UNAVAILABLE" if partial else "INFERRED",
            "risk_level": level, "explanation": " ".join(reasons),
            "recommendations": advice, "key_violations": violations,
            "deleted_rows": deleted, "modified_keys": modified,
            "added_rows": len(extra), "affected_tables": counts,
            "total_affected_records": total,
            "unavailable_tables": sorted(tracer.unavailable),
            "note": "Only rows visible to the read key are counted (Row Level Security "
                    "can hide rows). Foreign keys from outside the public schema are not seen."}


def add_primary_key_analysis(comparison, original, proposed):
    """Attach Primary Key details to the schema changes. Adds no new changes."""
    graph = build_dependency_graph(original)
    foreign_keys = list_foreign_keys(original)
    for change in comparison.get("changes", []):
        if change.get("object_type") != "PRIMARY_KEY":
            continue
        table = change["table_name"]
        old = list(change.get("old_definition") or [])
        new = list(change.get("new_definition") or [])
        kept = proposed.get("tables", {}).get(table, {}).get("columns", {})
        dropped = [c for c in old if c not in kept]
        kind = ("PRIMARY_KEY_COLUMN_REMOVED" if dropped else
                "PRIMARY_KEY_ADDED" if not old else
                "PRIMARY_KEY_REMOVED" if not new else "PRIMARY_KEY_COLUMNS_CHANGED")
        dependents = [
            {k: fk.get(k) for k in ("table", "columns", "references_columns", "constraint_name")}
            for fk in foreign_keys
            if fk["references_table"] == table and set(fk["references_columns"]) == set(old)
        ] if old else []
        impact = get_object_impact(graph, table)
        if kind == "PRIMARY_KEY_ADDED":
            level = "MEDIUM"
            why = f"A Primary Key is added to '{table}'. Empty or repeated values would make it fail."
            advice = ["Check the key columns for empty and repeated values."]
        else:
            level = "CRITICAL" if dependents or dropped else "HIGH"
            what = {"PRIMARY_KEY_COLUMN_REMOVED": f"Key column(s) {', '.join(dropped)} are removed",
                    "PRIMARY_KEY_REMOVED": "The Primary Key constraint is removed",
                    "PRIMARY_KEY_COLUMNS_CHANGED": f"The key changes from {old} to {new}"}[kind]
            why = (f"{what} on '{table}'. {len(dependents)} foreign key(s) depend on the "
                   "current key.")
            advice = ["Keep a unique identifier for every row."]
            if dependents:
                advice.insert(0, "Drop or repoint the dependent foreign keys first: " + ", ".join(
                    sorted({d["table"] for d in dependents})))
        change["risk_level"] = level
        change["primary_key_analysis"] = {
            "kind": kind, "old_columns": old, "new_columns": new, "removed_columns": dropped,
            "dependent_foreign_keys": dependents,
            "affected_objects": sorted(impact["direct_dependents"] + impact["indirect_dependents"]),
            "risk_level": level, "explanation": why, "recommendations": advice}
    changes = comparison.get("changes", [])
    if "risk_breakdown" in comparison.get("summary", {}):
        comparison["summary"]["risk_breakdown"] = {
            level: sum(c.get("risk_level") == level for c in changes)
            for level in ("CRITICAL", "HIGH", "MEDIUM", "LOW")}
    return comparison
