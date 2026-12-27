import { useEffect, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { ReactFlow, Background, Controls, MiniMap } from "@xyflow/react";
import {
  ShieldCheck,
  Database,
  Table2,
  GitCompare,
  Network,
  RefreshCw,
  ChevronLeft,
  ChevronRight,
  AlertTriangle,
  CheckCircle2,
  XCircle,
  Clock,
  Sparkles,
  Play,
} from "lucide-react";
import {
  testConnection,
  fetchTableRecords,
  fetchLiveSchema,
  fetchLiveDependencies,
  compareLiveWithSql,
} from "./services/api";
import Member2Answer from "./Member2Answer";

import CompareDatasets from "./CompareDatasets";
import ModifiedExplorer from "./ModifiedExplorer";
import { layoutGraph } from "./graphLayout";

const DEFAULT_PROPOSED_SQL = `CREATE TABLE departments (
    dept_id INT PRIMARY KEY,
    dept_name VARCHAR(150) UNIQUE NOT NULL,
    location VARCHAR(100) DEFAULT 'Chennai'
);

CREATE TABLE employees (
    id INT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    department_id INT REFERENCES departments(dept_id),
    department VARCHAR(80),
    email VARCHAR(120)
);

CREATE TABLE projects (
    project_id INT PRIMARY KEY,
    project_name VARCHAR(120) NOT NULL,
    dept_id INT REFERENCES departments(dept_id),
    lead_employee_id INT REFERENCES employees(id),
    budget DECIMAL(12, 2) DEFAULT 0.00
);

CREATE TABLE assignments (
    assignment_id INT PRIMARY KEY,
    employee_id INT NOT NULL REFERENCES employees(id),
    project_id INT NOT NULL REFERENCES projects(project_id),
    role VARCHAR(60) NOT NULL,
    hours_allocated INT NOT NULL CHECK (hours_allocated > 0)
);`;

const FLAG_STYLES = {
  GREEN: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
  RED: "bg-rose-500/15 text-rose-300 border-rose-500/40",
  YELLOW: "bg-amber-500/15 text-amber-300 border-amber-500/40",
  GREY: "bg-slate-500/15 text-slate-300 border-slate-500/40",
};

const RISK_STYLES = {
  CRITICAL: "bg-rose-600/25 text-rose-300 border-rose-500/50",
  HIGH: "bg-orange-500/20 text-orange-300 border-orange-500/40",
  MEDIUM: "bg-amber-500/20 text-amber-300 border-amber-500/40",
  LOW: "bg-emerald-500/20 text-emerald-300 border-emerald-500/40",
  UNKNOWN: "bg-slate-500/20 text-slate-300 border-slate-500/40",
};

export default function App() {
  const [activeTab, setActiveTab] = useState("dashboard");
  const [connInfo, setConnInfo] = useState(null);
  const [liveSchema, setLiveSchema] = useState(null);
  const [depGraph, setDepGraph] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  // Data Viewer state
  const [selectedTable, setSelectedTable] = useState("employees");
  const [tableData, setTableData] = useState(null);
  const [page, setPage] = useState(0);
  const pageSize = 20;

  // Comparison state
  const [proposedSql, setProposedSql] = useState(DEFAULT_PROPOSED_SQL);
  const [comparison, setComparison] = useState(null);
  const [comparing, setComparing] = useState(false);
  const [decisions, setDecisions] = useState({});
  const [expandedChange, setExpandedChange] = useState(null);
  const [dataSource, setDataSource] = useState("original");
  const [tableError, setTableError] = useState("");

  const loadOverview = async () => {
    setLoading(true);
    setError("");
    try {
      const [conn, schema, deps] = await Promise.all([
        testConnection(),
        fetchLiveSchema(),
        fetchLiveDependencies(),
      ]);
      setConnInfo(conn);
      setLiveSchema(schema);
      setDepGraph(deps);
    } catch (err) {
      setError(
        err?.response?.data?.detail ||
          err.message ||
          "Backend connection failed",
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadOverview();
  }, []);

  useEffect(() => {
    if (activeTab !== "data") return;
    let ignore = false; // a slow earlier reply must not replace a newer one
    fetchTableRecords(selectedTable, pageSize, page * pageSize)
      .then((data) => {
        if (ignore) return;
        setTableData(data);
        setTableError("");
      })
      .catch((err) => {
        if (!ignore) setTableError(err?.response?.data?.detail || err.message);
      });
    return () => {
      ignore = true;
    };
  }, [activeTab, selectedTable, page]);

  const handleCompare = async () => {
    setComparing(true);
    setError("");
    try {
      const result = await compareLiveWithSql(proposedSql);
      setComparison(result);
      const initialDecisions = {};
      result.changes.forEach((c) => {
        initialDecisions[c.change_id] = c.user_decision || "PENDING";
      });
      setDecisions(initialDecisions);
    } catch (err) {
      setError(err?.response?.data?.detail || err.message);
    } finally {
      setComparing(false);
    }
  };

  const tabs = [ 
    { id: "datasets", label: "Compare Datasets", icon: GitCompare }, { id: "edit", label: "Edit & Compare", icon: Table2 }, { id: "dashboard", label: "Dashboard", icon: Database },
    { id: "data", label: "Data Explorer", icon: Table2 },
    { id: "compare", label: "Schema Compare", icon: GitCompare },
    { id: "graph", label: "Dependency Graph", icon: Network },
  ];

  const tableList = liveSchema
    ? Object.keys(liveSchema.tables)
    : ["departments", "employees", "projects"];

  return (
    <div className="min-h-screen bg-[#070b14] text-slate-100 relative overflow-hidden">
      {/* Animated ambient background glow */}
      <div className="pointer-events-none fixed inset-0 overflow-hidden">
        <motion.div
          animate={{ x: [0, 40, 0], y: [0, -30, 0] }}
          transition={{ duration: 14, repeat: Infinity, ease: "easeInOut" }}
          className="absolute -top-32 -left-32 w-96 h-96 rounded-full bg-cyan-500/10 blur-3xl"
        />
        <motion.div
          animate={{ x: [0, -40, 0], y: [0, 30, 0] }}
          transition={{ duration: 18, repeat: Infinity, ease: "easeInOut" }}
          className="absolute bottom-0 right-0 w-[28rem] h-[28rem] rounded-full bg-indigo-500/10 blur-3xl"
        />
      </div>

      {/* Top Navigation Bar */}
      <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-[#070b14]/80 backdrop-blur-xl">
        <div className="max-w-7xl mx-auto px-6 py-4 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <motion.div
              whileHover={{ rotate: 10, scale: 1.08 }}
              className="p-2.5 rounded-xl bg-gradient-to-br from-cyan-500 to-indigo-600 shadow-lg shadow-cyan-500/20"
            >
              <ShieldCheck className="w-6 h-6 text-white" />
            </motion.div>
            <div>
              <h1 className="text-xl font-bold tracking-tight bg-gradient-to-r from-cyan-300 via-sky-200 to-indigo-300 bg-clip-text text-transparent">
                SchemaGuard
              </h1>
              <p className="text-xs text-slate-400">
                Data-Aware Database Migration Impact &amp; Risk Analyzer
              </p>
            </div>
          </div>

          <nav className="flex flex-wrap items-center gap-1.5 bg-slate-900/90 p-1.5 rounded-2xl border border-slate-800">
            {tabs.map((tab) => {
              const Icon = tab.icon;
              const isActive = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={`relative px-4 py-2 rounded-xl text-sm font-medium flex items-center gap-2 transition-colors cursor-pointer ${
                    isActive
                      ? "text-white"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {isActive && (
                    <motion.div
                      layoutId="activeTabPill"
                      transition={{
                        type: "spring",
                        stiffness: 380,
                        damping: 30,
                      }}
                      className="absolute inset-0 bg-gradient-to-r from-cyan-600/80 to-indigo-600/80 rounded-xl shadow-md"
                    />
                  )}
                  <Icon className="w-4 h-4 relative z-10" />
                  <span className="relative z-10">{tab.label}</span>
                </button>
              );
            })}
          </nav>

          <button
            onClick={loadOverview}
            className="flex items-center gap-2 px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700 text-xs font-medium text-slate-200 transition cursor-pointer"
          >
            <RefreshCw
              className={`w-3.5 h-3.5 ${loading ? "animate-spin text-cyan-400" : ""}`}
            />
            Sync Live DB
          </button>
        </div>
      </header>

      {/* Main Content */}
      <main className="max-w-7xl mx-auto px-6 py-8 relative z-10">
        {error && (
          <motion.div
            initial={{ opacity: 0, y: -10 }}
            animate={{ opacity: 1, y: 0 }}
            className="mb-6 p-4 rounded-xl bg-rose-500/15 border border-rose-500/40 text-rose-200 text-sm flex items-center gap-3"
          >
            <AlertTriangle className="w-5 h-5 shrink-0 text-rose-400" />
            <span>{error}</span>
          </motion.div>
        )}

        <AnimatePresence mode="wait">
          {/* TAB 1: DASHBOARD */}
          {activeTab === "dashboard" && (
            <motion.div
              key="dashboard"
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -12 }}
              transition={{ duration: 0.25 }}
              className="space-y-6"
            >
              {/* KPI Row */}
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                {[
                  {
                    label: "Supabase Connection",
                    value:
                      connInfo?.status === "connected"
                        ? "LIVE (HTTP 200)"
                        : loading ? "Connecting..." : "Unavailable",
                    sub: connInfo?.postgresql_readonly?.read_only_enforced
                      ? "Read-Only Enforced"
                      : loading ? "Checking..." : "Not confirmed",
                    accent:
                      "from-emerald-500/20 to-teal-500/5 border-emerald-500/30",
                  },
                  {
                    label: "Base Tables",
                    value: liveSchema
                      ? Object.keys(liveSchema.tables).length
                      : "—",
                    sub: `${liveSchema ? Object.keys(liveSchema.views).length : 0} SQL Views Detected`,
                    accent: "from-cyan-500/20 to-sky-500/5 border-cyan-500/30",
                  },
                  {
                    label: "Dependency Links",
                    value: depGraph ? depGraph.edge_count : "—",
                    sub: `${depGraph ? depGraph.node_count : 0} Graph Nodes (NetworkX)`,
                    accent:
                      "from-indigo-500/20 to-purple-500/5 border-indigo-500/30",
                  },
                  {
                    label: "Employees Dataset",
                    value:
                      connInfo?.supabase_rest?.total_rows?.toLocaleString() ||
                      "—",
                    sub: "Paginated REST API Ready",
                    accent:
                      "from-amber-500/20 to-orange-500/5 border-amber-500/30",
                  },
                ].map((card, i) => (
                  <motion.div
                    key={card.label}
                    initial={{ opacity: 0, y: 20 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: i * 0.07 }}
                    whileHover={{ y: -4, scale: 1.01 }}
                    className={`p-5 rounded-2xl bg-gradient-to-br ${card.accent} border backdrop-blur-md`}
                  >
                    <p className="text-xs uppercase tracking-wider text-slate-400">
                      {card.label}
                    </p>
                    <p className="text-2xl font-bold mt-2 text-white">
                      {card.value}
                    </p>
                    <p className="text-xs text-slate-300/80 mt-1">{card.sub}</p>
                  </motion.div>
                ))}
              </div>

              {/* Schema Table Inventory */}
              <div className="p-6 rounded-2xl bg-slate-900/70 border border-slate-800 backdrop-blur-md">
                <div className="flex items-center justify-between mb-4">
                  <h2 className="text-lg font-semibold flex items-center gap-2">
                    <Sparkles className="w-5 h-5 text-cyan-400" />
                    Live PostgreSQL Schema Inventory
                  </h2>
                  <span className="text-xs px-3 py-1 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                    Protected Source Snapshot
                  </span>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                  {liveSchema &&
                    Object.entries(liveSchema.tables).map(
                      ([tname, tinfo], idx) => (
                        <motion.div
                          key={tname}
                          initial={{ opacity: 0, scale: 0.96 }}
                          animate={{ opacity: 1, scale: 1 }}
                          transition={{ delay: idx * 0.05 }}
                          className="p-4 rounded-xl bg-slate-950/70 border border-slate-800 hover:border-cyan-500/40 transition"
                        >
                          <div className="flex items-center justify-between mb-2">
                            <span className="font-semibold text-cyan-300">
                              {tname}
                            </span>
                            <span className="text-xs text-slate-400">
                              {Object.keys(tinfo.columns).length} cols
                            </span>
                          </div>
                          <div className="space-y-1 text-xs text-slate-400">
                            {Object.entries(tinfo.columns).map(
                              ([cname, cinfo]) => (
                                <div
                                  key={cname}
                                  className="flex justify-between"
                                >
                                  <span className="text-slate-200">
                                    {cname}{" "}
                                    {cinfo.primary_key && (
                                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-indigo-500/20 text-indigo-300 ml-1">
                                        PK
                                      </span>
                                    )}
                                  </span>
                                  <span className="font-mono text-slate-400">
                                    {cinfo.type}
                                  </span>
                                </div>
                              ),
                            )}
                          </div>
                        </motion.div>
                      ),
                    )}
                </div>
              </div>
            </motion.div>
          )}

          {/* TAB 2: PAGINATED DATA EXPLORER */}
          {activeTab === "data" && (
            <motion.div
              key="data"
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -12 }}
              className="space-y-5"
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap gap-2">
                  {tableList.map((tname) => (
                    <button
                      key={tname}
                      onClick={() => {
                        if (tname === selectedTable) return;
                        setTableData(null);
                        setTableError("");
                        setSelectedTable(tname);
                        setPage(0);
                      }}
                      className={`px-4 py-2 rounded-xl text-sm font-medium transition cursor-pointer ${
                        selectedTable === tname
                          ? "bg-cyan-600 text-white shadow-lg shadow-cyan-500/20"
                          : "bg-slate-900 text-slate-300 border border-slate-800 hover:border-slate-600"
                      }`}
                    >
                      {tname}
                    </button>
                  ))}
                </div>
                {dataSource === "original" && tableData && (
                  <div className="flex items-center gap-3 text-sm text-slate-300">
                    <span>
                      Showing{" "}
                      <strong className="text-white">
                        {page * pageSize + 1}–
                        {Math.min((page + 1) * pageSize, tableData.total_rows)}
                      </strong>{" "}
                      of{" "}
                      <strong className="text-cyan-300">
                        {tableData.total_rows.toLocaleString()}
                      </strong>{" "}
                      rows
                    </span>
                    <button
                      disabled={page === 0}
                      onClick={() => setPage((p) => Math.max(0, p - 1))}
                      className="p-2 rounded-lg bg-slate-900 border border-slate-700 disabled:opacity-40 cursor-pointer"
                    >
                      <ChevronLeft className="w-4 h-4" />
                    </button>
                    <button
                      disabled={(page + 1) * pageSize >= tableData.total_rows}
                      onClick={() => setPage((p) => p + 1)}
                      className="p-2 rounded-lg bg-slate-900 border border-slate-700 disabled:opacity-40 cursor-pointer"
                    >
                      <ChevronRight className="w-4 h-4" />
                    </button>
                  </div>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-2 text-sm">
                {[["original", "Original Supabase Data"], ["modified", "Modified Dataset"]].map(([id, label]) => (
                  <button
                    key={id}
                    onClick={() => setDataSource(id)}
                    className={`px-4 py-2 rounded-xl border cursor-pointer ${dataSource === id ? "bg-indigo-600 border-indigo-400 text-white" : "bg-slate-900 border-slate-800 text-slate-300"}`}
                  >
                    {label}
                  </button>
                ))}
                <span className="text-slate-400">
                  Viewing: {selectedTable} · {dataSource === "original" ? "live Supabase data" : "your working copy"}
                </span>
              </div>

              {dataSource === "modified" ? (
                <ModifiedExplorer key={selectedTable} table={selectedTable} onEdit={() => setActiveTab("datasets")} />
              ) : (
              <div className="rounded-2xl bg-slate-900/70 border border-slate-800 overflow-x-auto">
                {tableData?.records?.length > 0 ? (
                  <table className="w-full text-left text-sm whitespace-nowrap">
                    <thead className="bg-slate-950/90 text-xs uppercase text-slate-400 border-b border-slate-800">
                      <tr>
                        {Object.keys(tableData.records[0]).map((col) => (
                          <th key={col} className="px-4 py-3 font-semibold">
                            {col}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {tableData.records.map((row, idx) => (
                        <motion.tr
                          key={idx}
                          initial={{ opacity: 0 }}
                          animate={{ opacity: 1 }}
                          transition={{ delay: idx * 0.015 }}
                          className="hover:bg-slate-800/40 transition"
                        >
                          {Object.values(row).map((val, cIdx) => (
                            <td
                              key={cIdx}
                              className="px-4 py-2.5 text-slate-200 font-mono text-xs"
                            >
                              {val === null ? (
                                <span className="text-rose-400 italic">
                                  NULL
                                </span>
                              ) : (
                                String(val)
                              )}
                            </td>
                          ))}
                        </motion.tr>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <div className="p-10 text-center text-slate-400">
                    {tableError ? (
                      <span className="text-rose-300">Could not load {selectedTable}: {tableError}</span>
                    ) : tableData ? (
                      "This table has no rows."
                    ) : (
                      "Loading table records..."
                    )}
                  </div>
                )}
              </div>
              )}
            </motion.div>
          )}

          {/* TAB 3: SCHEMA COMPARISON STUDIO */}
          {activeTab === "compare" && (
            <motion.div
              key="compare"
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -12 }}
              className="space-y-6"
            >
              <div className="p-6 rounded-2xl bg-slate-900/70 border border-slate-800 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h2 className="text-lg font-semibold text-white">
                      Proposed Migration SQL
                    </h2>
                    <p className="text-xs text-slate-400">
                      Edit the proposed PostgreSQL schema below and compare
                      against your live Supabase database.
                    </p>
                  </div>
                  <motion.button
                    whileHover={{ scale: 1.03 }}
                    whileTap={{ scale: 0.97 }}
                    onClick={handleCompare}
                    disabled={comparing}
                    className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-indigo-600 text-white font-semibold text-sm shadow-lg shadow-cyan-500/25 cursor-pointer"
                  >
                    <Play className="w-4 h-4" />
                    {comparing ? "Analyzing..." : "Run Impact Analysis"}
                  </motion.button>
                </div>

                <textarea
                  value={proposedSql}
                  onChange={(e) => setProposedSql(e.target.value)}
                  rows={10}
                  className="w-full p-4 rounded-xl bg-slate-950 border border-slate-800 focus:border-cyan-500 focus:outline-none font-mono text-xs text-cyan-200"
                />
              </div>

              {comparison && (
                <motion.div
                  initial={{ opacity: 0, y: 14 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="space-y-4"
                >
                  {/* Summary Pills */}
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    <div className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/30">
                      <p className="text-xs text-emerald-300">ADDED (GREEN)</p>
                      <p className="text-2xl font-bold text-emerald-200">
                        {comparison.summary.added}
                      </p>
                    </div>
                    <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/30">
                      <p className="text-xs text-rose-300">DELETED (RED)</p>
                      <p className="text-2xl font-bold text-rose-200">
                        {comparison.summary.deleted}
                      </p>
                    </div>
                    <div className="p-4 rounded-xl bg-amber-500/10 border border-amber-500/30">
                      <p className="text-xs text-amber-300">
                        MODIFIED (YELLOW)
                      </p>
                      <p className="text-2xl font-bold text-amber-200">
                        {comparison.summary.modified}
                      </p>
                    </div>
                    <div className="p-4 rounded-xl bg-rose-900/20 border border-rose-500/40">
                      <p className="text-xs text-rose-300">CRITICAL RISKS</p>
                      <p className="text-2xl font-bold text-rose-200">
                        {comparison.summary.risk_breakdown.CRITICAL}
                      </p>
                    </div>
                  </div>

                  {/* Flagged Change Cards */}
                  <div className="space-y-3">
                    {comparison.changes.map((chg, idx) => {
                      const isExpanded = expandedChange === chg.change_id;
                      const currentDecision =
                        decisions[chg.change_id] || "PENDING";
                      return (
                        <motion.div
                          key={chg.change_id}
                          initial={{ opacity: 0, x: -12 }}
                          animate={{ opacity: 1, x: 0 }}
                          transition={{ delay: idx * 0.04 }}
                          className={`p-5 rounded-2xl bg-slate-900/80 border border-slate-800 border-l-4 hover:border-slate-700 transition ${chg.risk_level === "CRITICAL" ? "border-l-rose-500" : chg.flag_color === "GREEN" ? "border-l-emerald-500" : chg.flag_color === "RED" ? "border-l-rose-400" : "border-l-amber-400"}`}
                        >
                          <div
                            onClick={() =>
                              setExpandedChange(
                                isExpanded ? null : chg.change_id,
                              )
                            }
                            className="flex flex-wrap items-center justify-between gap-3 cursor-pointer"
                          >
                            <div className="flex items-center gap-3">
                              <span
                                className={`text-xs font-bold px-2.5 py-1 rounded-lg border ${
                                  FLAG_STYLES[chg.flag_color]
                                }`}
                              >
                                {chg.change_type}
                              </span>
                              <div>
                                <p className="font-semibold text-white text-sm break-all">
                                  {chg.object_name}{" "}
                                  <span className="text-xs font-normal text-slate-400">
                                    ({chg.object_type})
                                  </span>
                                </p>
                                <p className="text-xs text-slate-400">
                                  {chg.evidence}
                                </p>
                              </div>
                            </div>

                            <div className="flex items-center gap-2">
                              <span
                                className={`text-xs font-semibold px-2.5 py-1 rounded-lg border ${
                                  RISK_STYLES[chg.risk_level]
                                }`}
                              >
                                {chg.risk_level}
                              </span>
                              <span className="text-[11px] px-2 py-1 rounded bg-slate-800 text-cyan-300">
                                {chg.evidence_state}
                              </span>
                            </div>
                          </div>

                          <AnimatePresence>
                            {isExpanded && (
                              <motion.div
                                initial={{ height: 0, opacity: 0 }}
                                animate={{ height: "auto", opacity: 1 }}
                                exit={{ height: 0, opacity: 0 }}
                                className="overflow-hidden mt-4 pt-4 border-t border-slate-800 space-y-3 text-xs"
                              >
                                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                                  <div className="p-3 rounded-xl bg-slate-950 border border-slate-800">
                                    <p className="text-slate-400 mb-1">
                                      Impact
                                    </p>
                                    <p className="text-slate-200">
                                      {chg.impact}
                                    </p>
                                  </div>
                                  <div className="p-3 rounded-xl bg-slate-950 border border-slate-800">
                                    <p className="text-slate-400 mb-1">
                                      Recommendation
                                    </p>
                                    <p className="text-cyan-200">
                                      {chg.recommendation}
                                    </p>
                                  </div>
                                </div>

                                <Member2Answer change={chg} />
{chg.dependencies && (
                                  <div className="p-3 rounded-xl bg-indigo-500/10 border border-indigo-500/30">
                                    <span className="text-indigo-300 font-semibold">
                                      NetworkX Impact (
                                      {chg.dependencies.total_affected_objects}{" "}
                                      downstream):
                                    </span>{" "}
                                    Direct: [
                                    {chg.dependencies.direct_dependents.join(
                                      ", ",
                                    ) || "None"}
                                    ] • Indirect: [
                                    {chg.dependencies.indirect_dependents.join(
                                      ", ",
                                    ) || "None"}
                                    ]
                                  </div>
                                )}

                                {/* Selective Decision Controls */}
                                <div className="flex items-center gap-2 pt-1">
                                  <span className="text-slate-400 mr-2">
                                    Decision:
                                  </span>
                                  {[
                                    {
                                      id: "COMMIT",
                                      label: "Commit",
                                      icon: CheckCircle2,
                                      color: "bg-emerald-600",
                                    },
                                    {
                                      id: "REJECT",
                                      label: "Reject",
                                      icon: XCircle,
                                      color: "bg-rose-600",
                                    },
                                    {
                                      id: "PENDING",
                                      label: "Pending",
                                      icon: Clock,
                                      color: "bg-slate-700",
                                    },
                                  ].map((btn) => {
                                    const BtnIcon = btn.icon;
                                    const active = currentDecision === btn.id;
                                    return (
                                      <button
                                        key={btn.id}
                                        onClick={() =>
                                          setDecisions((prev) => ({
                                            ...prev,
                                            [chg.change_id]: btn.id,
                                          }))
                                        }
                                        className={`px-3 py-1.5 rounded-lg flex items-center gap-1.5 font-medium transition cursor-pointer ${
                                          active
                                            ? `${btn.color} text-white`
                                            : "bg-slate-800 text-slate-400 hover:text-white"
                                        }`}
                                      >
                                        <BtnIcon className="w-3.5 h-3.5" />
                                        {btn.label}
                                      </button>
                                    );
                                  })}
                                </div>
                              </motion.div>
                            )}
                          </AnimatePresence>
                        </motion.div>
                      );
                    })}
                  </div>
                </motion.div>
              )}
            </motion.div>
          )}

          {/* TAB 4: INTERACTIVE REACT FLOW DEPENDENCY GRAPH */}
          {activeTab === "graph" && (
            <motion.div
              key="graph"
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -12 }}
              className="space-y-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-lg font-semibold text-white">
                    Live NetworkX Dependency Graph (React Flow)
                  </h2>
                  <p className="text-xs text-slate-400">
                    Drag nodes, zoom in/out, and inspect Foreign Key &amp; View
                    impact chains. <span className="text-sky-300">Blue solid lines are foreign keys.</span>{" "}
                    <span className="text-purple-300">Purple moving lines are view dependencies.</span>
                  </p>
                </div>
                {depGraph && (
                  <span className="text-xs px-3 py-1.5 rounded-xl bg-indigo-500/15 text-indigo-300 border border-indigo-500/30">
                    {depGraph.node_count} Nodes • {depGraph.edge_count}{" "}
                    Dependencies •{" "}
                    {depGraph.has_cycles ? "Cycles Detected" : "Acyclic (DAG)"}
                  </span>
                )}
              </div>

              <div className="h-[70vh] min-h-[520px] rounded-2xl bg-slate-950 border border-slate-800 overflow-hidden shadow-2xl">
                {depGraph?.react_flow ? (
                  <ReactFlow
                    key={depGraph.edge_count}
                    defaultNodes={layoutGraph(depGraph.react_flow).nodes}
                    defaultEdges={layoutGraph(depGraph.react_flow).edges}
                    fitView
                    fitViewOptions={{ padding: 0.25 }}
                    minZoom={0.2}
                  >
                    <Background color="#1e293b" gap={20} />
                    <Controls />
                    <MiniMap
                      nodeColor="#38bdf8"
                      maskColor="rgba(7, 11, 20, 0.8)"
                      style={{ background: "#0f172a" }}
                    />
                  </ReactFlow>
                ) : (
                  <div className="h-full flex items-center justify-center text-slate-400">
                    Loading live dependency graph...
                  </div>
                )}
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      {activeTab === "datasets" && <CompareDatasets key="datasets" />}
      {activeTab === "edit" && <CompareDatasets key="edit" autoEdit />}
</main>
    </div>
  );
}
