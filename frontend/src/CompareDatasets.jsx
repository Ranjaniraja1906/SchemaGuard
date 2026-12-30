import { useEffect, useRef, useState } from "react";
import { AlertTriangle, KeyRound, Network, ShieldAlert } from "lucide-react";
import DataEditor from "./DataEditor";
import Member2Answer from "./Member2Answer";
import {
  TABLE,
  loadBaseline,
  reset,
  saveAsCurrent,
  setStore,
  startEdit,
  useDataset,
} from "./datasetStore";
import {
  compare,
  diff,
  downloadCsv,
  errorText,
  parseCsv,
} from "./datasetUtils";

export default function CompareDatasets({
  autoEdit = false,
  liveSchema = null,
  depGraph = null,
  comparison = null,
}) {
  const { baseline, isSaved, loading, loadError, working, source, draft } =
    useDataset();
  const [outcome, setOutcome] = useState(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const fileInput = useRef(null);

  // Detect Primary Key columns from live schema (defaults to ["id"])
  const schemaCols = liveSchema?.tables?.[TABLE]?.columns;
  const detectedPks = schemaCols
    ? Object.entries(schemaCols)
        .filter(([, info]) => info.primary_key)
        .map(([col]) => col)
    : [];
  const pkColumns = detectedPks.length ? detectedPks : ["id"];
  const key = pkColumns[0];

  useEffect(() => {
    loadBaseline();
  }, []);
  useEffect(() => {
    if (autoEdit && baseline && !draft) startEdit(working ?? baseline);
  }, [autoEdit, baseline]); // eslint-disable-line react-hooks/exhaustive-deps

  // A result is shown only while both datasets are still the ones compared
  const result =
    outcome && outcome.old === baseline && outcome.new === working
      ? outcome.data
      : null;
  const summary =
    baseline && working && working.columns.includes(key)
      ? diff(baseline, working, key)
      : null;

  // Live downstream dependents of TABLE from NetworkX graph (when available)
  const downstreamEdges = (depGraph?.react_flow?.edges || []).filter(
    (e) => e.source === TABLE,
  );

  // Matching Member 2 backend impact results (when available from Schema Compare)
  const backendTableImpacts = (comparison?.changes || []).filter((chg) =>
    String(chg.object_name || "")
      .toLowerCase()
      .startsWith(TABLE.toLowerCase()),
  );

  const clearMessages = () => {
    setError("");
    setMessage("");
  };
  const clearNew = () => {
    clearMessages();
    setStore({ working: null, source: "" });
    if (fileInput.current) fileInput.current.value = "";
  };

  const upload = async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    clearMessages();
    try {
      if (!file.name.toLowerCase().endsWith(".csv"))
        throw new Error("Choose a .csv file.");
      const data = parseCsv(await file.text());
      setStore({
        working: data,
        source: `Uploaded file: ${file.name}`,
        draft: null,
      });
      setMessage("File loaded. It is ready to compare.");
    } catch (err) {
      clearNew();
      setError(errorText(err));
    }
    e.target.value = "";
  };

  const run = () => {
    clearMessages();
    try {
      if (!working.columns.includes(key))
        throw new Error(
          `The new dataset needs the Primary Key column "${key}".`,
        );
      setOutcome({
        old: baseline,
        new: working,
        data: compare(baseline, working, key),
      });
    } catch (err) {
      setOutcome(null);
      setError(err.message);
    }
  };

  const save = () => {
    clearMessages();
    if (saveAsCurrent())
      setMessage("Saved as the current dataset in this browser.");
    else
      setError(
        "The browser could not save it. It is kept only until you refresh the page.",
      );
  };

  const box =
    "p-5 rounded-2xl bg-slate-900/70 border border-slate-800 space-y-3";
  const button =
    "px-4 py-2 rounded-xl bg-slate-900 border border-slate-700 text-cyan-300 cursor-pointer disabled:opacity-40";
  const primary =
    "px-4 py-2 rounded-xl bg-cyan-700 text-white font-semibold cursor-pointer disabled:opacity-40";
  const list = (items) =>
    items.length
      ? items.slice(0, 30).join(", ") + (items.length > 30 ? " ..." : "")
      : "None";

  return (
    <div className="space-y-5 text-sm">
      <p className="text-slate-400">
        {autoEdit
          ? "Edit the data here, save and compare."
          : "Download the CSV, change it, upload it and compare."}{" "}
        Supabase is never changed.
      </p>
      {!(autoEdit && draft) && (
        <div className="grid md:grid-cols-2 gap-4">
          <div className={box}>
            <p className="font-semibold text-white text-base">1. Old dataset</p>
            <p className="text-slate-300">
              {isSaved
                ? "Your last saved dataset"
                : "Current employees data in Supabase"}
            </p>
            {loading && (
              <p className="text-slate-400">
                Loading rows... this can take a moment.
              </p>
            )}
            {loadError && (
              <div className="space-y-2">
                <p className="text-rose-300">
                  Could not load the data: {loadError}
                </p>
                <button onClick={() => loadBaseline(true)} className={button}>
                  Retry
                </button>
              </div>
            )}
            {baseline && (
              <>
                <p className="text-emerald-300">
                  {baseline.records.length.toLocaleString()} rows loaded
                </p>
                <div className="flex flex-wrap gap-2">
                  {autoEdit && (
                    <button
                      disabled={autoEdit && Boolean(draft)}
                      onClick={() => {
                        clearMessages();
                        startEdit(baseline);
                      }}
                      className={primary}
                    >
                      Edit
                    </button>
                  )}
                  <button
                    onClick={() => downloadCsv(baseline, `${TABLE}.csv`)}
                    className={button}
                  >
                    Download as CSV
                  </button>
                </div>
              </>
            )}
          </div>

          <div className={box}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="font-semibold text-white text-base">
                2. New dataset (modified)
              </p>
              <span
                className={`px-3 py-1 rounded-full border text-xs ${
                  working && !(autoEdit && draft)
                    ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/40"
                    : "bg-slate-500/15 text-slate-300 border-slate-500/40"
                }`}
              >
                {autoEdit && draft
                  ? "Unsaved edits"
                  : working
                    ? "Ready to compare"
                    : "Not ready"}
              </span>
            </div>
            {working ? (
              <>
                <p className="text-slate-300 break-all">
                  {source} · {working.records.length.toLocaleString()} rows
                </p>
                {summary && (
                  <div className="space-y-1.5">
                    <p className="text-amber-300">
                      {summary.cells} cells changed in {summary.changed.size}{" "}
                      rows · {summary.added.size} added ·{" "}
                      {summary.deleted.length} deleted
                    </p>
                    {summary.deleted.length > 0 && (
                      <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-rose-500/20 text-rose-300 border border-rose-500/40 text-xs font-semibold">
                        <ShieldAlert className="w-3.5 h-3.5" />
                        Primary Key Row Deletion Flagged (
                        {summary.deleted.length} row
                        {summary.deleted.length > 1 ? "s" : ""})
                      </span>
                    )}
                  </div>
                )}
                <div className="flex flex-wrap gap-2">
                  {autoEdit && (
                    <button
                      disabled={!baseline || (autoEdit && Boolean(draft))}
                      onClick={() => {
                        clearMessages();
                        startEdit(working);
                      }}
                      className={primary}
                    >
                      Edit
                    </button>
                  )}
                  <button
                    onClick={() =>
                      downloadCsv(working, `${TABLE}_modified.csv`)
                    }
                    className={button}
                  >
                    Download as CSV
                  </button>
                  <button onClick={clearNew} className={button}>
                    Clear
                  </button>
                </div>
              </>
            ) : (
              <p className="text-slate-400">
                {autoEdit
                  ? "Click Edit, change the values and save."
                  : "Download the old dataset, change it, then upload it below."}
              </p>
            )}
            <label className={autoEdit ? "hidden" : "block text-slate-400"}>
              Upload a CSV file
              <input
                ref={fileInput}
                type="file"
                accept=".csv"
                disabled={!baseline}
                onChange={upload}
                className="block mt-1 cursor-pointer text-slate-200"
              />
            </label>
          </div>
        </div>
      )}

      {autoEdit && draft && baseline && (
        <DataEditor
          pkColumns={pkColumns}
          onSaved={() => {
            setError("");
            setMessage("Changes saved. The new dataset is ready to compare.");
          }}
        />
      )}

      <div className="flex flex-wrap items-center gap-4">
        <button
          onClick={run}
          disabled={!baseline || !working || (autoEdit && Boolean(draft))}
          className="px-6 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-indigo-600 font-semibold text-white disabled:opacity-40 cursor-pointer"
        >
          3. Compare
        </button>
        {result && (
          <button
            onClick={save}
            className="px-5 py-2 rounded-xl bg-emerald-600 text-white font-semibold cursor-pointer"
          >
            4. Save as current dataset
          </button>
        )}
        <button
          onClick={() => {
            clearMessages();
            reset();
          }}
          className="underline text-cyan-300 cursor-pointer"
        >
          Reset to Supabase data
        </button>
      </div>
      {message && <p className="text-emerald-300">{message}</p>}
      {error && <p className="text-rose-300">{error}</p>}

      {result && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            {[
              [
                "Rows added",
                result.added,
                "bg-emerald-500/10 border-emerald-500/30 text-emerald-200",
                null,
              ],
              [
                "Rows deleted",
                result.deleted,
                "bg-rose-500/10 border-rose-500/30 text-rose-200",
                result.deleted.length > 0 ? "Primary Key Row Deletion" : null,
              ],
              [
                "Values changed",
                result.changed,
                "bg-amber-500/10 border-amber-500/30 text-amber-200",
                null,
              ],
            ].map(([label, items, color, flag]) => (
              <div key={label} className={`p-4 rounded-xl border ${color}`}>
                <div className="flex items-center justify-between gap-2">
                  <p>{label}</p>
                  {flag && (
                    <span className="text-[10px] font-bold uppercase px-2 py-0.5 rounded bg-rose-500/25 border border-rose-400/50 text-rose-200">
                      {flag}
                    </span>
                  )}
                </div>
                <p className="text-2xl font-bold mt-1">
                  {items.length.toLocaleString()}
                </p>
              </div>
            ))}
          </div>

          <div className={`${box} space-y-2`}>
            <p className="text-emerald-300">
              Added IDs ({key}): {list(result.added)}
            </p>
            {result.deleted.length > 0 ? (
              <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/40 space-y-2">
                <div className="flex flex-wrap items-center gap-2 text-rose-300 font-semibold">
                  <ShieldAlert className="w-4 h-4 shrink-0" />
                  <span>
                    Primary Key Row Deletions Flagged ({key}):{" "}
                    {result.deleted.length} row
                    {result.deleted.length > 1 ? "s" : ""}
                  </span>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {result.deleted.slice(0, 30).map((id) => (
                    <span
                      key={id}
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-rose-950/90 border border-rose-500/50 text-rose-200 font-mono text-xs"
                    >
                      <KeyRound className="w-3 h-3 text-rose-400" />
                      {key}={id}
                    </span>
                  ))}
                  {result.deleted.length > 30 && (
                    <span className="text-xs text-rose-300 self-center">
                      +{result.deleted.length - 30} more
                    </span>
                  )}
                </div>
              </div>
            ) : (
              <p className="text-rose-300">Deleted IDs: None</p>
            )}
            <p className="text-emerald-300">
              Columns added: {list(result.addedColumns)}
            </p>
            <p className="text-rose-300">
              Columns removed: {list(result.removedColumns)}
            </p>
          </div>

          {/* Backend Impact Analysis Section (when available) */}
          <div className={`${box} border-indigo-500/40`}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 font-semibold text-white">
                <Network className="w-4 h-4 text-indigo-400" />
                <span>Backend Impact Analysis ({TABLE})</span>
              </div>
              <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-indigo-500/15 text-indigo-300 border border-indigo-500/30">
                Read-Only Analysis
              </span>
            </div>

            {downstreamEdges.length > 0 && (
              <div className="p-3 rounded-xl bg-slate-950/80 border border-slate-800 space-y-1.5 text-xs">
                <p className="text-cyan-300 font-semibold">
                  Downstream Objects Referencing &quot;{TABLE}&quot; (Live
                  NetworkX Graph):
                </p>
                <div className="flex flex-wrap gap-2">
                  {downstreamEdges.map((edge) => (
                    <span
                      key={edge.id}
                      className="px-2.5 py-1 rounded-lg bg-slate-900 border border-slate-700 text-slate-200"
                    >
                      <strong>{edge.target}</strong>{" "}
                      <span className="text-slate-400">({edge.label})</span>
                    </span>
                  ))}
                </div>
                {result.deleted.length > 0 && (
                  <p className="text-amber-300 flex items-center gap-1.5 pt-1">
                    <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                    Deleting Primary Key rows from &quot;{TABLE}&quot; can
                    affect linked records in the downstream tables/views above.
                  </p>
                )}
              </div>
            )}

            {backendTableImpacts.length > 0 ? (
              <div className="space-y-3">
                <p className="text-xs text-slate-300">
                  Latest backend analysis results for{" "}
                  <strong className="text-white">{TABLE}</strong>:
                </p>
                {backendTableImpacts.map((chg) => (
                  <div
                    key={chg.change_id}
                    className="p-3 rounded-xl bg-slate-950/80 border border-slate-800 space-y-2 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-white">
                        {chg.object_name}{" "}
                        <span className="text-slate-400 font-normal">
                          ({chg.change_type})
                        </span>
                      </span>
                      <span className="px-2 py-0.5 rounded bg-slate-800 text-cyan-300">
                        {chg.risk_level} · {chg.evidence_state}
                      </span>
                    </div>
                    <Member2Answer change={chg} />
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-slate-400">
                No backend SQL impact analysis is loaded yet. Run{" "}
                <strong className="text-slate-200">Run Impact Analysis</strong>{" "}
                in the{" "}
                <strong className="text-slate-200">Schema Compare</strong> tab
                to display Member 2&apos;s backend impact results here.
              </p>
            )}
          </div>

          {result.changed.length > 0 && (
            <div className={`${box} overflow-x-auto`}>
              <table className="w-full text-left">
                <thead className="text-slate-400">
                  <tr>
                    <th className="py-1.5">
                      <span className="inline-flex items-center gap-1">
                        {key}
                        <span className="px-1.5 py-0.5 rounded bg-indigo-500/20 text-indigo-300 text-[10px] font-bold">
                          PK
                        </span>
                      </span>
                    </th>
                    <th>Column</th>
                    <th>Old value</th>
                    <th>New value</th>
                  </tr>
                </thead>
                <tbody>
                  {result.changed.slice(0, 100).map((r, i) => (
                    <tr key={i} className="border-t border-slate-800">
                      {r.map((v, j) => (
                        <td key={j} className="py-1.5">
                          {v}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
              {result.changed.length > 100 && (
                <p className="text-slate-400">Showing the first 100 changes.</p>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
