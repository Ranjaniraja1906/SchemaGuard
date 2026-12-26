"""Milestone 10: how many real rows does a proposed change affect?"""
import pandas as pd


def load_table(fetch_page, table, page_size=1000):
    """fetch_page(table, limit, offset) must return a list of row dicts."""
    rows, offset = [], 0
    while True:
        page = fetch_page(table, page_size, offset)
        if not page:
            return pd.DataFrame(rows)
        rows.extend(page)
        offset += len(page)


def analyze_impact(change, df):
    """change: {change_type, table, column | columns, new_length}"""
    kind = change["change_type"]
    total = len(df)
    cols = change.get("columns") or ([change["column"]] if change.get("column") else [])

    def result(affected, evidence="VERIFIED", note=""):
        return {"change_type": kind, "table": change.get("table"), "total_rows": total,
                "affected_rows": affected, "evidence": evidence, "note": note}

    if total == 0:
        return result(0, note="Table has no rows")
    if kind == "DROP_TABLE":
        return result(total)
    if not cols or any(c not in df.columns for c in cols):
        return result(None, "UNAVAILABLE", "Column missing from fetched data")
    if kind == "SET_NOT_NULL":
        return result(int(df[cols[0]].isna().sum()))
    if kind == "SHRINK_VARCHAR":
        values = df[cols[0]].dropna().astype(str)
        return result(int((values.str.len() > change["new_length"]).sum()))
    if kind == "ADD_UNIQUE":
        present = df.dropna(subset=cols)
        return result(int(present.duplicated(subset=cols, keep=False).sum()))
    if kind == "DROP_COLUMN":
        return result(int(df[cols[0]].notna().sum()))
    return result(None, "UNAVAILABLE", f"Unsupported change type: {kind}")
