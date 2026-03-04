"""
data_loader.py
──────────────
Loads raw CSV files into an in-memory SQLite database
so that the pipeline can actually run transformations
and we can validate the data end-to-end.
 
This simulates what Databricks would do — but 100% local,
100% free, using Python + SQLite + Pandas.
"""
import os
import sqlite3
import pandas as pd
from typing import Dict
 
 
class DataLoader:
    """Load CSV data into SQLite for local testing."""
 
    def __init__(self, db_path: str = ":memory:"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
 
    def load_csv_files(self, table_map: Dict[str, str]) -> Dict[str, int]:
        """
        Load CSV files into SQLite tables.
 
        Args:
            table_map: {"bronze.raw_members": "/path/to/raw_members.csv", ...}
 
        Returns:
            {"bronze.raw_members": 20, ...}  (table name -> row count)
        """
        results = {}
        for table_name, csv_path in table_map.items():
            if not os.path.exists(csv_path):
                print(f"  [SKIP] File not found: {csv_path}")
                continue
 
            df = pd.read_csv(csv_path)
 
            # SQLite doesn't support schema.table — use underscore
            safe_name = table_name.replace(".", "_")
            df.to_sql(safe_name, self.conn, if_exists="replace", index=False)
 
            results[table_name] = len(df)
            print(f"  [OK] Loaded {table_name} -> {len(df)} rows")
 
        return results
 
    def run_query(self, sql: str) -> pd.DataFrame:
        """Run a SQL query and return a DataFrame."""
        return pd.read_sql_query(sql, self.conn)
 
    def get_table_schema(self, table_name: str) -> pd.DataFrame:
        """Get column info for a table."""
        safe_name = table_name.replace(".", "_")
        return pd.read_sql_query(f"PRAGMA table_info({safe_name})", self.conn)
 
    def table_exists(self, table_name: str) -> bool:
        safe_name = table_name.replace(".", "_")
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
            (safe_name,)
        )
        return cursor.fetchone() is not None
 
    def get_row_count(self, table_name: str) -> int:
        safe_name = table_name.replace(".", "_")
        cursor = self.conn.cursor()
        cursor.execute(f"SELECT COUNT(*) FROM {safe_name}")
        return cursor.fetchone()[0]
 
    def close(self):
        self.conn.close()