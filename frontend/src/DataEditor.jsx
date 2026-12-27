import { useState } from "react";
import { TABLE, setStore, useDataset } from "./datasetStore";
import { downloadCsv, same } from "./datasetUtils";

const PAGE = 20;
const small = "px-4 py-2 rounded-xl bg-slate-900 border border-slate-700 cursor-pointer disabled:opacity-40";

export default function DataEditor({ onSaved }) {
  const { draft, baseline } = useDataset();
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const [error, setError] = useState("");

  const before = new Map(baseline.records.map((r) => [r.id, r]));
  const setRows = (rows) => {
    setStore({ draft: { ...draft, rows } });
    setError("");
  };
  const change = (uid, patch) => setRows(draft.rows.map((r) => (r.uid === uid ? { ...r, ...patch } : r)));
  const addRow = () => {
    const uid = draft.rows.reduce((max, r) => Math.max(max, r.uid), -1) + 1;
    const values = Object.fromEntries(draft.columns.map((c) => [c, ""]));
    setRows([{ uid, values, deleted: false, locked: false }, ...draft.rows]);
    setSearch("");
    setPage(0);
  };

  const result = () => ({ columns: draft.columns, records: draft.rows.filter((r) => !r.deleted).map((r) => r.values) });
  const save = () => {
    const data = result();
    if (draft.columns.includes("id")) {
      const ids = data.records.map((r) => r.id.trim());
      if (ids.some((id) => !id)) return setError("Every row needs an id.");
      if (new Set(ids).size !== ids.length) return setError("Two rows have the same id.");
    }
    setStore({ working: data, source: "Edited in the app", draft: null });
    onSaved();
  };

  const edited = (row, c) => {
    const old = before.get(row.values.id);
    return old && c in old && !same(old[c], row.values[c]);
  };
  const editedCells = draft.rows
    .filter((r) => !r.deleted)
    .reduce((n, r) => n + draft.columns.filter((c) => edited(r, c)).length, 0);
  const newRows = draft.rows.filter((r) => !r.deleted && !before.has(r.values.id)).length;
  const deletedRows = draft.rows.filter((r) => r.deleted).length;

  const q = search.trim().toLowerCase();
  const found = q ? draft.rows.filter((r) => Object.values(r.values).some((v) => v.toLowerCase().includes(q))) : draft.rows;
  const pages = Math.max(1, Math.ceil(found.length / PAGE));
  const current = Math.min(page, pages - 1);

  return (
    <div className="p-5 rounded-2xl bg-slate-900/70 border border-cyan-700 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="font-semibold text-white text-base">Editing a working copy</p>
          <p className="text-slate-400">{editedCells} cells changed · {newRows} rows added · {deletedRows} rows deleted</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button onClick={save} className="px-4 py-2 rounded-xl bg-emerald-600 text-white font-semibold cursor-pointer">Save Changes</button>
          <button onClick={() => setStore({ draft: null })} className={small}>Cancel</button>
          <button onClick={() => downloadCsv(result(), `${TABLE}_edited.csv`)} className={`${small} text-cyan-300`}>Download as CSV</button>
        </div>
      </div>
      {error && <p className="text-rose-300">{error}</p>}
      <div className="flex gap-3">
        <input value={search} onChange={(e) => { setSearch(e.target.value); setPage(0); }} placeholder="Search by name, id or any value"
          className="flex-1 min-w-0 px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 text-slate-100" />
        <button onClick={addRow} className={`${small} text-cyan-300`}>+ Add row</button>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-left">
          <thead className="text-xs uppercase text-slate-400">
            <tr>
              {draft.columns.map((c) => <th key={c} className="px-1 py-2">{c}</th>)}
              <th className="px-1 py-2">action</th>
            </tr>
          </thead>
          <tbody>
            {found.slice(current * PAGE, (current + 1) * PAGE).map((r) => (
              <tr key={r.uid}>
                {draft.columns.map((c) => (
                  <td key={c} className="p-1">
                    <input
                      aria-label={`${c} of row ${r.uid + 1}`}
                      value={r.values[c]}
                      disabled={r.deleted || (c === "id" && r.locked)}
                      onChange={(e) => change(r.uid, { values: { ...r.values, [c]: e.target.value } })}
                      className={`w-full min-w-32 px-2 py-2 rounded-lg border ${
                        r.deleted ? "bg-rose-950 border-rose-800 text-rose-300 line-through"
                          : !before.has(r.values.id) ? "bg-emerald-950 border-emerald-600"
                          : edited(r, c) ? "bg-amber-950 border-amber-400 text-amber-200"
                          : "bg-[#070b14] border-slate-700"
                      }`}
                    />
                  </td>
                ))}
                <td className="p-1">
                  <button onClick={() => change(r.uid, { deleted: !r.deleted })} className={`${small} text-rose-300`}>
                    {r.deleted ? "Undo" : "Delete"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex items-center gap-3 text-slate-300">
        <button disabled={current === 0} onClick={() => setPage(current - 1)} className={small}>Previous</button>
        <span>Page {current + 1} of {pages} ({found.length} rows)</span>
        <button disabled={current >= pages - 1} onClick={() => setPage(current + 1)} className={small}>Next</button>
      </div>
    </div>
  );
}
