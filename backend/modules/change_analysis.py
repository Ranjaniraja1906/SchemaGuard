"""Connects Member 1's detected changes to data impact, risk and reversibility."""
import copy
import logging
import re

from modules.data_impact import analyze_impact, load_table
from modules.recoverability import check_reversibility
from modules.risk_scoring import score_risk

logger = logging.getLogger(__name__)
INTEGERS = {"smallint": 1, "integer": 2, "bigint": 3}


def classify_type_change(old, new):
    """Return (kind, extra values) for a column type change."""
    old, new = str(old), str(new)
    varchar = r"character varying(?:\((\d+)\))?"
    old_text, new_text = re.fullmatch(varchar, old), re.fullmatch(varchar, new)
    if new == "text" and old_text:
        return "NO_DATA_EFFECT", {}
    if new_text and (old_text or old == "text"):
        new_length = int(new_text[1]) if new_text[1] else None
        old_length = int(old_text[1]) if old_text and old_text[1] else None
        if new_length is None or (old_length and new_length >= old_length):
            return "NO_DATA_EFFECT", {}
        return "SHRINK_VARCHAR", {"new_length": new_length}
    if old in INTEGERS and new in INTEGERS:
        if INTEGERS[new] >= INTEGERS[old]:
            return "NO_DATA_EFFECT", {}
        return "NARROW_INTEGER", {"new_type": new}
    if old in INTEGERS and new == "numeric":
        return "NO_DATA_EFFECT", {}
    number = r"numeric\((\d+),(\d+)\)"
    a, b = re.fullmatch(number, old), re.fullmatch(number, new)
    if a and (new == "numeric" or (
            b and int(b[2]) >= int(a[2]) and int(b[1]) - int(b[2]) >= int(a[1]) - int(a[2]))):
        return "NO_DATA_EFFECT", {}
    if old == "date" and new.startswith("timestamp"):
        return "NO_DATA_EFFECT", {}
    new_number = re.fullmatch(number, new)
    if new_number and (old in INTEGERS or old == "numeric" or a):
        return "NARROW_NUMERIC", {"precision": int(new_number[1]), "scale": int(new_number[2])}
    if new in INTEGERS and (old == "numeric" or a):
        return "NARROW_NUMERIC", {"precision": None, "scale": 0, "new_type": new}
    if old == "timestamp without time zone" and new == "date":
        return "TIMESTAMP_TO_DATE", {}
    return "UNSUPPORTED", {}


def to_data_change(change):
    """Return the data check needed, or 'NO_DATA_EFFECT' / 'UNSUPPORTED'."""
    obj, action = change.get("object_type"), change.get("change_type")
    old, new = change.get("old_definition"), change.get("new_definition")
    data = {"table": change.get("table_name")}
    name = change.get("object_name") or ""
    if "." in name:
        data["column"] = name.split(".", 1)[1]
    kind, extra = "UNSUPPORTED", {}

    if change.get("new_table") and obj != "CHECK_CONSTRAINT":
        kind = "NO_DATA_EFFECT"
    elif obj == "TABLE":
        kind = {"DELETED": "DROP_TABLE", "ADDED": "NO_DATA_EFFECT"}.get(action, kind)
    elif obj == "COLUMN" and action == "DELETED":
        kind = "DROP_COLUMN"
    elif obj == "COLUMN" and action == "ADDED" and isinstance(new, dict):
        required = not new.get("nullable", True) and new.get("default") is None
        kind = "ADD_REQUIRED_COLUMN" if required else "NO_DATA_EFFECT"
    elif obj == "COLUMN_TYPE":
        kind, extra = classify_type_change(old, new)
    elif obj == "NOT_NULL_CONSTRAINT":
        kind = "SET_NOT_NULL" if new == "NOT NULL" else "NO_DATA_EFFECT"
    elif obj == "UNIQUE_CONSTRAINT":
        kind = "ADD_UNIQUE" if action == "ADDED" else "NO_DATA_EFFECT"
        if change.get("columns"):
            extra = {"columns": change["columns"]}
    elif obj == "DEFAULT":
        kind = "NO_DATA_EFFECT"
    elif obj == "PRIMARY_KEY" and new:
        kind, extra = "SET_PRIMARY_KEY", {"columns": list(new)}
    elif obj == "FOREIGN_KEY" and action == "DELETED":
        kind = "NO_DATA_EFFECT"
    elif obj == "FOREIGN_KEY" and action == "ADDED" and isinstance(new, dict):
        kind = "ADD_FOREIGN_KEY"
        extra = {"column": new.get("column"), "ref_table": new.get("references_table"),
                 "ref_column": new.get("references_column")}
    elif obj == "VIEW" or (obj == "INDEX" and not (
            action == "ADDED" and isinstance(new, dict) and new.get("unique"))):
        kind = "NO_DATA_EFFECT"
    return {**data, **extra, "change_type": kind}


def unavailable(note):
    return {"affected_rows": None, "total_rows": None, "evidence": "UNAVAILABLE", "note": note}


def analyze_changes(comparison, fetch_page, schema=None):
    """Return a new result; the input is left unchanged."""
    result = copy.deepcopy(comparison)
    cache = {}

    def get_table(table):
        if table not in cache:
            totals = []

            def page(name, limit, offset):
                response = fetch_page(name, limit, offset)
                if (not isinstance(response, dict) or "records" not in response
                        or type(response.get("total_rows")) is not int):
                    raise ValueError("Unexpected database response")
                totals.append(response["total_rows"])
                return response["records"]

            known = ((schema or {}).get("tables", {}).get(table) or {}).get("columns")
            df = load_table(page, table, page_size=500, columns=list(known) if known else None)
            if len(df) != totals[0] or len(set(totals)) > 1:
                raise ValueError("Fetched rows are incomplete or changed while reading")
            # Identical rows can be real, but across pages they could also be a repeat
            unsure = len(totals) > 2 and bool(df.astype(str).duplicated().any())
            cache[table] = df, unsure
        return cache[table]

    for change in result["changes"]:
        data = to_data_change(change)
        kind = data["change_type"]

        if kind == "NO_DATA_EFFECT":
            impact = {"affected_rows": 0, "total_rows": 0, "evidence": "INFERRED",
                      "note": "No stored rows are changed"}
        elif kind == "UNSUPPORTED":
            impact = unavailable("This change type is not checked against data")
        else:
            try:
                df, unsure = get_table(data["table"])
                ref_df = None
                if kind == "ADD_FOREIGN_KEY":
                    ref_df, ref_unsure = get_table(data["ref_table"])
                    unsure = unsure or ref_unsure
                impact = analyze_impact(data, df, ref_df)
                if unsure and impact["evidence"] == "VERIFIED":
                    impact["evidence"] = "INFERRED"
                    impact["note"] = "Identical rows found and page order is not guaranteed"
            except Exception:
                logger.exception("Could not analyze %s", change.get("change_id"))
                impact = unavailable("Could not read table data")

        change["analysis_type"] = kind
        change["support_status"] = ("UNSUPPORTED" if kind == "UNSUPPORTED" else
                                    "UNAVAILABLE" if impact["evidence"] == "UNAVAILABLE"
                                    else "SUPPORTED")
        change["data_impact"] = impact
        change["reversibility"] = check_reversibility(kind, affected_rows=impact["affected_rows"])
        change["risk_score"] = score_risk(
            kind,
            dependency_count=(change.get("dependencies") or {}).get("total_affected_objects"),
            affected_rows=impact["affected_rows"],
            total_rows=impact["total_rows"],
            evidence=impact["evidence"],
        )
    return result
