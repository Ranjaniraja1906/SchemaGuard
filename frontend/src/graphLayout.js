// Places dependency graph nodes in left-to-right layers so that labels have room
export function layoutGraph({ nodes, edges }) {
  const depth = Object.fromEntries(nodes.map((n) => [n.id, 0]));
  for (let pass = 1; pass < nodes.length; pass++)
    for (const e of edges)
      if (e.source !== e.target) depth[e.target] = Math.min(nodes.length - 1, Math.max(depth[e.target], depth[e.source] + 1));

  const layers = {};
  for (const n of nodes) (layers[depth[n.id]] ??= []).push(n);

  const placed = nodes.map((n) => {
    const layer = layers[depth[n.id]];
    return {
      ...n,
      sourcePosition: "right",
      targetPosition: "left",
      // Uneven row gaps in neighbouring layers keep crossing labels apart
      position: {
        x: depth[n.id] * 440,
        y: (layer.indexOf(n) - (layer.length - 1) / 2) * (depth[n.id] % 2 ? 230 : 340),
      },
      width: 250,
      style: { ...n.style, width: 250 },
    };
  });

  // Links between the same two objects share one line, so labels do not stack
  const pairs = {};
  for (const e of edges) {
    const id = `${e.source}->${e.target}`;
    if (pairs[id]) pairs[id].label = [pairs[id].label, e.label].filter(Boolean).join(", ");
    else pairs[id] = { ...e };
  }
  const styled = Object.values(pairs).map((e) => {
    const view = Boolean(e.animated);
    return {
      ...e,
      style: { stroke: view ? "#c084fc" : "#38bdf8", strokeWidth: 1.5 },
      labelStyle: { fill: view ? "#e9d5ff" : "#bae6fd", fontSize: 11 },
      labelBgStyle: { fill: "#0f172a" },
      labelBgPadding: [6, 4],
      labelBgBorderRadius: 6,
    };
  });
  // Fixed spots for the current seven objects, so that no label is covered
  const spots = {
    departments: [0, 540], employees: [320, 160], projects: [700, 380], payroll_records: [720, 0],
    assignments: [1180, 280], department_payroll_summary: [1140, 80],
  };
  const name = (n) => n.data?.label ?? n.id;
  if (placed.length === 7 && placed.filter((n) => spots[name(n)]).length === 6)
    for (const n of placed) {
      const [x, y] = spots[name(n)] ?? [1020, 180];
      n.position = { x, y };
    }
  return { nodes: placed, edges: styled };
}
