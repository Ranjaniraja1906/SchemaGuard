import { useEffect, useState } from "react";
import { TABLE, loadBaseline, useDataset } from "./datasetStore";
import { diff } from "./datasetUtils";

const PAGE = 20;
const small = "px-4 py-2 rounded-xl bg-slate-900 border border-slate-700 cursor-pointer disabled:opacity-40";
const box = "p-10 rounded-2xl bg-slate-900/70 border border-slate-800 text-center text-slate-400 space-y-3";

export default function ModifiedExplorer({ table, onEdit }) {
  const { baseline, working, source, loadError } = useDataset();
  const [page, setPage] = useState(0);
  useEffect(() => { loadBaseline(); }, []);

  if (table !== TABLE)
    return <div className={box}>There is no modified copy of {table}. Only {TABLE} can be edited.</div>;
  if (!working)
    return (
      <div className={box}>
        <p>No modified dataset yet. Edit the data or upload a CSV first.</p>
        <button onClick={onEdit} className={`${small} text-cyan-300`}>Go to Compare Datasets</button>
      </div>
    );
  if (loadError) return <div className={`${box} text-rose-300`}>Could not load the original data: {loadError}</div>;
  if (!baseline) return <div className={box}>Loading the original data...</div>;

  const hasId = working.columns.includes("id");
  const d = hasId ? diff(baseline, working) : null;
  // Deleted rows are listed first so that they are not missed
  const rows = [...(d?.deleted ?? []).map((row) => ({ row, deleted: true })), ...working.records.map((row) => ({ row }))];
  const pages = Math.max(1, Math.ceil(rows.length / PAGE));
  const current = Math.min(page, pages - 1);

  return (
    <div className="space-y-3 text-sm">
      <p className="text-slate-300">
        {source} · {working.records.length.toLocaleString()} rows
        {d && <span className="text-amber-300"> · {d.cells} cells changed · {d.added.size} added · {d.deleted.length} deleted</span>}
      </p>
      <div className="rounded-2xl bg-slate-900/70 border border-slate-800 overflow-x-auto">
        <table className="w-full text-left whitespace-nowrap">
          <thead className="bg-slate-950/90 text-xs uppercase text-slate-400 border-b border-slate-800">
            <tr>{working.columns.map((c) => <th key={c} className="px-4 py-3">{c}</th>)}</tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {rows.slice(current * PAGE, (current + 1) * PAGE).map(({ row, deleted }, i) => (
              <tr key={`${current}-${i}`} className={deleted ? "bg-rose-500/15 line-through text-rose-300"
                : d?.added.has(row.id) ? "bg-emerald-500/15" : ""}>
                {working.columns.map((c) => (
                  <td key={c} className={`px-4 py-2.5 font-mono text-xs ${
                    !deleted && d?.changed.get(row.id)?.has(c) ? "bg-amber-500/25 text-amber-200 font-bold" : ""}`}>
                    {row[c] === "" ? <span className="italic text-slate-500">empty</span> : row[c]}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex items-center gap-3 text-slate-300">
        <button disabled={current === 0} onClick={() => setPage(current - 1)} className={small}>Previous</button>
        <span>Page {current + 1} of {pages}</span>
        <button disabled={current >= pages - 1} onClick={() => setPage(current + 1)} className={small}>Next</button>
      </div>
    </div>
  );
}
