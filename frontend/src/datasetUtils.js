import { fetchTableRecords } from "./services/api";

export function errorText(err) {
  if (err?.response) return err.response.data?.detail || `Server error ${err.response.status}.`;
  if (err?.request) return "No reply from the backend. Is it running?";
  return err?.message || "Something went wrong.";
}

// Reads CSV text, including quoted commas and line breaks
export function parseCsv(text) {
  const rows = [];
  let row = [], cell = "", quoted = false;
  const s = text.replace(/^\uFEFF/, "");
  for (let i = 0; i < s.length; i++) {
    const c = s[i];
    if (quoted) {
      if (c === '"' && s[i + 1] === '"') { cell += '"'; i++; }
      else if (c === '"') quoted = false;
      else cell += c;
    } else if (c === '"') quoted = true;
    else if (c === ",") { row.push(cell); cell = ""; }
    else if (c === "\n") { row.push(cell); rows.push(row); row = []; cell = ""; }
    else if (c !== "\r") cell += c;
  }
  if (quoted) throw new Error("The CSV file has an unclosed quote.");
  if (cell !== "" || row.length) { row.push(cell); rows.push(row); }
  const [columns = [], ...body] = rows.filter((r) => r.some((v) => v !== ""));
  if (!columns.length || !body.length) throw new Error("The CSV file has no data rows.");
  if (columns.some((c) => !c.trim()) || new Set(columns).size !== columns.length)
    throw new Error("The CSV file has empty or repeated column names.");
  const bad = body.findIndex((r) => r.length !== columns.length);
  if (bad !== -1) throw new Error(`Data row ${bad + 1} has the wrong number of values.`);
  // Removes the apostrophe that the download adds in front of formula-like text
  const plain = (v) => v.replace(/^'(?=[=+\-@\t\r])/, "");
  return {
    columns,
    records: body.map((r) => Object.fromEntries(columns.map((c, i) => [c, plain(r[i])]))),
  };
}

// Treats 100 and 100.00 as equal
export function same(a, b) {
  const number = /^-?\d+(\.\d+)?$/;
  return a === b || (number.test(a) && number.test(b) && Number(a) === Number(b));
}

// Loads every row of a Supabase table, 500 at a time
export async function loadTable(table) {
  const rows = [];
  let total = 0;
  do {
    const page = await fetchTableRecords(table, 500, rows.length);
    total = page.total_rows;
    if (!page.records.length) break;
    rows.push(...page.records);
  } while (rows.length < total);
  if (rows.length !== total) throw new Error("Not all rows could be loaded.");
  return {
    columns: Object.keys(rows[0] || {}),
    records: rows.map((r) =>
      Object.fromEntries(Object.entries(r).map(([k, v]) => [k, v === null ? "" : String(v)])),
    ),
  };
}

export function toCsv({ columns, records }) {
  const cell = (value) => {
    // Stops a spreadsheet from running a value as a formula
    const v = /^[=+\-@\t\r]/.test(value) && !/^-?\d+(\.\d+)?$/.test(value) ? `'${value}` : value;
    return /[",\r\n]/.test(v) ? `"${v.replaceAll('"', '""')}"` : v;
  };
  return [columns, ...records.map((r) => columns.map((c) => r[c]))]
    .map((row) => row.map(cell).join(","))
    .join("\n");
}

export function compare(oldData, newData, key) {
  const index = (data) => {
    const map = new Map();
    for (const r of data.records) {
      if (r[key] === "" || map.has(r[key]))
        throw new Error(`Column "${key}" has empty or repeated values.`);
      map.set(r[key], r);
    }
    return map;
  };
  const before = index(oldData);
  const after = index(newData);
  const shared = oldData.columns.filter((c) => c !== key && newData.columns.includes(c));
  const changed = [];
  for (const [id, row] of before) {
    if (!after.has(id)) continue;
    for (const c of shared)
      if (!same(row[c], after.get(id)[c])) changed.push([id, c, row[c], after.get(id)[c]]);
  }
  return {
    added: [...after.keys()].filter((id) => !before.has(id)),
    deleted: [...before.keys()].filter((id) => !after.has(id)),
    changed,
    addedColumns: newData.columns.filter((c) => !oldData.columns.includes(c)),
    removedColumns: oldData.columns.filter((c) => !newData.columns.includes(c)),
  };
}

export function downloadCsv(data, name) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([toCsv(data)], { type: "text/csv" }));
  link.download = name;
  link.click();
  URL.revokeObjectURL(link.href);
}

// Cells and rows of the working copy that differ from the old dataset
export function diff(baseline, working, key = "id") {
  const before = new Map(baseline.records.map((r) => [r[key], r]));
  const ids = new Set(working.records.map((r) => r[key]));
  const added = new Set();
  const changed = new Map();
  let cells = 0;
  for (const row of working.records) {
    const old = before.get(row[key]);
    if (!old) {
      added.add(row[key]);
      continue;
    }
    const columns = working.columns.filter((c) => c in old && !same(old[c], row[c]));
    if (columns.length) changed.set(row[key], new Set(columns));
    cells += columns.length;
  }
  const deleted = baseline.records.filter((r) => !ids.has(r[key]));
  return { added, changed, cells, deleted };
}
