// One working copy shared by Compare Datasets and Data Explorer.
// It lives in the browser only. Nothing here writes to Supabase.
import { useSyncExternalStore } from "react";
import { errorText, loadTable, parseCsv } from "./datasetUtils";

const STORE = "currentDataset";
export const TABLE = "employees";

// Browser storage can be blocked or full, so every access is guarded
function readSaved() {
  try {
    const text = localStorage.getItem(STORE);
    if (!text) return null;
    return text.startsWith("{") ? JSON.parse(text) : parseCsv(text);
  } catch {
    return null;
  }
}

const saved = readSaved();
let state = {
  baseline: saved, isSaved: Boolean(saved), loading: false, loadError: "",
  working: null, source: "", draft: null,
};
const listeners = new Set();
const subscribe = (listener) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

export function setStore(patch) {
  state = { ...state, ...patch };
  listeners.forEach((listener) => listener());
}

export const useDataset = () => useSyncExternalStore(subscribe, () => state);

export async function loadBaseline(force = false) {
  if (state.loading || (state.baseline && !force)) return;
  setStore({ loading: true, loadError: "", ...(force ? { baseline: null } : {}) });
  try {
    setStore({ baseline: await loadTable(TABLE), loading: false });
  } catch (err) {
    setStore({ loadError: errorText(err), loading: false });
  }
}

export function saveAsCurrent() {
  const data = state.working;
  let isSaved = true;
  try {
    localStorage.setItem(STORE, JSON.stringify(data));
  } catch {
    isSaved = false;
    try { localStorage.removeItem(STORE); } catch { /* storage is blocked */ }
  }
  setStore({ baseline: data, isSaved });
  return isSaved;
}

export function reset() {
  try { localStorage.removeItem(STORE); } catch { /* storage is blocked */ }
  setStore({ isSaved: false, working: null, source: "", draft: null });
  return loadBaseline(true);
}

// The draft is kept here so that switching tabs does not lose unsaved edits
export function startEdit(data) {
  const known = new Set(state.baseline.records.map((r) => r.id));
  setStore({
    draft: {
      columns: data.columns,
      rows: data.records.map((r, i) => ({ uid: i, values: r, deleted: false, locked: known.has(r.id) })),
    },
  });
}
