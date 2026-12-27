"""Milestone 12: score = severity (40) + dependencies (30) + rows (30)."""

SEVERITY = {"DROP_TABLE": 40, "DROP_COLUMN": 35, "SHRINK_VARCHAR": 25, "SET_PRIMARY_KEY": 25,
            "SET_NOT_NULL": 20, "ADD_UNIQUE": 20, "ADD_REQUIRED_COLUMN": 20,
            "ADD_FOREIGN_KEY": 20, "NARROW_INTEGER": 20, "NO_DATA_EFFECT": 5,
            "NARROW_NUMERIC": 25, "TIMESTAMP_TO_DATE": 25}


def score_risk(change_type, dependency_count=None, affected_rows=None,
               total_rows=None, evidence="VERIFIED"):
    severity = SEVERITY.get(change_type)
    deps = None if dependency_count is None else max(0, min(30, dependency_count * 10))
    rows = None
    if affected_rows is not None and total_rows is not None:
        ratio = affected_rows / total_rows if total_rows else 0
        rows = round(max(0.0, min(1.0, ratio)) * 30)
    parts = {"severity": severity, "dependencies": deps, "rows": rows}
    missing = [name for name, points in parts.items() if points is None]
    if evidence == "UNAVAILABLE" and "rows" not in missing:
        missing.append("rows")
    score = sum(points for points in parts.values() if points is not None)
    if missing:
        level = "UNKNOWN"
        note = f"Missing evidence: {', '.join(missing)}. Known points so far: {score}."
        evidence = "UNAVAILABLE"
    else:
        level = ("CRITICAL" if score >= 80 else "HIGH" if score >= 60
                 else "MEDIUM" if score >= 30 else "LOW")
        note = ""
    return {"score": score, "risk_level": level, "evidence": evidence,
            "note": note, "breakdown": parts}
