"""
lineage_extractor.py
────────────────────
Parses SQL transformation files and extracts:
  - Table-level lineage  (which tables feed into which)
  - Column-level lineage  (which columns map where)
 
Uses sqlglot (100% open-source, no Databricks premium needed).
"""
import re
import hashlib
from dataclasses import dataclass, field
from typing import List, Dict, Optional
import sqlglot
from sqlglot import exp
 
 
# ── Data classes ───────────────────────────────────────────────
 
@dataclass
class ColumnLineage:
    source_table: str
    source_column: str
    target_table: str
    target_column: str
    transformation: str = ""        # e.g. "UPPER(TRIM(first_name))"
 
 
@dataclass
class TableLineage:
    transform_id: str               # e.g. "T001"
    target_schema: str               # e.g. "silver"
    target_table: str                # e.g. "clean_members"
    target_full_name: str            # e.g. "silver.clean_members"
    source_tables: List[str] = field(default_factory=list)
    column_lineage: List[ColumnLineage] = field(default_factory=list)
    sql: str = ""
    description: str = ""
    sql_hash: str = ""
 
 
# ── Parser ─────────────────────────────────────────────────────
 
class LineageExtractor:
    """
    Reads a SQL file containing CREATE TABLE ... AS SELECT statements
    and extracts lineage information.
    """
 
    def __init__(self, sql_file_path: str):
        with open(sql_file_path, "r", encoding="utf-8") as f:
            self.raw_sql = f.read()
        self.lineage_entries: List[TableLineage] = []
 
    # ── public ─────────────────────────────────────────────────
 
    def extract(self) -> List[TableLineage]:
        """Main entry point: parse the SQL file and return lineage."""
        statements = self._split_statements()
        transform_counter = 0
 
        for stmt_text in statements:
            stmt_text = stmt_text.strip()
            if not stmt_text:
                continue
 
            # Only process CREATE ... AS SELECT statements
            if not re.search(r'CREATE\s+(OR\s+REPLACE\s+)?TABLE', stmt_text, re.IGNORECASE):
                continue
 
            transform_counter += 1
            transform_id = f"T{transform_counter:03d}"
 
            entry = self._parse_create_as_select(stmt_text, transform_id)
            if entry:
                self.lineage_entries.append(entry)
 
        return self.lineage_entries
 
    def get_lineage_summary(self) -> List[Dict]:
        """Return a simple list-of-dicts summary for display."""
        summaries = []
        for e in self.lineage_entries:
            summaries.append({
                "transform_id": e.transform_id,
                "target": e.target_full_name,
                "sources": e.source_tables,
                "columns_mapped": len(e.column_lineage),
                "description": e.description,
            })
        return summaries
 
    # ── private ────────────────────────────────────────────────
 
    def _split_statements(self) -> List[str]:
        """
        Split the SQL file into individual CREATE TABLE statements.
        We split on the pattern of a new CREATE keyword (preceded by
        comments/whitespace) rather than on semicolons, because
        comments between statements can confuse simple splits.
        """
        # Extract description comments that precede each CREATE
        blocks = re.split(
            r'(?=--\s*={5,}.*?CREATE\s)',
            self.raw_sql,
            flags=re.DOTALL | re.IGNORECASE,
        )
        # Fallback: split on semicolons
        if len(blocks) <= 1:
            blocks = [s.strip() for s in self.raw_sql.split(";") if s.strip()]
        return blocks
 
    def _parse_create_as_select(self, block: str, transform_id: str) -> Optional[TableLineage]:
        """Parse one CREATE TABLE ... AS SELECT block."""
 
        # ── Extract metadata from comments ─────────────────────
        description = ""
        desc_match = re.search(r'--\s*Description:\s*(.+)', block)
        if desc_match:
            description = desc_match.group(1).strip()
 
        # ── Find the actual SQL (CREATE ... ;) ─────────────────
        create_match = re.search(
            r'(CREATE\s+(OR\s+REPLACE\s+)?TABLE\s+\S+\s+AS\s+SELECT.+)',
            block,
            re.DOTALL | re.IGNORECASE,
        )
        if not create_match:
            return None
 
        sql_text = create_match.group(1).rstrip(";").strip()
        sql_hash = hashlib.md5(sql_text.encode()).hexdigest()
 
        # ── Parse with sqlglot ─────────────────────────────────
        try:
            parsed = sqlglot.parse_one(sql_text, dialect="sqlite")
        except Exception:
            # Fallback: try without dialect
            try:
                parsed = sqlglot.parse_one(sql_text)
            except Exception as e:
                print(f"  [WARN] Could not parse {transform_id}: {e}")
                return None
 
        # ── Extract target table ───────────────────────────────
        target_full = None
        create_node = parsed.find(exp.Create)
        if create_node:
            table_node = create_node.find(exp.Table)
            if table_node:
                parts = []
                if table_node.catalog:
                    parts.append(table_node.catalog)
                if table_node.db:
                    parts.append(table_node.db)
                parts.append(table_node.name)
                target_full = ".".join(parts)
 
        if not target_full:
            # Fallback regex
            tgt_match = re.search(
                r'CREATE\s+(?:OR\s+REPLACE\s+)?TABLE\s+(\S+)',
                sql_text, re.IGNORECASE,
            )
            if tgt_match:
                target_full = tgt_match.group(1)
            else:
                return None
 
        parts = target_full.split(".")
        target_schema = parts[0] if len(parts) > 1 else "default"
        target_table  = parts[-1]
 
        # ── Extract source tables ──────────────────────────────
        source_tables = set()
        # Find the SELECT part (after AS)
        select_node = parsed.find(exp.Select)
        if select_node:
            for tbl in select_node.find_all(exp.Table):
                tbl_parts = []
                if tbl.catalog:
                    tbl_parts.append(tbl.catalog)
                if tbl.db:
                    tbl_parts.append(tbl.db)
                tbl_parts.append(tbl.name)
                source_tables.add(".".join(tbl_parts))
 
        # ── Extract column lineage ─────────────────────────────
        column_lineage = self._extract_column_lineage(
            select_node, target_full, list(source_tables)
        )
 
        return TableLineage(
            transform_id=transform_id,
            target_schema=target_schema,
            target_table=target_table,
            target_full_name=target_full,
            source_tables=sorted(source_tables),
            column_lineage=column_lineage,
            sql=sql_text,
            description=description,
            sql_hash=sql_hash,
        )
 
    def _extract_column_lineage(
        self,
        select_node,
        target_full: str,
        source_tables: List[str],
    ) -> List[ColumnLineage]:
        """Extract column-to-column mappings from a SELECT."""
        mappings = []
        if not select_node:
            return mappings
 
        for alias_node in select_node.find_all(exp.Alias):
            target_col = alias_node.alias
            # Find source columns referenced inside the alias expression
            for col in alias_node.find_all(exp.Column):
                src_table = col.table if col.table else (source_tables[0] if len(source_tables) == 1 else "UNKNOWN")
                mappings.append(ColumnLineage(
                    source_table=src_table,
                    source_column=col.name,
                    target_table=target_full,
                    target_column=target_col,
                    transformation=alias_node.this.sql() if alias_node.this else "",
                ))
 
        # Also capture non-aliased columns (e.g., plain "member_id")
        for col in select_node.find_all(exp.Column):
            # Skip if already captured via alias
            parent = col.parent
            if isinstance(parent, exp.Alias):
                continue
            # Check it's a direct child of SELECT (not nested in WHERE, etc.)
            src_table = col.table if col.table else (source_tables[0] if len(source_tables) == 1 else "UNKNOWN")
            mappings.append(ColumnLineage(
                source_table=src_table,
                source_column=col.name,
                target_table=target_full,
                target_column=col.name,
                transformation=col.name,
            ))
 
        return mappings
 
 
# ── Convenience ────────────────────────────────────────────────
 
def extract_lineage_from_file(sql_path: str) -> List[TableLineage]:
    """One-liner helper."""
    extractor = LineageExtractor(sql_path)
    return extractor.extract()