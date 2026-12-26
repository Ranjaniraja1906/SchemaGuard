"""Milestone 11: can the DDL be undone, and can the data be restored?"""
RULES = {
    "SET_NOT_NULL": (True, False, "Constraint can be dropped; no values are removed."),
    "ADD_UNIQUE": (True, False, "Constraint can be dropped; fails if duplicates exist."),
    "SHRINK_VARCHAR": (True, True, "Data is lost only if the migration truncates values."),
    "DROP_COLUMN": (True, True, "Column can be re-added, but its values will not return."),
    "DROP_TABLE": (True, True, "Table can be re-created, but its rows will not return."),
}


def check_reversibility(change_type, has_backup=False):
    if change_type not in RULES:
        return {"schema_reversible": None, "data_recoverable": None,
                "evidence": "UNAVAILABLE", "note": "Unsupported change type"}
    reversible, destructive, note = RULES[change_type]
    return {"schema_reversible": reversible,
            "data_recoverable": has_backup if destructive else True,
            "evidence": "USER-REPORTED" if destructive and has_backup else "INFERRED",
            "note": note}
