"""Connects Member 1's detected changes to data impact, risk and reversibility."""
import re

from modules.data_impact import analyze_impact, load_table
from modules.recoverability import check_reversibility
from modules.risk_scoring import score_risk

SEVERITY_POINTS = {"CRITICAL": 40, "HIGH": 25, "MEDIUM": 15, "LOW": 5}
SAFE_TYPES = {"INDEX", "VIEW"}  # these changes remove or alter no stored rows


def varchar_length(type_name):
    match = re.fullmatch(r"character varying\((\d+)\)", str(type_name))
    return int(match.group(1)) if match else None


def to_data_change(change):
    """Return (data check needed, or 'NO_DATA_EFFECT' / 'UNSUPPORTED')."""
    obj, action = change["object_type"], change["change_type"]
    old, new = change["old_definition"], change["new_definition"]
    data = {"table": change["table_name"]}
    if "." in change["object_name"]:
        data["column"] = change["object_name"].split(".", 1)[1]
    kind = "UNSUPPORTED"

    if obj == "TABLE":
        kind = "DROP_TABLE" if action == "DELETED" else "NO_DATA_EFFECT"
    elif obj == "COLUMN" and action == "DELETED":
        kind = "DROP_COLUMN"
    elif obj == "COLUMN" and action == "ADDED":
        required = not new.get("nullable", True) and new.get("default") is None
        kind = "ADD_REQUIRED_COLUMN" if required else "NO_DATA_EFFECT"
    elif obj == "COLUMN_TYPE":
        new_length, old_length = varchar_length(new), varchar_length(old)
        if new_length and old_length and new_length >= old_length:
            kind = "NO_DATA_EFFECT"
        elif new_length and (old_length or old == "text"):
            kind, data["new_length"] = "SHRINK_VARCHAR", new_length
    elif obj == "NOT_NULL_CONSTRAINT":
        kind = "SET_NOT_NULL" if new == "NOT NULL" else "NO_DATA_EFFECT"
    elif obj == "UNIQUE_CONSTRAINT":
        kind = "ADD_UNIQUE" if action == "ADDED" else "NO_DATA_EFFECT"
    elif obj in SAFE_TYPES or (obj == "FOREIGN_KEY" and action == "DELETED"):
        kind = "NO_DATA_EFFECT"
    return {**data, "change_type": kind}


def unavailable(note):
    return {"affected_rows": None, "total_rows": None, "evidence": "UNAVAILABLE", "note": note}


def analyze_changes(comparison, fetch_page):
    cache = {}

    def get_table(table):
        if table not in cache:
            totals = []

            def page(name, limit, offset):
                response = fetch_page(name, limit, offset)
                totals.append(response["total_rows"])
                return response["records"]

            df = load_table(page, table, page_size=500)
            # Unordered pages can repeat or skip rows, so check before trusting them
            if len(df) != totals[0] or df.astype(str).duplicated().any():
                raise ValueError("Fetched rows are incomplete or repeated")
            cache[table] = df
        return cache[table]

    for change in comparison["changes"]:
        data = to_data_change(change)
        kind = data["change_type"]

        if kind == "NO_DATA_EFFECT":
            impact = {"affected_rows": 0, "total_rows": 0, "evidence": "INFERRED",
                      "note": "No stored rows are changed"}
            reversibility = {"schema_reversible": True, "data_recoverable": True,
                             "evidence": "INFERRED", "note": "No data is removed"}
        elif kind == "UNSUPPORTED":
            impact = unavailable("This change type is not checked against data yet")
            reversibility = check_reversibility(kind)
        else:
            try:
                df = get_table(data["table"])
                if kind == "ADD_REQUIRED_COLUMN":
                    impact = {"affected_rows": len(df), "total_rows": len(df),
                              "evidence": "VERIFIED", "note": "Existing rows have no value"}
                else:
                    impact = analyze_impact(data, df)
            except Exception as error:
                print(f"Could not analyze {change['change_id']}: {error}")
                impact = unavailable("Could not read table data")
            if kind == "ADD_REQUIRED_COLUMN":
                reversibility = {"schema_reversible": True, "data_recoverable": True,
                                 "evidence": "INFERRED", "note": "The new column can be dropped"}
            else:
                reversibility = check_reversibility(kind)

        change["analysis_type"] = kind
        change["data_impact"] = impact
        change["reversibility"] = reversibility
        change["risk_score"] = score_risk(
            kind,
            dependency_count=change.get("dependencies", {}).get("total_affected_objects"),
            affected_rows=impact["affected_rows"],
            total_rows=impact["total_rows"],
            evidence=impact["evidence"],
            severity=SEVERITY_POINTS.get(change["risk_level"]),
        )
    return comparison
