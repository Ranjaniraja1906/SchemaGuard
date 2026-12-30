import { MarkerType } from "@xyflow/react";

// Shortens verbose SQL edge labels so the graph stays easy to read,
// while preserving the full technical text in edge.data.fullLabel.
function formatShortLabel(rawLabel, isView) {
  if (!rawLabel) return isView ? "VIEW reads" : "FK";
  if (isView) return "VIEW reads";

  const fkMatch = rawLabel.match(
    /FK:\s*[^.]+\.([^\s]+)\s*->\s*[^.]+\.([^\s]+)/i,
  );
  if (fkMatch) {
    return `FK: ${fkMatch[1]} → ${fkMatch[2]}`;
  }
  return rawLabel.length > 26 ? `${rawLabel.slice(0, 24)}…` : rawLabel;
}

// Places dependency graph nodes in left-to-right layers so labels never overlap
export function layoutGraph(
  { nodes = [], edges = [] },
  viewNames = new Set(),
  theme = "light",
) {
  const isLight = theme === "light";
  const depth = Object.fromEntries(nodes.map((n) => [n.id, 0]));
  for (let pass = 1; pass < nodes.length; pass++) {
    for (const e of edges) {
      if (e.source !== e.target) {
        depth[e.target] = Math.min(
          nodes.length - 1,
          Math.max(depth[e.target], (depth[e.source] ?? 0) + 1),
        );
      }
    }
  }

  const layers = {};
  for (const n of nodes) (layers[depth[n.id]] ??= []).push(n);

  const animatedTargets = new Set(
    edges.filter((e) => e.animated).map((e) => e.target),
  );

  const placed = nodes.map((n) => {
    const rawName = String(n.data?.label ?? n.id);
    const isView = viewNames.has(rawName) || animatedTargets.has(n.id);
    const layer = layers[depth[n.id]];

    return {
      ...n,
      sourcePosition: "right",
      targetPosition: "left",
      position: {
        x: depth[n.id] * 460,
        y: (layer.indexOf(n) - (layer.length - 1) / 2) * 240,
      },
      data: {
        ...n.data,
        rawName,
        objectType: isView ? "view" : "table",
      },
      style: {
        width: 270,
        padding: "10px 14px",
        borderRadius: 14,
        background: isLight
          ? isView
            ? "#faf5ff"
            : "#ffffff"
          : isView
            ? "#1e1033"
            : "#0b1629",
        border: isLight
          ? isView
            ? "2px solid #9333ea"
            : "2px solid #0284c7"
          : isView
            ? "2px solid #a855f7"
            : "2px solid #0ea5e9",
        color: isLight ? "#0f172a" : "#f8fafc",
        boxShadow: isLight
          ? isView
            ? "0 6px 18px rgba(147, 51, 234, 0.14)"
            : "0 6px 18px rgba(2, 132, 199, 0.14)"
          : isView
            ? "0 0 18px rgba(168, 85, 247, 0.25)"
            : "0 0 18px rgba(14, 165, 233, 0.2)",
      },
    };
  });

  const pairs = {};
  for (const e of edges) {
    const id = `${e.source}->${e.target}`;
    const isView = Boolean(e.animated);
    const shortLabel = formatShortLabel(e.label, isView);
    if (pairs[id]) {
      pairs[id].fullLabels.push(e.label || shortLabel);
      if (!pairs[id].shortLabels.includes(shortLabel)) {
        pairs[id].shortLabels.push(shortLabel);
      }
      pairs[id].animated = pairs[id].animated || isView;
    } else {
      pairs[id] = {
        ...e,
        id,
        animated: isView,
        shortLabels: [shortLabel],
        fullLabels: [e.label || shortLabel],
      };
    }
  }

  const styled = Object.values(pairs).map((e) => {
    const isView = Boolean(e.animated);
    const strokeColor = isLight
      ? isView
        ? "#9333ea"
        : "#0284c7"
      : isView
        ? "#c084fc"
        : "#38bdf8";

    return {
      id: e.id,
      source: e.source,
      target: e.target,
      animated: isView,
      label: e.shortLabels.join(" · "),
      data: {
        dependencyType: isView ? "view" : "fk",
        fullLabel: e.fullLabels.join(" | "),
      },
      markerEnd: {
        type: MarkerType.ArrowClosed,
        width: 20,
        height: 20,
        color: strokeColor,
      },
      style: {
        stroke: strokeColor,
        strokeWidth: 2,
        strokeDasharray: isView ? "6 4" : undefined,
      },
      labelStyle: {
        fill: isLight
          ? isView
            ? "#581c87"
            : "#0c4a6e"
          : isView
            ? "#f3e8ff"
            : "#e0f2fe",
        fontSize: 11,
        fontWeight: 600,
      },
      labelBgStyle: {
        fill: isLight ? "#ffffff" : "#0f172a",
        fillOpacity: 0.94,
      },
      labelBgPadding: [8, 4],
      labelBgBorderRadius: 8,
    };
  });

  const spots = {
    departments: [0, 260],
    employees: [430, 220],
    payroll_records: [880, 0],
    projects: [880, 420],
    department_payroll_summary: [1340, 20],
    high_earner_projects: [1340, 240],
    assignments: [1340, 460],
  };

  if (
    placed.length === 7 &&
    placed.every((n) => Boolean(spots[n.data.rawName]))
  ) {
    for (const n of placed) {
      const [x, y] = spots[n.data.rawName];
      n.position = { x, y };
    }
  }

  return { nodes: placed, edges: styled };
}
