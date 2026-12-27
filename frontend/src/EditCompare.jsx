import { useEffect, useState } from "react";
import { fetchTableRecords } from "./services/api";

const PAGE = 20;
// Keeps the draft while you switch tabs. A page refresh clears it.
let draft = null;

const box = "p-4 rounded-2xl bg-slate-900/70 border border-slate-800";
const small = "px-4 py-2 rounded-xl bg-slate-900 border border-slate-700 cursor-pointer disabled:opacity-40";
const str = (v) => (v === null || v === undefined ? "" : String(v));

async function loadRows() {
  const rows = [];
  for (;;) {
    const page = await fetchTableRecords("employees", 1000, rows.length);
    rows.push(...page.records);
    if (!page.records.length || rows.length >= page.total_rows) break;
  }
  return {
    columns: rows.length ? Object.keys(rows[0]) : [],
    rows: rows.map((r, i) => ({ uid: i, values: { ...r }, original: r, deleted: false })),
  };
}

function compare({ columns, rows }) {
  const ids = rows.filter((r) => !r.deleted).map((r) => str(r.values.id).trim());
  if (ids.some((id) => !id)) return { error: "Every row needs an id." };
  if (new Set(ids).size !== ids.length) return { error: "Two rows have the same id." };
  const added = rows.filter((r) => !r.original && !r.deleted);
  const deleted = rows.filter((r) => r.original && r.deleted);
  const changed = rows
    .filter((r) => r.original && !r.deleted)
    .flatMap((r) =>
      columns
        .filter((c) => str(r.values[c]) !== str(r.original[c]))
        .map((c) => ({ id: str(r.original.id), column: c, before: str(r.original[c]), after: str(r.values[c]) })),
    );
  return { added, deleted, changed };
}

export default function EditCompare() {
  const [data, setData] = useState(draft);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (data) return;
    loadRows()
      .then((loaded) => {
        draft = loaded;
        setData(loaded);
      })
      .catch((err) => setError(err?.response?.data?.detail || err.message));
  }, [data]);

  if (!data)
    return <p className={error ? "text-rose-300" : "text-slate-400"}>{error || "Loading employees from Supabase..."}</p>;

  const update = (rows) => {
    draft = { ...data, rows };
    setData(draft);
    setResult(null);
  };
  const change = (uid, patch) => update(data.rows.map((r) => (r.uid === uid ? { ...r, ...patch } : r)));

  const addRow = () => {
    const uid = data.rows.reduce((max, r) => Math.max(max, r.uid), -1) + 1;
    const values = Object.fromEntries(data.columns.map((c) => [c, ""]));
    update([{ uid, values, original: null, deleted: false }, ...data.rows]);
    setSearch("");
    setPage(0);
  };

  const discard = () => {
    if (!window.confirm("Discard all your edits and load Supabase data again?")) return;
    draft = null;
    setData(null);
    setResult(null);
    setError("");
    setPage(0);
  };

  const q = search.trim().toLowerCase();
  const found = q
    ? data.rows.filter((r) => Object.values(r.values).some((v) => str(v).toLowerCase().includes(q)))
    : data.rows;
  const pages = Math.max(1, Math.ceil(found.length / PAGE));
  const current = Math.min(page, pages - 1);

  return (
    <div className="space-y-4 text-sm">
      <div className={box}>
        <h2 className="text-lg font-semibold text-white">Edit employees directly</h2>
        <p className="text-slate-400">Loaded from Supabase. Your edits are a draft on this screen only.</p>
      </div>

      <div className="flex gap-3">
        <input
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(0);
          }}
          placeholder="Search by name, id or any value"
          className="flex-1 px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 text-slate-100"
        />
        <button onClick={addRow} className={`${small} text-cyan-300`}>+ Add row</button>
      </div>

      <div className={`${box} overflow-x-auto`}>
        <table className="w-full text-left">
          <thead className="text-xs uppercase text-slate-400">
            <tr>
              {data.columns.map((c) => <th key={c} className="px-1 py-2">{c}</th>)}
              <th className="px-1 py-2">action</th>
            </tr>
          </thead>
          <tbody>
            {found.slice(current * PAGE, (current + 1) * PAGE).map((r) => (
              <tr key={r.uid}>
                {data.columns.map((c) => {
                  const edited = r.original && str(r.values[c]) !== str(r.original[c]);
                  const style = r.deleted
                    ? "bg-rose-950 border-rose-800 text-rose-300 line-through"
                    : edited
                      ? "bg-amber-950 border-amber-400 text-amber-200"
                      : r.original
                        ? "bg-[#070b14] border-slate-700"
                        : "bg-emerald-950 border-emerald-600";
                  return (
                    <td key={c} className="p-1">
                      <input
                        aria-label={`${c} of row ${r.uid + 1}`}
                        value={str(r.values[c])}
                        disabled={r.deleted || (c === "id" && Boolean(r.original))}
                        onChange={(e) => change(r.uid, { values: { ...r.values, [c]: e.target.value } })}
                        className={`w-full min-w-28 px-2 py-2 rounded-lg border ${style}`}
                      />
                    </td>
                  );
                })}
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

      <div className="flex flex-wrap items-center gap-4">
        <button
          onClick={() => {
            const next = compare(data);
            setError(next.error || "");
            setResult(next.error ? null : next);
          }}
          className="px-6 py-2 rounded-xl bg-cyan-700 text-white font-semibold cursor-pointer"
        >
          Compare with Supabase
        </button>
        <button onClick={discard} className="underline text-cyan-300 cursor-pointer">Discard my edits</button>
        {error && <span className="text-rose-300">{error}</span>}
      </div>

      {result && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className={`${box} text-emerald-300`}>Rows added: {result.added.length}</div>
            <div className={`${box} text-rose-300`}>Rows deleted: {result.deleted.length}</div>
            <div className={`${box} text-amber-300`}>Values changed: {result.changed.length}</div>
          </div>
          <div className={`${box} max-h-72 overflow-auto space-y-1`}>
            {result.changed.map((c) => (
              <p key={`${c.id}-${c.column}`}>
                id {c.id} · {c.column}: {c.before || "(empty)"} → <strong className="text-amber-300">{c.after || "(empty)"}</strong>
              </p>
            ))}
            {result.added.map((r) => <p key={r.uid} className="text-emerald-300">id {str(r.values.id)} · row added</p>)}
            {result.deleted.map((r) => (
              <p key={r.uid} className="text-rose-300">id {str(r.original.id)} · row deleted (possible data loss)</p>
            ))}
            {!result.added.length && !result.changed.length && !result.deleted.length && <p>No differences.</p>}
          </div>
        </>
      )}
    </div>
  );
}
