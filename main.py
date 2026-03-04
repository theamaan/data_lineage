"""
main.py
───────
Main entry point. Run this to:
  1. Parse SQL transformations
  2. Build the lineage graph
  3. Run impact analysis from the command line
  4. Print results
 
Usage:
  python main.py                         # Full demo
  python main.py --table bronze.raw_claims  # Analyze specific table
"""
import sys
import os
import argparse
 
# Ensure project root is on the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
 
from config import TRANSFORMATIONS_SQL, DB_PATH, BRONZE_TABLES
from config import OLLAMA_ENABLED, OLLAMA_BASE_URL, OLLAMA_MODEL
from src.lineage_extractor import LineageExtractor
from src.graph_builder import LineageGraph
from src.impact_analyzer import ImpactAnalyzer
from src.ai_explainer import get_explainer
from src.data_loader import DataLoader
 
 
def print_header(text: str):
    print("\n" + "=" * 60)
    print(f"  {text}")
    print("=" * 60)
 
 
def print_section(text: str):
    print(f"\n--- {text} ---")
 
 
def main():
    parser = argparse.ArgumentParser(description="Data Lineage & Impact Analysis")
    parser.add_argument(
        "--table", type=str, default=None,
        help="Table to analyze (e.g., bronze.raw_claims). If omitted, runs full demo."
    )
    parser.add_argument(
        "--load-data", action="store_true",
        help="Also load CSV data into SQLite to verify the pipeline."
    )
    args = parser.parse_args()
 
    # ──────────────────────────────────────────────────────────
    # STEP 1: Parse SQL transformations
    # ──────────────────────────────────────────────────────────
    print_header("STEP 1: Extracting Lineage from SQL")
 
    extractor = LineageExtractor(TRANSFORMATIONS_SQL)
    lineage_entries = extractor.extract()
 
    print(f"  Found {len(lineage_entries)} transformations:\n")
    for entry in lineage_entries:
        print(f"  [{entry.transform_id}] {' + '.join(entry.source_tables)}")
        print(f"       --> {entry.target_full_name}")
        print(f"       Columns mapped: {len(entry.column_lineage)}")
        print(f"       Description: {entry.description}")
        print()
 
    # ──────────────────────────────────────────────────────────
    # STEP 2: Build the lineage graph
    # ──────────────────────────────────────────────────────────
    print_header("STEP 2: Building Lineage Graph")
 
    lg = LineageGraph(db_path=DB_PATH)
    lg.build_from_lineage(lineage_entries)
 
    print(f"  Graph built successfully!")
    print(f"  Total table nodes : {lg.node_count()}")
    print(f"  Total dependencies: {lg.edge_count()}")
    print(f"  Metadata stored in: {DB_PATH}")
 
    print_section("All Tables")
    for t in lg.get_all_tables():
        print(f"  [{t['layer'].upper():7s}] {t['full_name']}"
              f"  (sources: {t['in_degree']}, dependents: {t['out_degree']})")
 
    print_section("All Dependencies")
    for e in lg.get_all_edges():
        print(f"  {e['source']}  -->  {e['target']}  [{e['transform_id']}]")
 
    # ──────────────────────────────────────────────────────────
    # STEP 3: Impact Analysis
    # ──────────────────────────────────────────────────────────
    print_header("STEP 3: Impact Analysis")
 
    analyzer = ImpactAnalyzer(lg)
 
    # If user specified a table, analyze that; otherwise demo all bronze tables
    tables_to_analyze = []
    if args.table:
        tables_to_analyze = [args.table]
    else:
        # Demo: analyze each bronze (source) table
        tables_to_analyze = [
            t["full_name"] for t in lg.get_all_tables()
            if t["layer"] == "bronze"
        ]
 
    for table in tables_to_analyze:
        print_section(f"Impact Analysis: {table}")
        try:
            report = analyzer.get_full_report(table)
 
            print(f"\n  Changed table     : {report.changed_table}")
            print(f"  Schema / Layer    : {report.changed_table_schema} / {report.changed_table_layer}")
            print(f"  Downstream affected: {report.total_downstream_affected}")
            print(f"  Upstream sources   : {report.total_upstream_dependencies}")
            print(f"  Max impact score   : {report.max_impact_score}")
            print(f"  Affected schemas   : {', '.join(report.affected_schemas)}")
            print(f"  Affected layers    : {', '.join(report.affected_layers)}")
 
            if report.downstream:
                print(f"\n  DOWNSTREAM (what breaks):")
                for d in report.downstream:
                    path_str = " -> ".join(d.path)
                    print(f"    [{d.impact_type:10s}] {d.table_full_name:35s} "
                          f"score={d.impact_score}  depth={d.depth}  "
                          f"schema={d.schema}")
                    print(f"                    path: {path_str}")
 
            if report.upstream:
                print(f"\n  UPSTREAM (root causes):")
                for u in report.upstream:
                    print(f"    [{u.impact_type:12s}] {u.table_full_name:35s} "
                          f"depth={u.depth}")
 
            print(f"\n  RISK SUMMARY:")
            for line in report.risk_summary.split("\n"):
                print(f"    {line}")
 
        except ValueError as e:
            print(f"  ERROR: {e}")
 
    # ──────────────────────────────────────────────────────────
    # STEP 4: AI Explanation
    # ──────────────────────────────────────────────────────────
    print_header("STEP 4: AI-Powered Explanations")
 
    explainer = get_explainer(
        use_ollama=OLLAMA_ENABLED,
        base_url=OLLAMA_BASE_URL,
        model=OLLAMA_MODEL,
    )
    mode = "Ollama (Mistral)" if OLLAMA_ENABLED else "Template-based (no LLM needed)"
    print(f"  Explainer mode: {mode}\n")
 
    # Explain one transformation as a demo
    if lineage_entries:
        demo_entry = lineage_entries[0]
        print(f"  Explaining: {demo_entry.target_full_name}")
        print(f"  Sources: {demo_entry.source_tables}")
        print()
        explanation = explainer.explain_sql(
            demo_entry.sql,
            demo_entry.source_tables,
            demo_entry.target_full_name,
        )
        print(explanation)
 
    # ──────────────────────────────────────────────────────────
    # STEP 5 (optional): Load actual data
    # ──────────────────────────────────────────────────────────
    if args.load_data:
        print_header("STEP 5: Loading Raw Data into SQLite")
 
        data_db = os.path.join(os.path.dirname(DB_PATH), "data.db")
        loader = DataLoader(db_path=data_db)
        results = loader.load_csv_files(BRONZE_TABLES)
 
        print(f"\n  Data loaded into: {data_db}")
        for table_name, count in results.items():
            print(f"  {table_name}: {count} rows")
 
        # Quick validation
        print_section("Sample Query: Top 5 claims by amount")
        df = loader.run_query("""
            SELECT claim_id, member_id, provider_id, billed_amount, status
            FROM bronze_raw_claims
            ORDER BY billed_amount DESC
            LIMIT 5
        """)
        print(df.to_string(index=False))
        loader.close()
 
    # ──────────────────────────────────────────────────────────
    print_header("DONE!")
    print("  Next steps:")
    print("    1. Run the dashboard:  streamlit run dashboard.py")
    print("    2. Load data:          python main.py --load-data")
    print("    3. Analyze a table:    python main.py --table silver.enriched_claims")
    print("    4. Install Ollama for AI:  https://ollama.ai")
    print()
 
 
if __name__ == "__main__":
    main()