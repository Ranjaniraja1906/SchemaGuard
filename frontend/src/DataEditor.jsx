import { useState } from "react";
import {
  AlertTriangle,
  KeyRound,
  RotateCcw,
  ShieldAlert,
  Trash2,
  X,
} from "lucide-react";
import { TABLE, setStore, useDataset } from "./datasetStore";
import { downloadCsv, same } from "./datasetUtils";

const PAGE = 20;
const small =
  "px-4 py-2 rounded-xl bg-slate-900 border border-slate-700 cursor-pointer disabled:opacity-40";

export default function DataEditor({ onSaved, pkColumns = ["id"] }) {
  const { draft, baseline } = useDataset();
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const [error, setError] = useState("");
  const [pkWarning, setPkWarning] = useState("");
  const [pendingDeleteRow, setPendingDeleteRow] = useState(null);

  const primaryKey = pkColumns[0] || "id";
  const isPkColumn = (col) => pkColumns.includes(col);

  const before = new Map(baseline.records.map((r) => [r[primaryKey], r]));
  const setRows = (rows) => {
    setStore({ draft: { ...draft, rows } });
    setError("");
  };
  const change = (uid, patch) =>
    setRows(draft.rows.map((r) => (r.uid === uid ? { ...r, ...patch } : r)));

  const addRow = () => {
    const uid = draft.rows.reduce((max, r) => Math.max(max, r.uid), -1) + 1;
    const values = Object.fromEntries(draft.columns.map((c) => [c, ""]));
    setRows([
      { uid, values, deleted: false, locked: false, pkDeleted: false },
      ...draft.rows,
    ]);
    setSearch("");
    setPage(0);
    setPkWarning("");
  };

  const handleLockedPkAttempt = (col, value) => {
    setPkWarning(
      `Column "${col}" (value: ${value || "empty"}) is a Primary Key and cannot be edited directly. Changing a Primary Key can break Foreign Key relationships and dataset comparison matching. To remove this row from your local working copy, use the Delete button.`,
    );
  };

  const handleDeleteClick = (row) => {
    setPkWarning("");
    if (row.deleted) {
      change(row.uid, { deleted: false, pkDeleted: false });
      return;
    }
    const hasPkValue = pkColumns.some(
      (col) => String(row.values[col] ?? "").trim() !== "",
    );
    if (hasPkValue) {
      setPendingDeleteRow(row);
    } else {
      change(row.uid, { deleted: true, pkDeleted: false });
    }
  };

  const confirmDeletePkRow = () => {
    if (!pendingDeleteRow) return;
    change(pendingDeleteRow.uid, { deleted: true, pkDeleted: true });
    setPendingDeleteRow(null);
  };

  const result = () => ({
    columns: draft.columns,
    records: draft.rows.filter((r) => !r.deleted).map((r) => r.values),
  });

  const save = () => {
    const data = result();
    if (draft.columns.includes(primaryKey)) {
      const ids = data.records.map((r) => String(r[primaryKey] ?? "").trim());
      if (ids.some((id) => !id)) {
        return setError(`Every row needs a Primary Key (${primaryKey}).`);
      }
      if (new Set(ids).size !== ids.length) {
        return setError(`Two rows have the same Primary Key (${primaryKey}).`);
      }
    }
    setStore({ working: data, source: "Edited in the app", draft: null });
    onSaved();
  };

  const edited = (row, c) => {
    const old = before.get(row.values[primaryKey]);
    return old && c in old && !same(old[c], row.values[c]);
  };

  const editedCells = draft.rows
    .filter((r) => !r.deleted)
    .reduce((n, r) => n + draft.columns.filter((c) => edited(r, c)).length, 0);
  const newRows = draft.rows.filter(
    (r) => !r.deleted && !before.has(r.values[primaryKey]),
  ).length;
  const deletedRows = draft.rows.filter((r) => r.deleted).length;
  const deletedPkRows = draft.rows.filter(
    (r) =>
      r.deleted &&
      (r.pkDeleted ||
        pkColumns.some((col) => String(r.values[col] ?? "").trim() !== "")),
  ).length;

  const q = search.trim().toLowerCase();
  const found = q
    ? draft.rows.filter((r) =>
        Object.values(r.values).some((v) =>
          String(v).toLowerCase().includes(q),
        ),
      )
    : draft.rows;
  const pages = Math.max(1, Math.ceil(found.length / PAGE));
  const current = Math.min(page, pages - 1);

  return (
    <div className="p-5 rounded-2xl bg-slate-900/70 border border-cyan-700 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <p className="font-semibold text-white text-base">
              Editing a working copy ({TABLE})
            </p>
            <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
              Local Copy Only · Supabase Untouched
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-slate-400 text-xs">
            <span>
              {editedCells} cells changed · {newRows} rows added · {deletedRows}{" "}
              rows deleted
            </span>
            {deletedPkRows > 0 && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-rose-500/20 text-rose-300 border border-rose-500/40 font-semibold">
                <ShieldAlert className="w-3 h-3" />
                {deletedPkRows} Primary Key row deletion
                {deletedPkRows > 1 ? "s" : ""}
              </span>
            )}
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={save}
            className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-semibold cursor-pointer transition"
          >
            Save Changes
          </button>
          <button onClick={() => setStore({ draft: null })} className={small}>
            Cancel
          </button>
          <button
            onClick={() => downloadCsv(result(), `${TABLE}_edited.csv`)}
            className={`${small} text-cyan-300`}
          >
            Download as CSV
          </button>
        </div>
      </div>

      {/* Primary Key Legend Hint */}
      <div className="flex flex-wrap items-center gap-3 text-xs px-3 py-2 rounded-xl bg-slate-950/80 border border-slate-800 text-slate-300">
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-indigo-500/20 text-indigo-300 border border-indigo-500/40 font-semibold">
          <KeyRound className="w-3 h-3" />
          PK
        </span>
        <span>
          Primary Key columns ({pkColumns.join(", ")}) are protected from direct
          edits. You can still delete a row from this local working copy after
          confirming the warning.
        </span>
      </div>

      {/* Primary Key Edit Warning Banner */}
      {pkWarning && (
        <div className="p-3.5 rounded-xl bg-amber-500/15 border border-amber-500/50 text-amber-100 text-xs flex items-start justify-between gap-3">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold text-amber-300">
                Primary Key Edit Warning
              </p>
              <p className="mt-0.5 text-amber-100/90">{pkWarning}</p>
            </div>
          </div>
          <button
            onClick={() => setPkWarning("")}
            aria-label="Dismiss Primary Key warning"
            className="text-amber-300 hover:text-white cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {error && <p className="text-rose-300 text-sm">{error}</p>}

      {/* Primary Key Row Deletion Confirmation Modal */}
      {pendingDeleteRow && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4">
          <div className="max-w-md w-full p-5 rounded-2xl bg-slate-900 border border-rose-500/60 shadow-2xl space-y-4">
            <div className="flex items-start gap-3">
              <div className="p-2 rounded-xl bg-rose-500/20 text-rose-400 shrink-0">
                <ShieldAlert className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base font-semibold text-white">
                  Confirm Primary Key Row Deletion
                </h3>
                <p className="text-xs text-slate-300 mt-1">
                  This row contains a{" "}
                  <strong className="text-rose-300">Primary Key</strong> (
                  {pkColumns
                    .map((col) => `${col} = ${pendingDeleteRow.values[col]}`)
                    .join(", ")}
                  ). Deleting a Primary Key row can break Foreign Key references
                  in dependent tables and cause data loss if applied to a live
                  database.
                </p>
                <p className="text-xs text-emerald-300 mt-2">
                  Safe preview: This only removes the row from your local
                  working copy. Supabase will never be changed.
                </p>
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button
                onClick={() => setPendingDeleteRow(null)}
                className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-medium cursor-pointer"
              >
                Cancel
              </button>
              <button
                onClick={confirmDeletePkRow}
                className="px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-500 text-white text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5"
              >
                <Trash2 className="w-3.5 h-3.5" />
                Confirm Delete PK Row
              </button>
            </div>
          </div>
        </div>
      )}

      <div className="flex gap-3">
        <input
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(0);
          }}
          placeholder="Search by name, id or any value"
          className="flex-1 min-w-0 px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 text-slate-100"
        />
        <button onClick={addRow} className={`${small} text-cyan-300`}>
          + Add row
        </button>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left">
          <thead className="text-xs uppercase text-slate-400">
            <tr>
              {draft.columns.map((c) => (
                <th key={c} className="px-1 py-2">
                  <div className="inline-flex items-center gap-1.5">
                    <span>{c}</span>
                    {isPkColumn(c) && (
                      <span
                        title="Primary Key column"
                        className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-indigo-500/20 text-indigo-300 border border-indigo-500/40 text-[10px] font-bold normal-case"
                      >
                        <KeyRound className="w-2.5 h-2.5" />
                        PK
                      </span>
                    )}
                  </div>
                </th>
              ))}
              <th className="px-1 py-2">action</th>
            </tr>
          </thead>
          <tbody>
            {found.slice(current * PAGE, (current + 1) * PAGE).map((r) => {
              const isPkDeletedRow =
                r.deleted &&
                (r.pkDeleted ||
                  pkColumns.some(
                    (col) => String(r.values[col] ?? "").trim() !== "",
                  ));
              return (
                <tr key={r.uid}>
                  {draft.columns.map((c) => {
                    const isLockedPk = isPkColumn(c) && r.locked;
                    return (
                      <td key={c} className="p-1">
                        <input
                          aria-label={`${c} of row ${r.uid + 1}`}
                          value={r.values[c]}
                          disabled={r.deleted}
                          readOnly={isLockedPk}
                          title={
                            isLockedPk
                              ? `Primary Key (${c}) — click for warning`
                              : undefined
                          }
                          onClick={() => {
                            if (!r.deleted && isLockedPk) {
                              handleLockedPkAttempt(c, r.values[c]);
                            }
                          }}
                          onKeyDown={(e) => {
                            if (
                              !r.deleted &&
                              isLockedPk &&
                              e.key.length === 1
                            ) {
                              e.preventDefault();
                              handleLockedPkAttempt(c, r.values[c]);
                            }
                          }}
                          onChange={(e) => {
                            if (isLockedPk) {
                              handleLockedPkAttempt(c, r.values[c]);
                              return;
                            }
                            change(r.uid, {
                              values: { ...r.values, [c]: e.target.value },
                            });
                          }}
                          className={`w-full min-w-32 px-2 py-2 rounded-lg border ${
                            r.deleted
                              ? "bg-rose-950 border-rose-800 text-rose-300 line-through"
                              : isLockedPk
                                ? "bg-indigo-950/40 border-indigo-500/40 text-indigo-200 cursor-not-allowed"
                                : !before.has(r.values[primaryKey])
                                  ? "bg-emerald-950 border-emerald-600"
                                  : edited(r, c)
                                    ? "bg-amber-950 border-amber-400 text-amber-200"
                                    : "bg-[#070b14] border-slate-700"
                          }`}
                        />
                      </td>
                    );
                  })}
                  <td className="p-1 whitespace-nowrap">
                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => handleDeleteClick(r)}
                        className={`${small} inline-flex items-center gap-1.5 ${
                          r.deleted ? "text-amber-300" : "text-rose-300"
                        }`}
                      >
                        {r.deleted ? (
                          <>
                            <RotateCcw className="w-3.5 h-3.5" />
                            Undo
                          </>
                        ) : (
                          <>
                            <Trash2 className="w-3.5 h-3.5" />
                            Delete
                          </>
                        )}
                      </button>
                      {isPkDeletedRow && (
                        <span className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-rose-500/20 text-rose-300 border border-rose-500/50 text-[10px] font-bold uppercase tracking-wide">
                          <ShieldAlert className="w-3 h-3" />
                          PK Row Deleted
                        </span>
                      )}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="flex items-center gap-3 text-slate-300">
        <button
          disabled={current === 0}
          onClick={() => setPage(current - 1)}
          className={small}
        >
          Previous
        </button>
        <span>
          Page {current + 1} of {pages} ({found.length} rows)
        </span>
        <button
          disabled={current >= pages - 1}
          onClick={() => setPage(current + 1)}
          className={small}
        >
          Next
        </button>
      </div>
    </div>
  );
}
