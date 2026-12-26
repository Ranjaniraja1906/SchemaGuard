import networkx as nx


def build_dependency_graph(schema: dict) -> nx.DiGraph:
    """
    Build a directed impact graph from a normalized schema.
    Edge direction: parent_object -> dependent_object
    (meaning a change to parent_object impacts dependent_object).
    """
    graph = nx.DiGraph()

    tables = schema.get("tables", {})
    views = schema.get("views", {})

    # 1. Add table nodes
    for table_name in sorted(tables.keys()):
        graph.add_node(table_name, object_type="TABLE")

    # 2. Add view nodes
    for view_name in sorted(views.keys()):
        graph.add_node(view_name, object_type="VIEW")

    # 3. Add Foreign Key edges: referenced_table -> referencing_table
    for table_name, tinfo in tables.items():
        for fk in tinfo.get("foreign_keys", []):
            parent_table = fk["references_table"]
            if parent_table != table_name:
                if parent_table not in graph:
                    graph.add_node(parent_table, object_type="TABLE")
                label = f"FK: {table_name}.{fk['column']} -> {parent_table}.{fk['references_column']}"
                graph.add_edge(
                    parent_table,
                    table_name,
                    relation="FOREIGN_KEY",
                    label=label,
                )

    # 4. Add View dependency edges: referenced_table -> view_name
    for view_name, vinfo in views.items():
        for ref_table in vinfo.get("referenced_tables", []):
            if ref_table not in graph:
                graph.add_node(ref_table, object_type="TABLE")
            graph.add_edge(
                ref_table,
                view_name,
                relation="VIEW_DEPENDENCY",
                label=f"VIEW reads {ref_table}",
            )

    return graph


def get_object_impact(graph: nx.DiGraph, object_name: str) -> dict:
    """Return direct (1-hop) and indirect (2+ hops) dependents of a database object."""
    if object_name not in graph:
        return {
            "object_name": object_name,
            "direct_dependents": [],
            "indirect_dependents": [],
            "total_affected_objects": 0,
        }

    direct = sorted(graph.successors(object_name))
    all_descendants = set(nx.descendants(graph, object_name))
    indirect = sorted(all_descendants - set(direct))

    return {
        "object_name": object_name,
        "direct_dependents": direct,
        "indirect_dependents": indirect,
        "total_affected_objects": len(all_descendants),
    }


def export_react_flow_graph(graph: nx.DiGraph) -> dict:
    """Export NetworkX graph in React Flow (@xyflow/react) nodes & edges format for Member 3."""
    nodes = []
    edges = []

    # Simple grid layout so Member 3 gets clean non-overlapping starting coordinates
    for idx, (node_name, attrs) in enumerate(sorted(graph.nodes(data=True))):
        obj_type = attrs.get("object_type", "TABLE")
        col = idx % 3
        row = idx // 3
        nodes.append(
            {
                "id": node_name,
                "data": {"label": node_name, "object_type": obj_type},
                "position": {"x": col * 280, "y": row * 160},
                "type": "default",
            }
        )

    for idx, (src, dst, attrs) in enumerate(graph.edges(data=True)):
        edges.append(
            {
                "id": f"e-{idx + 1}-{src}-{dst}",
                "source": src,
                "target": dst,
                "label": attrs.get("label", attrs.get("relation", "")),
                "relation": attrs.get("relation", "DEPENDENCY"),
                "animated": attrs.get("relation") == "VIEW_DEPENDENCY",
            }
        )

    return {"nodes": nodes, "edges": edges}


def analyze_schema_dependencies(schema: dict) -> dict:
    """Run full dependency analysis and return per-object impact + React Flow graph."""
    graph = build_dependency_graph(schema)
    impact_map = {
        node: get_object_impact(graph, node)
        for node in sorted(graph.nodes())
    }

    return {
        "node_count": graph.number_of_nodes(),
        "edge_count": graph.number_of_edges(),
        "has_cycles": not nx.is_directed_acyclic_graph(graph),
        "impact_by_object": impact_map,
        "react_flow": export_react_flow_graph(graph),
    }


def enrich_changes_with_dependencies(comparison_result: dict, original_schema: dict) -> dict:
    """Attach NetworkX direct & indirect dependency info to every detected schema change."""
    graph = build_dependency_graph(original_schema)

    for change in comparison_result.get("changes", []):
        target_table = change.get("table_name", "")
        impact = get_object_impact(graph, target_table)
        change["dependencies"] = {
            "direct_dependents": impact["direct_dependents"],
            "indirect_dependents": impact["indirect_dependents"],
            "total_affected_objects": impact["total_affected_objects"],
        }

    comparison_result["dependency_graph"] = analyze_schema_dependencies(original_schema)
    return comparison_result