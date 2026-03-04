"""
impact_analyzer.py
──────────────────
Traverses the lineage graph to answer:
  1. If I change Table X, what downstream tables are affected?
  2. What are the upstream root causes / sources for Table X?
  3. How severely is each table impacted? (impact score)
  4. Which schemas are affected?
 
Uses NetworkX (open-source) — no premium tools needed.
"""
from dataclasses import dataclass, field
from typing import List, Dict, Optional
import networkx as nx
from .graph_builder import LineageGraph
 
 
@dataclass
class ImpactResult:
    """One affected table in the impact analysis."""
    table_full_name: str        # e.g. "gold.claims_summary"
    table_name: str             # e.g. "claims_summary"
    schema: str                 # e.g. "gold"
    layer: str                  # e.g. "gold"
    depth: int                  # hops from the changed table
    impact_score: float         # 0.0 – 1.0 (closer = higher)
    impact_type: str            # "direct" | "transitive"
    path: List[str]             # full path from source
 
 
@dataclass
class ImpactReport:
    """Complete impact analysis report for one table change."""
    changed_table: str
    changed_table_schema: str
    changed_table_layer: str
    total_downstream_affected: int
    total_upstream_dependencies: int
    max_impact_score: float
    affected_schemas: List[str]
    affected_layers: List[str]
    downstream: List[ImpactResult]
    upstream: List[ImpactResult]
    risk_summary: str
 
 
