import { useEffect, useMemo, useState } from "react";
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  useNodesState,
  useEdgesState,
} from "@xyflow/react";
import { ArrowRight, Database, Eye, Info, KeyRound, X } from "lucide-react";
import { layoutGraph } from "./graphLayout";

function computeIndirectDependents(startId, edges) {
  const direct = new Set(
    edges.filter((e) => e.source === startId).map((e) => e.target),
  );
  const visited = new Set([startId, ...direct]);
  const queue = [...direct];
  const indirect = [];

  while (queue.length > 0) {
    const current = queue.shift();
    for (const e of edges) {
      if (e.source === current && !visited.has(e.target)) {
        visited.add(e.target);
        indirect.push(e.target);
        queue.push(e.target);
      }
    }
  }
  return indirect;
}

export default function DependencyGraph({
  depGraph,
  liveSchema,
  theme = "light",
}) {
  const [selectedNodeId, setSelectedNodeId] = useState(null);
  const isLight = theme === "light";

  const viewNames = useMemo(
    () => new Set(Object.keys(liveSchema?.views || {})),
    [liveSchema],
  );

  const baseGraph = useMemo(() => {
    if (!depGraph?.react_flow) return { nodes: [], edges: [] };
    const laidOut = layoutGraph(depGraph.react_flow, viewNames, theme);
    const labeledNodes = laidOut.nodes.map((n) => {
      const isView = n.data.objectType === "view";
      return {
        ...n,
        data: {
          ...n.data,
          label: (
            <div className="flex flex-col items-start gap-1 text-left">
              <span
                className={`inline-flex items-center gap-1 text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-md ${
                  isView
                    ? "bg-purple-500/20 text-purple-300 border border-purple-400/40"
                    : "bg-sky-500/20 text-sky-300 border border-sky-400/40"
                }`}
              >
                {isView ? (
                  <Eye className="w-3 h-3" />
                ) : (
                  <Database className="w-3 h-3" />
                )}
                {isView ? "SQL View" : "Base Table"}
              </span>
              <span className="font-semibold text-sm text-white break-all">
                {n.data.rawName}
              </span>
            </div>
          ),
        },
      };
    });
    return { nodes: labeledNodes, edges: laidOut.edges };
  }, [depGraph, viewNames, theme]);

  const [nodes, setNodes, onNodesChange] = useNodesState(baseGraph.nodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState(baseGraph.edges);

  useEffect(() => {
    setNodes(baseGraph.nodes);
    setEdges(baseGraph.edges);
    setSelectedNodeId(null);
  }, [baseGraph, setNodes, setEdges]);

  // Highlight connected edges when a node is selected
  const displayedEdges = useMemo(() => {
    if (!selectedNodeId) return edges;
    return edges.map((e) => {
      const isConnected =
        e.source === selectedNodeId || e.target === selectedNodeId;
      return {
        ...e,
        style: {
          ...e.style,
          strokeWidth: isConnected ? 3 : 1.5,
          opacity: isConnected ? 1 : 0.22,
        },
        labelStyle: {
          ...e.labelStyle,
          opacity: isConnected ? 1 : 0.25,
        },
      };
    });
  }, [edges, selectedNodeId]);

  const selectedNode = useMemo(
    () => nodes.find((n) => n.id === selectedNodeId) || null,
    [nodes, selectedNodeId],
  );

  const selectedDetails = useMemo(() => {
    if (!selectedNode) return null;
    const rawName = selectedNode.data.rawName;
    const incoming = baseGraph.edges.filter(
      (e) => e.target === selectedNode.id,
    );
    const outgoing = baseGraph.edges.filter(
      (e) => e.source === selectedNode.id,
    );
    const indirect = computeIndirectDependents(
      selectedNode.id,
      baseGraph.edges,
    );
    const tableSchema = liveSchema?.tables?.[rawName] || null;
    return {
      rawName,
      objectType: selectedNode.data.objectType,
      incoming,
      outgoing,
      indirect,
      tableSchema,
    };
  }, [selectedNode, baseGraph.edges, liveSchema]);

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold text-white">
            Live NetworkX Dependency Graph (React Flow)
          </h2>
          <p className="text-xs text-slate-400">
            Follow arrows from parent tables (left) to dependent tables and
            views (right). Click any box to inspect its dependencies.
          </p>
        </div>
        {depGraph && (
          <span className="text-xs px-3 py-1.5 rounded-xl bg-indigo-500/15 text-indigo-300 border border-indigo-500/30">
            {depGraph.node_count} Nodes • {depGraph.edge_count} Dependencies •{" "}
            {depGraph.has_cycles ? "Cycles Detected" : "Acyclic (DAG)"}
          </span>
        )}
      </div>

      {/* Beginner-Friendly Legend */}
      <div className="p-3.5 rounded-2xl bg-slate-900/80 border border-slate-800 flex flex-wrap items-center gap-4 text-xs">
        <span className="font-semibold text-slate-300 uppercase tracking-wider text-[11px]">
          Legend:
        </span>
        <div className="flex items-center gap-2">
          <span
            className="w-3.5 h-3.5 rounded inline-block"
            style={{
              backgroundColor: isLight ? "#ffffff" : "#0b1629",
              border: `2px solid ${isLight ? "#0284c7" : "#0ea5e9"}`,
            }}
          />
          <span className="text-slate-200">Base Table</span>
        </div>
        <div className="flex items-center gap-2">
          <span
            className="w-3.5 h-3.5 rounded inline-block"
            style={{
              backgroundColor: isLight ? "#faf5ff" : "#1e1033",
              border: `2px solid ${isLight ? "#9333ea" : "#a855f7"}`,
            }}
          />
          <span className="text-slate-200">SQL View</span>
        </div>
        <div className="flex items-center gap-2">
          <span className="inline-flex items-center text-sky-400 font-bold">
            ───
            <ArrowRight className="w-3.5 h-3.5 -ml-1" />
          </span>
          <span className="text-slate-200">
            Foreign Key (Parent PK → Child Table)
          </span>
        </div>
        <div className="flex items-center gap-2">
          <span className="inline-flex items-center text-purple-400 font-bold">
            - -
            <ArrowRight className="w-3.5 h-3.5 -ml-1" />
          </span>
          <span className="text-slate-200">
            View Dependency (Source Table → View)
          </span>
        </div>
      </div>

      {/* Graph Canvas + Optional Node Inspector */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div
          className={`${
            selectedDetails ? "lg:col-span-2" : "lg:col-span-3"
          } h-[70vh] min-h-[520px] rounded-2xl bg-slate-950 border border-slate-800 overflow-hidden shadow-2xl`}
        >
          {depGraph?.react_flow ? (
            <ReactFlow
              nodes={nodes}
              edges={displayedEdges}
              onNodesChange={onNodesChange}
              onEdgesChange={onEdgesChange}
              onNodeClick={(_, node) => setSelectedNodeId(node.id)}
              onPaneClick={() => setSelectedNodeId(null)}
              fitView
              fitViewOptions={{ padding: 0.2 }}
              minZoom={0.2}
              maxZoom={2}
            >
              <Background color={isLight ? "#cbd5e1" : "#1e293b"} gap={20} />
              <Controls showZoom showFitView showInteractive />
              <MiniMap
                nodeColor={(n) =>
                  n.data?.objectType === "view" ? "#9333ea" : "#0284c7"
                }
                maskColor={
                  isLight ? "rgba(241, 245, 249, 0.78)" : "rgba(7, 11, 20, 0.8)"
                }
                style={{ background: isLight ? "#ffffff" : "#0f172a" }}
              />
            </ReactFlow>
          ) : (
            <div className="h-full flex items-center justify-center text-slate-400">
              Loading live dependency graph...
            </div>
          )}
        </div>

        {/* Selected Node Details Panel */}
        {selectedDetails && (
          <div className="p-5 rounded-2xl bg-slate-900/90 border border-cyan-500/40 space-y-4 text-xs h-fit">
            <div className="flex items-start justify-between gap-2">
              <div className="space-y-1">
                <span
                  className={`inline-flex items-center gap-1 text-[10px] font-bold uppercase px-2 py-0.5 rounded-md ${
                    selectedDetails.objectType === "view"
                      ? "bg-purple-500/20 text-purple-300 border border-purple-500/40"
                      : "bg-sky-500/20 text-sky-300 border border-sky-500/40"
                  }`}
                >
                  {selectedDetails.objectType === "view" ? (
                    <Eye className="w-3 h-3" />
                  ) : (
                    <Database className="w-3 h-3" />
                  )}
                  {selectedDetails.objectType === "view"
                    ? "SQL View"
                    : "Base Table"}
                </span>
                <h3 className="text-base font-bold text-white break-all">
                  {selectedDetails.rawName}
                </h3>
              </div>
              <button
                onClick={() => setSelectedNodeId(null)}
                aria-label="Close dependency details"
                className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Incoming Dependencies (Parents) */}
            <div className="space-y-1.5">
              <p className="font-semibold text-cyan-300">
                Depends On ({selectedDetails.incoming.length})
              </p>
              {selectedDetails.incoming.length > 0 ? (
                <ul className="space-y-1.5">
                  {selectedDetails.incoming.map((e) => (
                    <li
                      key={e.id}
                      className="p-2.5 rounded-xl bg-slate-950 border border-slate-800"
                    >
                      <p className="font-semibold text-white">{e.source}</p>
                      <p className="text-slate-400 mt-0.5">
                        {e.data?.fullLabel || e.label}
                      </p>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-slate-400">
                  Root object — does not depend on other tables.
                </p>
              )}
            </div>

            {/* Outgoing Dependencies (Direct Dependents) */}
            <div className="space-y-1.5">
              <p className="font-semibold text-amber-300">
                Direct Dependents ({selectedDetails.outgoing.length})
              </p>
              {selectedDetails.outgoing.length > 0 ? (
                <ul className="space-y-1.5">
                  {selectedDetails.outgoing.map((e) => (
                    <li
                      key={e.id}
                      className="p-2.5 rounded-xl bg-slate-950 border border-slate-800"
                    >
                      <p className="font-semibold text-white">{e.target}</p>
                      <p className="text-slate-400 mt-0.5">
                        {e.data?.fullLabel || e.label}
                      </p>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-slate-400">
                  No tables or views directly depend on this object.
                </p>
              )}
            </div>

            {/* Indirect Downstream Dependents */}
            {selectedDetails.indirect.length > 0 && (
              <div className="space-y-1">
                <p className="font-semibold text-rose-300">
                  Indirect Downstream Impact ({selectedDetails.indirect.length})
                </p>
                <p className="text-slate-300">
                  {selectedDetails.indirect.join(", ")}
                </p>
              </div>
            )}

            {/* Schema Columns Preview (Base Tables) */}
            {selectedDetails.tableSchema && (
              <div className="space-y-1.5 pt-2 border-t border-slate-800">
                <p className="font-semibold text-slate-300">Columns</p>
                <div className="space-y-1 max-h-40 overflow-y-auto pr-1">
                  {Object.entries(selectedDetails.tableSchema.columns).map(
                    ([col, info]) => (
                      <div
                        key={col}
                        className="flex items-center justify-between gap-2 text-[11px]"
                      >
                        <span className="text-slate-200 inline-flex items-center gap-1">
                          {col}
                          {info.primary_key && (
                            <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-indigo-500/20 text-indigo-300 text-[9px] font-bold">
                              <KeyRound className="w-2.5 h-2.5" />
                              PK
                            </span>
                          )}
                        </span>
                        <span className="font-mono text-slate-400">
                          {info.type}
                        </span>
                      </div>
                    ),
                  )}
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {!selectedDetails && depGraph?.react_flow && (
        <p className="text-xs text-slate-400 flex items-center gap-1.5">
          <Info className="w-3.5 h-3.5 text-cyan-400" />
          Tip: Click any table or view box in the graph to highlight its arrows
          and inspect its parent/child dependencies.
        </p>
      )}
    </div>
  );
}
