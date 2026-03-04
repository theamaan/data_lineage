"""
ai_explainer.py
───────────────
Explains SQL transformations and impact in plain English.
 
Two modes:
  1. TEMPLATE MODE (default, no setup needed)
     Uses rule-based templates to generate explanations.
 
  2. OLLAMA MODE (optional, requires Ollama + Mistral installed)
     Uses a local open-source LLM for richer explanations.
     Install: https://ollama.ai → then run: ollama pull mistral
 
100% open-source. Zero API keys. Zero cost.
"""
import re
import json
from typing import Optional, Dict, List
 
 
class TemplateExplainer:
    """
    Rule-based SQL explainer. Works out of the box — no LLM needed.
    Parses SQL keywords and generates plain-English descriptions.
    """
 
    def explain_sql(self, sql: str, source_tables: List[str], target_table: str) -> str:
        """Generate a plain-English explanation of a SQL transformation."""
        sql_upper = sql.upper()
        lines = []
 
        lines.append(f"This transformation creates the table '{target_table}'.")
        lines.append(f"It reads data from: {', '.join(source_tables)}.")
        lines.append("")
 
        # Detect operations
        if "JOIN" in sql_upper:
            join_types = []
            if "LEFT JOIN" in sql_upper:
                join_types.append("LEFT JOIN")
            if "INNER JOIN" in sql_upper:
                join_types.append("INNER JOIN")
            if "RIGHT JOIN" in sql_upper:
                join_types.append("RIGHT JOIN")
            if "FULL" in sql_upper:
                join_types.append("FULL OUTER JOIN")
            if not join_types:
                join_types.append("JOIN")
            lines.append(f"Operations: {', '.join(join_types)} — combining data from multiple tables.")
 
            # Extract ON conditions
            on_matches = re.findall(r'ON\s+(.+?)(?:WHERE|GROUP|ORDER|LEFT|RIGHT|INNER|FULL|$)',
                                    sql, re.IGNORECASE | re.DOTALL)
            for match in on_matches:
                clean = match.strip().rstrip(";").strip()
                if clean:
                    lines.append(f"  Join condition: {clean}")
 
        if "WHERE" in sql_upper:
            where_match = re.search(r'WHERE\s+(.+?)(?:GROUP|ORDER|HAVING|$)',
                                    sql, re.IGNORECASE | re.DOTALL)
            if where_match:
                lines.append(f"Filters applied: {where_match.group(1).strip()}")
 
        if "GROUP BY" in sql_upper:
            group_match = re.search(r'GROUP BY\s+(.+?)(?:HAVING|ORDER|$)',
                                    sql, re.IGNORECASE | re.DOTALL)
            if group_match:
                lines.append(f"Aggregation: Data is grouped by {group_match.group(1).strip()}")
 
        if "CASE" in sql_upper:
            case_count = sql_upper.count("CASE")
            lines.append(f"Conditional logic: {case_count} CASE statement(s) apply business rules.")
 
        # Detect aggregate functions
        agg_funcs = []
        for func in ["COUNT", "SUM", "AVG", "MIN", "MAX"]:
            if func + "(" in sql_upper:
                agg_funcs.append(func)
        if agg_funcs:
            lines.append(f"Aggregate functions used: {', '.join(agg_funcs)}")
 
        if "DISTINCT" in sql_upper:
            lines.append("DISTINCT is used to count unique values.")
 
        # Data quality note
        if "IS NOT NULL" in sql_upper:
            lines.append("Data quality: NULL values are filtered out.")
 
        if "TRIM" in sql_upper or "UPPER" in sql_upper:
            lines.append("Data standardization: Text fields are trimmed and uppercased.")
 
        if "CAST" in sql_upper:
            lines.append("Type conversion: Some columns are explicitly cast to ensure correct data types.")
 
        return "\n".join(lines)
 
    def explain_impact(self, report: Dict) -> str:
        """Generate a plain-English impact summary."""
        lines = []
        changed = report.get("changed_table", "unknown")
        downstream_count = report.get("total_downstream_affected", 0)
        upstream_count = report.get("total_upstream_dependencies", 0)
        schemas = report.get("affected_schemas", [])
 
        lines.append(f"IMPACT ANALYSIS for changes to: {changed}")
        lines.append("=" * 50)
        lines.append("")
 
        if downstream_count == 0:
            lines.append("SAFE: This table has no downstream dependents.")
            lines.append("Changes will not cascade to any other tables.")
        else:
            lines.append(f"WARNING: {downstream_count} table(s) will be affected!")
            lines.append(f"Schemas impacted: {', '.join(schemas)}")
            lines.append("")
 
            # Direct impacts
            downstream = report.get("downstream", [])
            direct = [d for d in downstream if d.get("impact_type") == "direct"]
            transitive = [d for d in downstream if d.get("impact_type") == "transitive"]
 
            if direct:
                lines.append("DIRECTLY AFFECTED (will break immediately):")
                for d in direct:
                    lines.append(f"  - {d['table_full_name']} (schema: {d['schema']}, score: {d['impact_score']})")
 
            if transitive:
                lines.append("")
                lines.append("CASCADING EFFECTS (will break because their sources break):")
                for t in transitive:
                    path_str = " -> ".join(t.get("path", []))
                    lines.append(f"  - {t['table_full_name']} (via: {path_str})")
 
        lines.append("")
        lines.append(f"Upstream dependencies: {upstream_count} table(s) feed into '{changed}'.")
 
        return "\n".join(lines)
 
 
class OllamaExplainer:
    """
    Uses Ollama (local, open-source) to run Mistral LLM.
    Requires: pip install requests + ollama installed locally.
    """
 
    def __init__(self, base_url: str = "http://localhost:11434", model: str = "mistral"):
        self.base_url = base_url
        self.model = model
 
    def _call_ollama(self, prompt: str) -> str:
        """Call the local Ollama API."""
        import requests
        try:
            response = requests.post(
                f"{self.base_url}/api/generate",
                json={
                    "model": self.model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {"temperature": 0.2},
                },
                timeout=60,
            )
            response.raise_for_status()
            return response.json().get("response", "No response from LLM.")
        except requests.exceptions.ConnectionError:
            return "[Ollama is not running. Start it with: ollama serve]"
        except Exception as e:
            return f"[LLM Error: {e}]"
 
    def explain_sql(self, sql: str, source_tables: List[str], target_table: str) -> str:
        prompt = f"""You are a data engineering expert. Explain this SQL transformation
in plain English for a business analyst. Be concise.
 
Source tables: {', '.join(source_tables)}
Target table: {target_table}
 
SQL:
{sql}
 
Explain:
1. What data is being read
2. What transformations are applied
3. What the output contains
4. Any data quality rules
"""
        return self._call_ollama(prompt)
 
    def explain_impact(self, report: Dict) -> str:
        prompt = f"""Given this impact analysis report, provide a clear 5-sentence summary
for a non-technical stakeholder. Focus on: what's at risk, which schemas are affected,
and what to check before making changes.
 
Report:
{json.dumps(report, indent=2, default=str)}
 
Summary:"""
        return self._call_ollama(prompt)
 
 
# ── Factory ────────────────────────────────────────────────────
 
def get_explainer(use_ollama: bool = False, **kwargs):
    """
    Returns the appropriate explainer.
    Default: TemplateExplainer (no setup needed).
    Optional: OllamaExplainer (requires local Ollama installation).
    """
    if use_ollama:
        return OllamaExplainer(**kwargs)
    return TemplateExplainer()