class ImpactAnalyzer:
    """
    Performs upstream/downstream impact analysis on the lineage graph.
    """
 
    def __init__(self, lineage_graph: LineageGraph, max_depth: int = 10):
        self.lg = lineage_graph
        self.graph = lineage_graph.graph
        self.max_depth = max_depth
 
    # ── Downstream: what breaks if I change this table? ────────
 
    def get_downstream_impact(self, table_full_name: str) -> List[ImpactResult]:
        """
        BFS downstream from the changed table.
        Impact score = 1.0 / depth (depth 1 = 1.0, depth 2 = 0.5, etc.)
        """
        self._validate_table(table_full_name)
 
        impacts = []
        visited = set()
        queue = [(table_full_name, 0, [table_full_name])]
 
        while queue:
            current, depth, path = queue.pop(0)
 
            if current in visited or depth > self.max_depth:
                continue
            visited.add(current)
 
            if depth > 0:
                node_data = self.graph.nodes[current]
                impacts.append(ImpactResult(
                    table_full_name=current,
                    table_name=current.split(".")[-1],
                    schema=node_data.get("schema", "unknown"),
                    layer=node_data.get("layer", "unknown"),
                    depth=depth,
                    impact_score=round(1.0 / depth, 3),
                    impact_type="direct" if depth == 1 else "transitive",
                    path=list(path),
                ))
 
            for successor in self.graph.successors(current):
                if successor not in visited:
                    queue.append((successor, depth + 1, path + [successor]))
 
        return sorted(impacts, key=lambda x: x.impact_score, reverse=True)
 
    # ── Upstream: where does this table get its data from? ─────
 
    def get_upstream_dependencies(self, table_full_name: str) -> List[ImpactResult]:
        """
        BFS upstream to find all source tables (root causes).
        """
        self._validate_table(table_full_name)
 
        impacts = []
        visited = set()
        queue = [(table_full_name, 0, [table_full_name])]
 
        while queue:
            current, depth, path = queue.pop(0)
 
            if current in visited or depth > self.max_depth:
                continue
            visited.add(current)
 
            predecessors = list(self.graph.predecessors(current))
 
            if depth > 0:
                node_data = self.graph.nodes[current]
                impacts.append(ImpactResult(
                    table_full_name=current,
                    table_name=current.split(".")[-1],
                    schema=node_data.get("schema", "unknown"),
                    layer=node_data.get("layer", "unknown"),
                    depth=depth,
                    impact_score=round(1.0 / depth, 3),
                    impact_type="root" if len(predecessors) == 0 else "intermediate",
                    path=list(path),
                ))
 
            for pred in predecessors:
                if pred not in visited:
                    queue.append((pred, depth + 1, path + [pred]))
 
        return sorted(impacts, key=lambda x: x.depth, reverse=True)
 
    # ── Full report ────────────────────────────────────────────
 
    def get_full_report(self, table_full_name: str) -> ImpactReport:
        """Generate a complete impact analysis report."""
        self._validate_table(table_full_name)
 
        node_data = self.graph.nodes[table_full_name]
        downstream = self.get_downstream_impact(table_full_name)
        upstream = self.get_upstream_dependencies(table_full_name)
 
        affected_schemas = sorted(set(d.schema for d in downstream))
        affected_layers  = sorted(set(d.layer for d in downstream))
        max_score = max((d.impact_score for d in downstream), default=0.0)
 
        risk = self._compute_risk_summary(table_full_name, downstream, upstream)
 
        return ImpactReport(
            changed_table=table_full_name,
            changed_table_schema=node_data.get("schema", "unknown"),
            changed_table_layer=node_data.get("layer", "unknown"),
            total_downstream_affected=len(downstream),
            total_upstream_dependencies=len(upstream),
            max_impact_score=max_score,
            affected_schemas=affected_schemas,
            affected_layers=affected_layers,
            downstream=downstream,
            upstream=upstream,
            risk_summary=risk,
        )
 
    # ── Helpers ────────────────────────────────────────────────
 
    def _validate_table(self, table_full_name: str):
        if table_full_name not in self.graph:
            available = sorted(self.graph.nodes())
            raise ValueError(
                f"Table '{table_full_name}' not found in lineage graph.\n"
                f"Available tables: {available}"
            )
 
    def _compute_risk_summary(
        self,
        changed_table: str,
        downstream: List[ImpactResult],
        upstream: List[ImpactResult],
    ) -> str:
        """Generate a human-readable risk summary."""
        if not downstream:
            return f"LOW RISK: '{changed_table}' has no downstream dependents. Changes are safe."
 
        direct = [d for d in downstream if d.impact_type == "direct"]
        transitive = [d for d in downstream if d.impact_type == "transitive"]
        gold_affected = [d for d in downstream if d.layer == "gold"]
 
        lines = []
        if len(downstream) >= 5:
            lines.append(f"HIGH RISK: {len(downstream)} tables affected.")
        elif len(downstream) >= 2:
            lines.append(f"MEDIUM RISK: {len(downstream)} tables affected.")
        else:
            lines.append(f"LOW RISK: {len(downstream)} table(s) affected.")
 
        lines.append(f"  - Direct dependents: {len(direct)}")
        lines.append(f"  - Transitive (cascading): {len(transitive)}")
 
        if gold_affected:
            lines.append(f"  - WARNING: {len(gold_affected)} GOLD-layer (reporting) table(s) impacted!")
            for g in gold_affected:
                lines.append(f"    -> {g.table_full_name} (score: {g.impact_score})")
 
        schemas = sorted(set(d.schema for d in downstream))
        lines.append(f"  - Affected schemas: {', '.join(schemas)}")
 
        return "\n".join(lines)
 
    # ── Utility: list all tables ───────────────────────────────
 
    def list_all_tables(self) -> List[str]:
        """Return sorted list of all table names in the graph."""
        return sorted(self.graph.nodes())
 
    def get_graph_stats(self) -> Dict:
        """Return basic graph statistics."""
        nodes = list(self.graph.nodes())
        root_tables = [n for n in nodes if self.graph.in_degree(n) == 0]
        leaf_tables = [n for n in nodes if self.graph.out_degree(n) == 0]
 
        return {
            "total_tables": len(nodes),
            "total_dependencies": self.graph.number_of_edges(),
            "root_tables (sources)": root_tables,
            "leaf_tables (endpoints)": leaf_tables,
            "layers": dict(sorted(
                {data.get("layer", "?"): 0 for _, data in self.graph.nodes(data=True)}.items()
            )),
        }