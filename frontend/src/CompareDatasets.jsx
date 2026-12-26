import { useEffect, useState } from "react";
import { fetchLiveSchema, fetchTableRecords } from "./services/api";

// Reads CSV text, including quoted commas and line breaks
function parseCsv(text) {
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
  if (cell !== "" || row.length) { row.push(cell); rows.push(row); }
  const [columns = [], ...body] = rows.filter((r) => r.some((v) => v !== ""));
  return {
    columns,
    records: body.map((r) => Object.fromEntries(columns.map((c, i) => [c, r[i] ?? ""]))),
  };
}

// Treats 100 and 100.00 as equal
function same(a, b) {
  const number = /^-?\d+(\.\d+)?$/;
  return a === b || (number.test(a) && number.test(b) && Number(a) === Number(b));
}

// Loads every row of a Supabase table, 500 at a time
async function loadTable(table) {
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

function toCsv({ columns, records }) {
  const cell = (v) => (/[",\r\n]/.test(v) ? `"${v.replaceAll('"', '""')}"` : v);
  return [columns, ...records.map((r) => columns.map((c) => r[c]))]
    .map((row) => row.map(cell).join(","))
    .join("\n");
}

function compare(oldData, newData, key) {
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

export default function CompareDatasets() {
  const [tables, setTables] = useState({});
  const [table, setTable] = useState("");
  const [oldData, setOldData] = useState(null);
  const [newData, setNewData] = useState(null);
  const [key, setKey] = useState("");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    fetchLiveSchema()
      .then(async (schema) => { setTables(schema.tables); setTable("employees"); setKey("id"); const saved = localStorage.getItem("currentDataset"); setOldData(saved ? parseCsv(saved) : await loadTable("employees")); })
      .catch(() => setError("Cannot reach Supabase. Is the backend running?"));
  }, []);

  const chooseTable = async (name) => {
    setTable(name);
    setOldData(null);
    setNewData(null);
    setResult(null);
    setError("");
    setKey(Object.entries(tables[name]?.columns || {}).find(([, c]) => c.primary_key)?.[0] || "");
    if (!name) return;
    try {
      setOldData(await loadTable(name));
    } catch (err) {
      setError(err.message);
    }
  };

  const upload = async (e) => {
    const file = e.target.files[0];
    setNewData(file ? parseCsv(await file.text()) : null);
    setResult(null);
    setError("");
  };

  const download = () => {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([toCsv(oldData)], { type: "text/csv" }));
    link.download = `${table}.csv`;
    link.click();
    URL.revokeObjectURL(link.href);
  };

  const run = () => {
    try {
      if (!newData.columns.includes(key))
        throw new Error(`The new file needs the ID column "${key}".`);
      setResult(compare(oldData, newData, key));
      setError("");
    } catch (err) {
      setResult(null);
      setError(err.message);
    }
  };

  const box = "p-5 rounded-2xl bg-slate-900/70 border border-slate-800";
  const list = (items) =>
    items.length ? items.slice(0, 30).join(", ") + (items.length > 30 ? " ..." : "") : "None";

  return (
    <div className="space-y-5 text-sm">
      <div className="grid md:grid-cols-2 gap-4">
        <div className={box}>
          <p className="font-semibold text-white text-base mb-3">1. Old dataset (current)</p>
          <p className="text-slate-300">{localStorage.getItem("currentDataset") ? "Your last saved dataset" : "Current employees data in Supabase"}</p>
          {table && !oldData && !error && <p className="text-slate-400 mt-3">Loading rows...</p>}
          {oldData && (
            <div className="flex flex-wrap items-center justify-between gap-2 mt-3">
              <span className="text-emerald-300">{oldData.records.length.toLocaleString()} rows loaded</span>
              <button onClick={download} className="underline text-cyan-300 cursor-pointer">Download as CSV</button>
            </div>
          )}
        </div>

        <div className={box}>
          <p className="font-semibold text-white text-base mb-3">2. New dataset (modified CSV)</p>
          <input key={table} type="file" accept=".csv" disabled={!oldData} onChange={upload} className="cursor-pointer" />
          {newData && <p className="text-emerald-300 mt-3">{newData.records.length.toLocaleString()} rows in file</p>}
        </div>
      </div>

      <button onClick={run} disabled={!oldData || !newData}
        className="px-6 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-indigo-600 font-semibold text-white disabled:opacity-40 cursor-pointer">
        3. Compare
      </button>

      {result && <button onClick={() => { localStorage.setItem("currentDataset", toCsv(newData)); setOldData(newData); setNewData(null); setResult(null); document.querySelector("input[type=file]").value = ""; }} className="mr-4 px-5 py-2 rounded-xl bg-emerald-600 text-white font-semibold cursor-pointer">4. Save as current dataset</button>} <button onClick={() => { localStorage.removeItem("currentDataset"); window.location.reload(); }} className="underline text-cyan-300 cursor-pointer">Reset to Supabase data</button> {error && <p className="text-rose-300">{error}</p>}

      {result && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            {[
              ["Rows added", result.added, "bg-emerald-500/10 border-emerald-500/30 text-emerald-200"],
              ["Rows deleted", result.deleted, "bg-rose-500/10 border-rose-500/30 text-rose-200"],
              ["Values changed", result.changed, "bg-amber-500/10 border-amber-500/30 text-amber-200"],
            ].map(([label, items, color]) => (
              <div key={label} className={`p-4 rounded-xl border ${color}`}>
                <p>{label}</p>
                <p className="text-2xl font-bold">{items.length.toLocaleString()}</p>
              </div>
            ))}
          </div>
          <div className={`${box} space-y-1`}>
            <p className="text-emerald-300">Added IDs: {list(result.added)}</p>
            <p className="text-rose-300">Deleted IDs: {list(result.deleted)}</p>
            <p className="text-emerald-300">Columns added: {list(result.addedColumns)}</p>
            <p className="text-rose-300">Columns removed: {list(result.removedColumns)}</p>
          </div>
          {result.changed.length > 0 && (
            <div className={`${box} overflow-x-auto`}>
              <table className="w-full text-left">
                <thead className="text-slate-400">
                  <tr><th>{key}</th><th>Column</th><th>Old value</th><th>New value</th></tr>
                </thead>
                <tbody>
                  {result.changed.slice(0, 100).map((r, i) => (
                    <tr key={i} className="border-t border-slate-800">
                      {r.map((v, j) => <td key={j} className="py-1.5">{v}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
              {result.changed.length > 100 && <p className="text-slate-400">Showing the first 100 changes.</p>}
            </div>
          )}
        </>
      )}
    </div>
  );
}