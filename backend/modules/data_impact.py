"""Milestone 10: how many real rows does a proposed change affect?"""
import re
from decimal import Decimal, InvalidOperation

import pandas as pd

INTEGER_RANGES = {"smallint": (-32768, 32767), "integer": (-2147483648, 2147483647)}


def load_table(fetch_page, table, page_size=1000, columns=None, max_rows=1_000_000):
    """fetch_page(table, limit, offset) must return a list of row dicts."""
    rows, offset = [], 0
    while True:
        page = fetch_page(table, page_size, offset)
        if not isinstance(page, list) or not all(isinstance(row, dict) for row in page):
            raise ValueError("Unexpected database response")
        if not page:
            # dtype=object keeps 1 as 1 instead of turning it into 1.0
            return pd.DataFrame(rows, dtype=object) if rows else pd.DataFrame(columns=columns)
        rows.extend(page)
        offset += len(page)
        if len(rows) > max_rows:
            raise ValueError("Too many rows; pagination may not be advancing")


def _text(value):
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def analyze_impact(change, df, ref_df=None):
    """change: {change_type, table, column | columns, new_length, new_type, ref_column}"""
    kind = change.get("change_type")
    total = len(df)
    cols = change.get("columns") or ([change["column"]] if change.get("column") else [])

    def result(affected, evidence="VERIFIED", note=""):
        return {"change_type": kind, "table": change.get("table"), "total_rows": total,
                "affected_rows": affected, "evidence": evidence, "note": note}

    def unavailable(note):
        return result(None, "UNAVAILABLE", note)

    if kind == "NO_DATA_EFFECT":
        return result(0, "INFERRED", "No stored rows are changed")
    if kind == "ADD_REQUIRED_COLUMN":
        return result(total, note="Existing rows would have no value")
    if kind not in {"DROP_TABLE", "DROP_COLUMN", "SET_NOT_NULL", "SHRINK_VARCHAR", "ADD_UNIQUE",
                    "SET_PRIMARY_KEY", "ADD_FOREIGN_KEY", "NARROW_INTEGER",
                    "NARROW_NUMERIC", "TIMESTAMP_TO_DATE"}:
        return unavailable(f"Unsupported change type: {kind}")
    length = change.get("new_length")
    if kind == "SHRINK_VARCHAR" and (type(length) is not int or length <= 0):
        return unavailable("A valid new_length is required")
    if kind == "DROP_TABLE":
        return result(total)
    if not cols:
        return unavailable("No column was given")
    if len(df.columns) and any(c not in df.columns for c in cols):
        return unavailable("Column missing from fetched data")
    if total == 0:
        return result(0, note="Table has no rows")

    if kind == "SET_NOT_NULL":
        return result(int(df[cols[0]].isna().sum()))
    if kind == "SHRINK_VARCHAR":
        return result(sum(len(_text(v)) > length for v in df[cols[0]].dropna()))
    if kind == "ADD_UNIQUE":
        present = df.dropna(subset=cols)[cols].apply(lambda s: s.map(_text))
        return result(int(present.duplicated(keep=False).sum()))
    if kind == "SET_PRIMARY_KEY":
        empty = df[cols].isna().any(axis=1)
        repeated = df[cols].apply(lambda s: s.map(_text)).duplicated(keep=False)
        return result(int((empty | repeated).sum()), note="Rows with empty or repeated key values")
    if kind == "DROP_COLUMN":
        return result(int(df[cols[0]].notna().sum()))
    if kind == "NARROW_INTEGER":
        if change.get("new_type") not in INTEGER_RANGES:
            return unavailable("Unsupported integer type")
        low, high = INTEGER_RANGES[change["new_type"]]
        try:
            return result(sum(not low <= int(v) <= high for v in df[cols[0]].dropna()))
        except (TypeError, ValueError):
            return unavailable("Column has values that are not whole numbers")
    if kind == "TIMESTAMP_TO_DATE":
        times = [re.search(r"[T ](\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?)", str(v))
                 for v in df[cols[0]].dropna()]
        return result(sum(bool(t and re.search("[1-9]", t[1])) for t in times),
                      note="Rows that would lose a time of day")
    if kind == "NARROW_NUMERIC":
        try:
            values = [Decimal(str(v)) for v in df[cols[0]].dropna()]
            step = Decimal(1).scaleb(-change["scale"])
            if change.get("precision") is not None:
                limit = Decimal(10) ** (change["precision"] - change["scale"])
            else:
                limit = Decimal(INTEGER_RANGES.get(change.get("new_type"), (0, 2**63 - 1))[1]) + 1
            return result(sum(abs(v) >= limit or v % step != 0 for v in values),
                          note="Rows that are too large or would be rounded")
        except (InvalidOperation, KeyError):
            return unavailable("Column has values that are not numbers")
    # ADD_FOREIGN_KEY: values with no matching row in the referenced table
    ref = change.get("ref_column")
    if ref_df is None or (len(ref_df.columns) and ref not in ref_df.columns):
        return unavailable("Referenced table data is not available")
    known = {_text(v) for v in ref_df[ref].dropna()} if len(ref_df) else set()
    return result(sum(_text(v) not in known for v in df[cols[0]].dropna()),
                  note="Rows with no matching parent row")
