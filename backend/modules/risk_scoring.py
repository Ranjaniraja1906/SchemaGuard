"""Milestone 12: score = severity (40) + dependencies (30) + rows (30)."""
import numpy as np

SEVERITY = {"DROP_TABLE": 40, "DROP_COLUMN": 35, "SHRINK_VARCHAR": 25,
            "SET_NOT_NULL": 20, "ADD_UNIQUE": 20}


def score_risk(change_type, dependency_count=None, affected_rows=None,
               total_rows=None, evidence="VERIFIED", severity=None):
    if severity is None:
        severity = SEVERITY.get(change_type)
    deps = None if dependency_count is None else min(30, dependency_count * 10)
    rows = None
    if affected_rows is not None and total_rows is not None:
        ratio = affected_rows / total_rows if total_rows else 0
        rows = round(float(np.clip(ratio, 0, 1)) * 30)
    complete = None not in (severity, deps, rows)
    score = sum(p for p in (severity, deps, rows) if p is not None)
    if score >= 60:
        level = "HIGH"
    elif not complete:
        level = "UNKNOWN"
    else:
        level = "MEDIUM" if score >= 30 else "LOW"
    return {"score": score, "risk_level": level,
            "evidence": evidence if complete else "UNAVAILABLE",
            "breakdown": {"severity": severity, "dependencies": deps, "rows": rows}}
