"""
dashboard.py
────────────
Streamlit dashboard for interactive lineage exploration
and impact analysis.
 
Run with:  streamlit run dashboard.py
 
100% open-source. No paid services.
"""
import sys
import os
 
# Add project root to path so imports work when run via streamlit
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
 
import streamlit as st
import graphviz
import pandas as pd
from dataclasses import asdict
 
from config import TRANSFORMATIONS_SQL, DB_PATH, OLLAMA_ENABLED, OLLAMA_BASE_URL, OLLAMA_MODEL
from src.lineage_extractor import LineageExtractor
from src.graph_builder import LineageGraph
from src.impact_analyzer import ImpactAnalyzer
from src.ai_explainer import get_explainer
 
 
# ── Page config ────────────────────────────────────────────────
st.set_page_config(
    page_title="Data Lineage & Impact Analysis",
    page_icon="🔍",
    layout="wide",
)
 
 
# ── Initialize (cached so it only runs once) ──────────────────
@st.cache_resource
def init_system():
    """Parse SQL, build graph, return analyzer."""
    extractor = LineageExtractor(TRANSFORMATIONS_SQL)
    lineage_entries = extractor.extract()
 
    lg = LineageGraph(db_path=DB_PATH)
    lg.build_from_lineage(lineage_entries)
 
    analyzer = ImpactAnalyzer(lg)
    explainer = get_explainer(
        use_ollama=OLLAMA_ENABLED,
        base_url=OLLAMA_BASE_URL,
        model=OLLAMA_MODEL,
    )
 
    return lg, analyzer, explainer, lineage_entries
 
 
