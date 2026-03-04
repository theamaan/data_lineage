"""
graph_builder.py
────────────────
Builds an in-memory lineage graph using NetworkX (open-source).
Persists metadata to SQLite (open-source) — no Neo4j license needed.
 
Nodes = Tables (with schema, layer info)
Edges = FEEDS_INTO dependencies (with SQL hash, transform ID)
"""
import sqlite3
import json
from typing import List, Dict, Optional
import networkx as nx
from .lineage_extractor import TableLineage, ColumnLineage
 
 
class LineageGraph:
    """
    In-memory directed graph backed by SQLite for persistence.
    """
 
    def __init__(self, db_path: str = ":memory:"):
        self.db_path = db_path
        self.graph = nx.DiGraph()           # NetworkX directed graph
        self._init_db()
 
    # ── Database setup ─────────────────────────────────────────
 
    def _init_db(self):
        """Create SQLite tables if they don't exist."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
 
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tables (
                full_name   TEXT PRIMARY KEY,
                schema_name TEXT,
                table_name  TEXT,
                layer       TEXT,
                columns     TEXT,
                created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
 
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS dependencies (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                source_table    TEXT,
                target_table    TEXT,
                transform_id    TEXT,
                sql_hash        TEXT,
                description     TEXT,
                sql_text        TEXT,
                created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(source_table, target_table, transform_id)
            )
        """)
 
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS column_lineage (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                source_table    TEXT,
                source_column   TEXT,
                target_table    TEXT,
                target_column   TEXT,
                transformation  TEXT,
                transform_id    TEXT,
                created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
 
        conn.commit()
        conn.close()
 
    # ── Build graph from extracted lineage ─────────────────────
 
    def build_from_lineage(self, lineage_entries: List[TableLineage]):
        """
        Takes the output of LineageExtractor.extract() and builds
        the full graph + persists to SQLite.
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
 
        for entry in lineage_entries:
            # ── Add target table node ──────────────────────────
            layer = self._detect_layer(entry.target_schema)
            target_cols = [cl.target_column for cl in entry.column_lineage]
 
            self._add_table_node(
                cursor,
                full_name=entry.target_full_name,
                schema_name=entry.target_schema,
                table_name=entry.target_table,
                layer=layer,
                columns=target_cols,
            )
 
            # ── Add source table nodes ─────────────────────────
            for src in entry.source_tables:
                src_parts = src.split(".")
                src_schema = src_parts[0] if len(src_parts) > 1 else "default"
                src_table  = src_parts[-1]
                src_layer  = self._detect_layer(src_schema)
 
                self._add_table_node(
                    cursor,
                    full_name=src,
                    schema_name=src_schema,
                    table_name=src_table,
                    layer=src_layer,
                    columns=[],
                )
 
                # ── Add edge ───────────────────────────────────
                self.graph.add_edge(
                    src, entry.target_full_name,
                    transform_id=entry.transform_id,
                    sql_hash=entry.sql_hash,
                    description=entry.description,
                )
                cursor.execute("""
                    INSERT OR REPLACE INTO dependencies
                        (source_table, target_table, transform_id, sql_hash, description, sql_text)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (src, entry.target_full_name, entry.transform_id,
                      entry.sql_hash, entry.description, entry.sql))
 
            # ── Persist column lineage ─────────────────────────
            for cl in entry.column_lineage:
                cursor.execute("""
                    INSERT INTO column_lineage
                        (source_table, source_column, target_table, target_column,
                         transformation, transform_id)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (cl.source_table, cl.source_column, cl.target_table,
                      cl.target_column, cl.transformation, entry.transform_id))
 
        conn.commit()
        conn.close()
 
    def _add_table_node(self, cursor, full_name, schema_name, table_name, layer, columns):
        """Add a node to both NetworkX graph and SQLite."""
        self.graph.add_node(
            full_name,
            schema=schema_name,
            table=table_name,
            layer=layer,
        )
        cursor.execute("""
            INSERT OR REPLACE INTO tables (full_name, schema_name, table_name, layer, columns)
            VALUES (?, ?, ?, ?, ?)
        """, (full_name, schema_name, table_name, layer, json.dumps(columns)))
 
    def _detect_layer(self, schema: str) -> str:
        """Detect medallion layer from schema name."""
        schema_lower = schema.lower()
        if "bronze" in schema_lower or "raw" in schema_lower:
            return "bronze"
        elif "silver" in schema_lower or "clean" in schema_lower:
            return "silver"
        elif "gold" in schema_lower or "agg" in schema_lower:
            return "gold"
        return "unknown"
 
    # ── Query helpers ──────────────────────────────────────────
 
    def get_all_tables(self) -> List[Dict]:
        """Return all table nodes with metadata."""
        tables = []
        for node, data in self.graph.nodes(data=True):
            tables.append({
                "full_name": node,
                "schema": data.get("schema", ""),
                "table": data.get("table", ""),
                "layer": data.get("layer", ""),
                "in_degree": self.graph.in_degree(node),   # number of sources
                "out_degree": self.graph.out_degree(node),  # number of dependents
            })
        return tables
 
    def get_all_edges(self) -> List[Dict]:
        """Return all edges (dependencies)."""
        edges = []
        for src, tgt, data in self.graph.edges(data=True):
            edges.append({
                "source": src,
                "target": tgt,
                "transform_id": data.get("transform_id", ""),
                "description": data.get("description", ""),
            })
        return edges
 
    def get_table_info(self, full_name: str) -> Optional[Dict]:
        """Get metadata for a single table."""
        if full_name not in self.graph:
            return None
        data = self.graph.nodes[full_name]
        return {
            "full_name": full_name,
            "schema": data.get("schema", ""),
            "table": data.get("table", ""),
            "layer": data.get("layer", ""),
            "sources": list(self.graph.predecessors(full_name)),
            "dependents": list(self.graph.successors(full_name)),
        }
 
    def get_column_lineage(self, table_full_name: str) -> List[Dict]:
        """Get column-level lineage for a table from SQLite."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT source_table, source_column, target_table, target_column,
                   transformation, transform_id
            FROM column_lineage
            WHERE target_table = ?
        """, (table_full_name,))
        rows = cursor.fetchall()
        conn.close()
        return [
            {
                "source_table": r[0], "source_column": r[1],
                "target_table": r[2], "target_column": r[3],
                "transformation": r[4], "transform_id": r[5],
            }
            for r in rows
        ]
 
    def get_sql_for_table(self, table_full_name: str) -> Optional[str]:
        """Get the SQL that creates a given table."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT sql_text FROM dependencies WHERE target_table = ? LIMIT 1
        """, (table_full_name,))
        row = cursor.fetchone()
        conn.close()
        return row[0] if row else None
 
    def node_count(self) -> int:
        return self.graph.number_of_nodes()
 
    def edge_count(self) -> int:
        return self.graph.number_of_edges()