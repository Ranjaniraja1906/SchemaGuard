"""Milestone 11: can the DDL be undone, and can the data be restored?"""
# change type: (schema reversible, can lose stored data, reason)
RULES = {
    "NO_DATA_EFFECT": (True, False, "No stored data is removed."),
    "ADD_REQUIRED_COLUMN": (True, False, "The new column can be dropped."),
    "SET_NOT_NULL": (True, False, "Constraint can be dropped; no values are removed."),
    "ADD_UNIQUE": (True, False, "Constraint can be dropped; fails if duplicates exist."),
    "SET_PRIMARY_KEY": (True, False, "Key can be changed back; fails on empty or repeated values."),
    "ADD_FOREIGN_KEY": (True, False, "Constraint can be dropped; fails if orphan rows exist."),
    "NARROW_INTEGER": (True, False, "Fails if a value is too large; no value is cut."),
    "SHRINK_VARCHAR": (True, True, "Data is lost only if the migration truncates values."),
    "NARROW_NUMERIC": (True, True, "Rounded values cannot be restored."),
    "TIMESTAMP_TO_DATE": (True, True, "The time of day cannot be restored."),
    "DROP_COLUMN": (True, True, "Column can be re-added, but its values will not return."),
    "DROP_TABLE": (True, True, "Table can be re-created, but its rows will not return."),
}


def check_reversibility(change_type, has_backup=False, affected_rows=None):
    if change_type not in RULES:
        return {"schema_reversible": None, "data_recoverable": None, "status": "UNKNOWN",
                "evidence": "UNAVAILABLE", "note": "Unsupported change type"}
    reversible, destructive, note = RULES[change_type]
    recoverable, status, evidence = True, "RECOVERABLE", "INFERRED"
    if destructive and affected_rows == 0:
        note = "No stored values are affected, so no data would be lost."
    elif destructive and has_backup:
        status, evidence = "PARTIALLY_RECOVERABLE", "USER-REPORTED"
        note += " A backup is reported: data saved in it can return, later changes cannot."
    elif destructive:
        recoverable, status = False, "NOT_RECOVERABLE"
        note += " No backup is reported."
    return {"schema_reversible": reversible, "data_recoverable": recoverable,
            "status": status, "evidence": evidence, "note": note}