lg, analyzer, explainer, lineage_entries = init_system()
 
 
# ── Sidebar ────────────────────────────────────────────────────
st.sidebar.title("Navigation")
page = st.sidebar.radio("Go to:", [
    "Overview",
    "Lineage Graph",
    "Impact Analysis",
    "Column Lineage",
    "SQL Explorer",
])
 
 
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# PAGE: Overview
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
if page == "Overview":
    st.title("Data Lineage & Impact Analysis")
    st.markdown("**100% Open-Source** | SQLite + NetworkX + sqlglot + Streamlit")
 
    col1, col2, col3 = st.columns(3)
    col1.metric("Total Tables", lg.node_count())
    col2.metric("Total Dependencies", lg.edge_count())
    col3.metric("Transformations", len(lineage_entries))
 
    st.markdown("---")
    st.subheader("All Tables in Lineage Graph")
 
    tables_data = lg.get_all_tables()
    df = pd.DataFrame(tables_data)
    if not df.empty:
        # Color-code by layer
        st.dataframe(
            df[["full_name", "schema", "layer", "in_degree", "out_degree"]],
            use_container_width=True,
            hide_index=True,
        )
 
    st.markdown("---")
    st.subheader("All Dependencies")
    edges_data = lg.get_all_edges()
    df_edges = pd.DataFrame(edges_data)
    if not df_edges.empty:
        st.dataframe(df_edges, use_container_width=True, hide_index=True)
 
 
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# PAGE: Lineage Graph (Visual)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
elif page == "Lineage Graph":
    st.title("Lineage Graph Visualization")
 
    # Build Graphviz DOT
    dot = graphviz.Digraph(
        comment="Data Lineage",
        graph_attr={"rankdir": "LR", "splines": "ortho", "nodesep": "0.8"},
        node_attr={"shape": "box", "style": "filled", "fontname": "Arial"},
    )
 
    layer_colors = {
        "bronze": "#CD7F32",
        "silver": "#C0C0C0",
        "gold":   "#FFD700",
        "unknown": "#FFFFFF",
    }
 
    for node, data in lg.graph.nodes(data=True):
        layer = data.get("layer", "unknown")
        color = layer_colors.get(layer, "#FFFFFF")
        label = f"{node}\n[{layer.upper()}]"
        dot.node(node, label=label, fillcolor=color, fontsize="10")
 
    for src, tgt, data in lg.graph.edges(data=True):
        tid = data.get("transform_id", "")
        dot.edge(src, tgt, label=tid, fontsize="8", color="#333333")
 
    st.graphviz_chart(dot, use_container_width=True)
 
    st.markdown("---")
    st.markdown("""
    **Legend:**
    - 🟤 **Bronze** = Raw source data
    - ⚪ **Silver** = Cleaned & enriched
    - 🟡 **Gold** = Aggregated / reporting
    - Arrows show data flow direction
    - Labels show Transform IDs (T001, T002, etc.)
    """)
 
 
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# PAGE: Impact Analysis
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
elif page == "Impact Analysis":
    st.title("Impact Analysis")
    st.markdown("Select a table and see what happens if it changes.")
 
    all_tables = analyzer.list_all_tables()
    selected_table = st.selectbox("Select table to analyze:", all_tables)
 
    if st.button("Run Impact Analysis", type="primary"):
        report = analyzer.get_full_report(selected_table)
 
        # ── Metrics ────────────────────────────────────────────
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Downstream Affected", report.total_downstream_affected)
        col2.metric("Upstream Sources", report.total_upstream_dependencies)
        col3.metric("Max Impact Score", report.max_impact_score)
        col4.metric("Schemas Affected", len(report.affected_schemas))
 
        # ── Risk Summary ──────────────────────────────────────
        st.markdown("---")
        st.subheader("Risk Assessment")
        if "HIGH" in report.risk_summary:
            st.error(report.risk_summary)
        elif "MEDIUM" in report.risk_summary:
            st.warning(report.risk_summary)
        else:
            st.success(report.risk_summary)
 
        # ── Downstream table ──────────────────────────────────
        st.markdown("---")
        st.subheader("Downstream Impact (What Breaks)")
        if report.downstream:
            downstream_data = [asdict(d) for d in report.downstream]
            for d in downstream_data:
                d["path"] = " → ".join(d["path"])
            df_down = pd.DataFrame(downstream_data)
            st.dataframe(
                df_down[["table_full_name", "schema", "layer", "depth",
                         "impact_score", "impact_type", "path"]],
                use_container_width=True,
                hide_index=True,
            )
 
            # Visual graph of impact
            dot = graphviz.Digraph(
                graph_attr={"rankdir": "LR"},
                node_attr={"shape": "box", "style": "filled", "fontname": "Arial"},
            )
            dot.node(selected_table, fillcolor="#FF6B6B", fontcolor="white")
            for d in report.downstream:
                color = "#FFA07A" if d.impact_score >= 0.5 else "#FFFACD"
                dot.node(d.table_full_name, fillcolor=color)
            # Add edges from lineage
            for d in report.downstream:
                if len(d.path) >= 2:
                    dot.edge(d.path[-2], d.table_full_name)
            st.graphviz_chart(dot, use_container_width=True)
        else:
            st.info("No downstream tables affected. This is a leaf table.")
 
        # ── Upstream table ────────────────────────────────────
        st.markdown("---")
        st.subheader("Upstream Dependencies (Root Causes)")
        if report.upstream:
            upstream_data = [asdict(u) for u in report.upstream]
            for u in upstream_data:
                u["path"] = " → ".join(u["path"])
            df_up = pd.DataFrame(upstream_data)
            st.dataframe(
                df_up[["table_full_name", "schema", "layer", "depth",
                       "impact_score", "impact_type", "path"]],
                use_container_width=True,
                hide_index=True,
            )
 
        # ── AI Explanation ────────────────────────────────────
        st.markdown("---")
        st.subheader("AI-Generated Explanation")
        report_dict = {
            "changed_table": report.changed_table,
            "total_downstream_affected": report.total_downstream_affected,
            "total_upstream_dependencies": report.total_upstream_dependencies,
            "affected_schemas": report.affected_schemas,
            "downstream": [asdict(d) for d in report.downstream],
        }
        explanation = explainer.explain_impact(report_dict)
        st.text(explanation)
 
 
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# PAGE: Column Lineage
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
elif page == "Column Lineage":
    st.title("Column-Level Lineage")
    st.markdown("See exactly which columns map to which, and what transformations are applied.")
 
    all_tables = analyzer.list_all_tables()
    selected_table = st.selectbox("Select target table:", all_tables)
 
    if st.button("Show Column Lineage"):
        col_lineage = lg.get_column_lineage(selected_table)
        if col_lineage:
            df_cols = pd.DataFrame(col_lineage)
            st.dataframe(df_cols, use_container_width=True, hide_index=True)
 
            st.markdown("---")
            st.subheader("Column Flow Diagram")
            dot = graphviz.Digraph(
                graph_attr={"rankdir": "LR"},
                node_attr={"shape": "record", "fontname": "Courier", "fontsize": "9"},
            )
            # Group by source table
            sources = {}
            for cl in col_lineage:
                src = cl["source_table"]
                if src not in sources:
                    sources[src] = []
                sources[src].append(cl["source_column"])
 
            for src, cols in sources.items():
                label = "|".join([f"<{c}> {c}" for c in set(cols)])
                dot.node(src, label=f"{src}|{label}", style="filled", fillcolor="#E8E8E8")
 
            # Target columns
            target_cols = list(set(cl["target_column"] for cl in col_lineage))
            target_label = "|".join([f"<{c}> {c}" for c in target_cols])
            dot.node(selected_table, label=f"{selected_table}|{target_label}",
                     style="filled", fillcolor="#FFD700")
 
            for cl in col_lineage:
                dot.edge(
                    f"{cl['source_table']}:{cl['source_column']}",
                    f"{selected_table}:{cl['target_column']}",
                    color="#666666",
                )
 
            st.graphviz_chart(dot, use_container_width=True)
        else:
            st.info("No column lineage data available for this table.")
 
 
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# PAGE: SQL Explorer
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
elif page == "SQL Explorer":
    st.title("SQL Transformation Explorer")
    st.markdown("View and understand the SQL behind each table.")
 
    all_tables = analyzer.list_all_tables()
    selected_table = st.selectbox("Select table:", all_tables)
 
    sql_text = lg.get_sql_for_table(selected_table)
 
    if sql_text:
        st.subheader("SQL Definition")
        st.code(sql_text, language="sql")
 
        st.markdown("---")
        st.subheader("Plain English Explanation")
 
        table_info = lg.get_table_info(selected_table)
        sources = table_info.get("sources", []) if table_info else []
 
        explanation = explainer.explain_sql(sql_text, sources, selected_table)
        st.text(explanation)
    else:
        st.info("This is a source/bronze table — no SQL transformation defined.")
        st.markdown("This table is loaded directly from a CSV/data file.")
 
 
# ── Footer ─────────────────────────────────────────────────────
st.sidebar.markdown("---")
st.sidebar.markdown("**Tech Stack (Open-Source)**")
st.sidebar.markdown("- Python + SQLite")
st.sidebar.markdown("- NetworkX (graph)")
st.sidebar.markdown("- sqlglot (SQL parsing)")
st.sidebar.markdown("- Streamlit (UI)")
st.sidebar.markdown("- Graphviz (visualization)")
st.sidebar.markdown("- Ollama + Mistral (AI, optional)")