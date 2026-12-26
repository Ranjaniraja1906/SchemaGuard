from typing import Any


FLAG_COLORS = {
    "ADDED": "GREEN",
    "DELETED": "RED",
    "MODIFIED": "YELLOW",
    "UNCHANGED": "GREY",
}


def _make_change(
    counter: list[int],
    object_name: str,
    table_name: str,
    object_type: str,
    change_type: str,
    old_definition: Any,
    new_definition: Any,
    risk_level: str,
    evidence: str,
    impact: str,
    recommendation: str,
    evidence_state: str = "VERIFIED",
) -> dict:
    counter[0] += 1
    return {
        "change_id": f"CHG-{counter[0]:03d}",
        "object_name": object_name,
        "table_name": table_name,
        "object_type": object_type,
        "change_type": change_type,
        "flag_color": FLAG_COLORS[change_type],
        "old_definition": old_definition,
        "new_definition": new_definition,
        "evidence_state": evidence_state,
        "evidence": evidence,
        "risk_level": risk_level,
        "impact": impact,
        "recommendation": recommendation,
        "user_decision": "PENDING",
    }


def compare_schemas(original_schema: dict, proposed_schema: dict) -> dict:
    """Compare two normalized schema dicts and return flagged, explainable changes."""
    changes: list[dict] = []
    unchanged_objects: list[str] = []
    counter = [0]

    orig_tables = original_schema.get("tables", {})
    prop_tables = proposed_schema.get("tables", {})

    all_table_names = sorted(set(orig_tables.keys()) | set(prop_tables.keys()))

    for table_name in all_table_names:
        # 1. Added Table
        if table_name not in orig_tables:
            changes.append(
                _make_change(
                    counter=counter,
                    object_name=table_name,
                    table_name=table_name,
                    object_type="TABLE",
                    change_type="ADDED",
                    old_definition=None,
                    new_definition=prop_tables[table_name],
                    risk_level="LOW",
                    evidence=f"Table '{table_name}' exists in proposed schema but not in original schema.",
                    impact="Adds a new table without affecting existing stored rows.",
                    recommendation="Safe additive change. Verify primary keys and foreign keys before committing.",
                )
            )
            continue

        # 2. Deleted Table
        if table_name not in prop_tables:
            changes.append(
                _make_change(
                    counter=counter,
                    object_name=table_name,
                    table_name=table_name,
                    object_type="TABLE",
                    change_type="DELETED",
                    old_definition=orig_tables[table_name],
                    new_definition=None,
                    risk_level="CRITICAL",
                    evidence=f"Table '{table_name}' exists in original schema but is missing in proposed schema.",
                    impact=f"All existing rows in '{table_name}' will be permanently lost and dependent objects may break.",
                    recommendation="Preserve an immutable backup/snapshot and verify all foreign key and view dependencies before dropping.",
                )
            )
            continue

        # 3. Table exists in both -> compare columns, keys, constraints, indexes
        orig_t = orig_tables[table_name]
        prop_t = prop_tables[table_name]
        table_had_change = False

        orig_cols = orig_t.get("columns", {})
        prop_cols = prop_t.get("columns", {})
        all_cols = sorted(set(orig_cols.keys()) | set(prop_cols.keys()))

        for col_name in all_cols:
            full_col = f"{table_name}.{col_name}"

            # 3a. Added Column
            if col_name not in orig_cols:
                table_had_change = True
                new_col = prop_cols[col_name]
                is_not_null_no_default = (not new_col.get("nullable", True)) and (
                    new_col.get("default") is None
                )
                changes.append(
                    _make_change(
                        counter=counter,
                        object_name=full_col,
                        table_name=table_name,
                        object_type="COLUMN",
                        change_type="ADDED",
                        old_definition=None,
                        new_definition=new_col,
                        risk_level="HIGH" if is_not_null_no_default else "LOW",
                        evidence=f"Column '{full_col}' ({new_col['type']}) is newly added in proposed schema.",
                        impact=(
                            "Adding a NOT NULL column without a DEFAULT value will fail on tables that already contain rows."
                            if is_not_null_no_default
                            else "Additive column change; existing rows remain intact."
                        ),
                        recommendation=(
                            "Provide a DEFAULT value or make the column nullable first, then backfill existing rows."
                            if is_not_null_no_default
                            else "Safe additive change."
                        ),
                    )
                )
                continue

            # 3b. Deleted Column
            if col_name not in prop_cols:
                table_had_change = True
                old_col = orig_cols[col_name]
                changes.append(
                    _make_change(
                        counter=counter,
                        object_name=full_col,
                        table_name=table_name,
                        object_type="COLUMN",
                        change_type="DELETED",
                        old_definition=old_col,
                        new_definition="Column not found",
                        risk_level="CRITICAL",
                        evidence=f"Column '{full_col}' ({old_col['type']}) exists in original schema but is missing in proposed schema.",
                        impact=f"Existing '{col_name}' values may be lost if the migration is applied, and dependent views/queries may break.",
                        recommendation="Preserve the original data snapshot and review this deletion before committing.",
                    )
                )
                continue

            # 3c. Modified Column Datatype
            old_col = orig_cols[col_name]
            new_col = prop_cols[col_name]
            if old_col.get("type") != new_col.get("type"):
                table_had_change = True
                changes.append(
                    _make_change(
                        counter=counter,
                        object_name=full_col,
                        table_name=table_name,
                        object_type="COLUMN_TYPE",
                        change_type="MODIFIED",
                        old_definition=old_col.get("type"),
                        new_definition=new_col.get("type"),
                        risk_level="HIGH",
                        evidence=f"Datatype of '{full_col}' changed from '{old_col.get('type')}' to '{new_col.get('type')}'.",
                        impact="Type conversion may fail or truncate/lose precision on existing values.",
                        recommendation="Verify all existing values can cast cleanly to the new datatype before committing.",
                    )
                )

            # 3d. Modified Column Nullability
            if old_col.get("nullable") != new_col.get("nullable"):
                table_had_change = True
                tightening = old_col.get("nullable") is True and new_col.get("nullable") is False
                changes.append(
                    _make_change(
                        counter=counter,
                        object_name=full_col,
                        table_name=table_name,
                        object_type="NOT_NULL_CONSTRAINT",
                        change_type="MODIFIED",
                        old_definition="NULLABLE" if old_col.get("nullable") else "NOT NULL",
                        new_definition="NULLABLE" if new_col.get("nullable") else "NOT NULL",
                        risk_level="HIGH" if tightening else "LOW",
                        evidence=f"Nullability of '{full_col}' changed.",
                        impact=(
                            "Adding NOT NULL will fail if any existing row contains NULL in this column."
                            if tightening
                            else "Relaxing NOT NULL allows NULL values in future inserts."
                        ),
                        recommendation=(
                            "Check for existing NULL values and backfill them before applying NOT NULL."
                            if tightening
                            else "Review application code to ensure NULL values are handled safely."
                        ),
                    )
                )

        # 4. Primary Key Changes
        orig_pk = sorted(orig_t.get("primary_keys", []))
        prop_pk = sorted(prop_t.get("primary_keys", []))
        if orig_pk != prop_pk:
            table_had_change = True
            changes.append(
                _make_change(
                    counter=counter,
                    object_name=f"{table_name}.PRIMARY_KEY",
                    table_name=table_name,
                    object_type="PRIMARY_KEY",
                    change_type="MODIFIED",
                    old_definition=orig_pk,
                    new_definition=prop_pk,
                    risk_level="CRITICAL",
                    evidence=f"Primary key of '{table_name}' changed from {orig_pk} to {prop_pk}.",
                    impact="Changing a primary key can break referencing foreign keys and record identity.",
                    recommendation="Verify uniqueness and update all referencing foreign keys before committing.",
                )
            )

        # 5. Foreign Key Changes (compare by column -> ref_table.ref_col)
        orig_fks = {
            (fk["column"], fk["references_table"], fk["references_column"]): fk
            for fk in orig_t.get("foreign_keys", [])
        }
        prop_fks = {
            (fk["column"], fk["references_table"], fk["references_column"]): fk
            for fk in prop_t.get("foreign_keys", [])
        }

        for fk_key in sorted(set(prop_fks.keys()) - set(orig_fks.keys())):
            table_had_change = True
            col, ref_t, ref_c = fk_key
            changes.append(
                _make_change(
                    counter=counter,
                    object_name=f"{table_name}.{col} -> {ref_t}.{ref_c}",
                    table_name=table_name,
                    object_type="FOREIGN_KEY",
                    change_type="ADDED",
                    old_definition=None,
                    new_definition=prop_fks[fk_key],
                    risk_level="MEDIUM",
                    evidence=f"Foreign key added on '{table_name}.{col}' referencing '{ref_t}.{ref_c}'.",
                    impact="Will fail if existing rows contain orphan values not present in the referenced table.",
                    recommendation="Validate referential integrity on existing rows before adding the foreign key.",
                )
            )

        for fk_key in sorted(set(orig_fks.keys()) - set(prop_fks.keys())):
            table_had_change = True
            col, ref_t, ref_c = fk_key
            changes.append(
                _make_change(
                    counter=counter,
                    object_name=f"{table_name}.{col} -> {ref_t}.{ref_c}",
                    table_name=table_name,
                    object_type="FOREIGN_KEY",
                    change_type="DELETED",
                    old_definition=orig_fks[fk_key],
                    new_definition=None,
                    risk_level="MEDIUM",
                    evidence=f"Foreign key removed from '{table_name}.{col}' referencing '{ref_t}.{ref_c}'.",
                    impact="Referential integrity will no longer be enforced by the database.",
                    recommendation="Confirm whether removing this relationship is intentional.",
                )
            )

        # 6. Unique Constraint Changes
        orig_uq = set(orig_t.get("unique_constraints", []))
        prop_uq = set(prop_t.get("unique_constraints", []))
        for col in sorted(prop_uq - orig_uq):
            table_had_change = True
            changes.append(
                _make_change(
                    counter=counter,
                    object_name=f"{table_name}.{col}",
                    table_name=table_name,
                    object_type="UNIQUE_CONSTRAINT",
                    change_type="ADDED",
                    old_definition=None,
                    new_definition=f"UNIQUE({col})",
                    risk_level="MEDIUM",
                    evidence=f"UNIQUE constraint added on '{table_name}.{col}'.",
                    impact="Migration will fail if duplicate values already exist in this column.",
                    recommendation="Check for duplicate values before applying the UNIQUE constraint.",
                )
            )
        for col in sorted(orig_uq - prop_uq):
            table_had_change = True
            changes.append(
                _make_change(
                    counter=counter,
                    object_name=f"{table_name}.{col}",
                    table_name=table_name,
                    object_type="UNIQUE_CONSTRAINT",
                    change_type="DELETED",
                    old_definition=f"UNIQUE({col})",
                    new_definition=None,
                    risk_level="LOW",
                    evidence=f"UNIQUE constraint removed from '{table_name}.{col}'.",
                    impact="Duplicate values will now be allowed in this column.",
                    recommendation="Confirm duplicate values are acceptable for your application.",
                )
            )

        # 7. Index Changes
        orig_idx = {idx["index_name"]: idx for idx in orig_t.get("indexes", [])}
        prop_idx = {idx["index_name"]: idx for idx in prop_t.get("indexes", [])}
        for idx_name in sorted(set(prop_idx.keys()) - set(orig_idx.keys())):
            table_had_change = True
            changes.append(
                _make_change(
                    counter=counter,
                    object_name=idx_name,
                    table_name=table_name,
                    object_type="INDEX",
                    change_type="ADDED",
                    old_definition=None,
                    new_definition=prop_idx[idx_name],
                    risk_level="LOW",
                    evidence=f"Index '{idx_name}' added on '{table_name}'.",
                    impact="Improves query speed; may briefly lock writes on large tables unless created CONCURRENTLY.",
                    recommendation="Safe additive change.",
                )
            )
        for idx_name in sorted(set(orig_idx.keys()) - set(prop_idx.keys())):
            table_had_change = True
            changes.append(
                _make_change(
                    counter=counter,
                    object_name=idx_name,
                    table_name=table_name,
                    object_type="INDEX",
                    change_type="DELETED",
                    old_definition=orig_idx[idx_name],
                    new_definition=None,
                    risk_level="LOW",
                    evidence=f"Index '{idx_name}' removed from '{table_name}'.",
                    impact="Queries filtering on indexed columns may become slower.",
                    recommendation="Verify query performance before removing this index.",
                )
            )

        if not table_had_change:
            unchanged_objects.append(table_name)

    # 8. View Changes
    orig_views = original_schema.get("views", {})
    prop_views = proposed_schema.get("views", {})
    for vname in sorted(set(orig_views.keys()) | set(prop_views.keys())):
        if vname not in orig_views:
            changes.append(
                _make_change(
                    counter=counter,
                    object_name=vname,
                    table_name=vname,
                    object_type="VIEW",
                    change_type="ADDED",
                    old_definition=None,
                    new_definition=prop_views[vname],
                    risk_level="LOW",
                    evidence=f"View '{vname}' added in proposed schema.",
                    impact="Adds a virtual query view without modifying table data.",
                    recommendation="Safe additive change.",
                )
            )
        elif vname not in prop_views:
            changes.append(
                _make_change(
                    counter=counter,
                    object_name=vname,
                    table_name=vname,
                    object_type="VIEW",
                    change_type="DELETED",
                    old_definition=orig_views[vname],
                    new_definition=None,
                    risk_level="MEDIUM",
                    evidence=f"View '{vname}' removed in proposed schema.",
                    impact="Reports or queries depending on this view will fail.",
                    recommendation="Confirm no downstream queries rely on this view.",
                )
            )
        else:
            unchanged_objects.append(f"view:{vname}")

    # Summary counts for dashboard cards
    summary = {
        "total_changes": len(changes),
        "added": sum(1 for c in changes if c["change_type"] == "ADDED"),
        "deleted": sum(1 for c in changes if c["change_type"] == "DELETED"),
        "modified": sum(1 for c in changes if c["change_type"] == "MODIFIED"),
        "unchanged_count": len(unchanged_objects),
        "risk_breakdown": {
            "CRITICAL": sum(1 for c in changes if c["risk_level"] == "CRITICAL"),
            "HIGH": sum(1 for c in changes if c["risk_level"] == "HIGH"),
            "MEDIUM": sum(1 for c in changes if c["risk_level"] == "MEDIUM"),
            "LOW": sum(1 for c in changes if c["risk_level"] == "LOW"),
        },
    }

    return {
        "summary": summary,
        "changes": changes,
        "unchanged_objects": unchanged_objects,
        "unsupported_statements": proposed_schema.get("unsupported_statements", []),
    }