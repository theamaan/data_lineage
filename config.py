"""
Configuration for the Data Lineage & Impact Analysis project.
All open-source. No premium services required.
"""
import os
 
# ── Project paths ──────────────────────────────────────────────
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR     = os.path.join(PROJECT_ROOT, "data")
SQL_DIR      = os.path.join(PROJECT_ROOT, "sql")
DB_PATH      = os.path.join(PROJECT_ROOT, "lineage.db")       # SQLite metadata store
 
# ── Table registry ─────────────────────────────────────────────
# Maps logical table names to their CSV source files (bronze layer)
BRONZE_TABLES = {
    "bronze.raw_members":   os.path.join(DATA_DIR, "raw_members.csv"),
    "bronze.raw_claims":    os.path.join(DATA_DIR, "raw_claims.csv"),
    "bronze.raw_providers": os.path.join(DATA_DIR, "raw_providers.csv"),
    "bronze.ref_diagnosis": os.path.join(DATA_DIR, "ref_diagnosis.csv"),
}
 
# ── SQL transformations file ───────────────────────────────────
TRANSFORMATIONS_SQL = os.path.join(SQL_DIR, "transformations.sql")
 
# ── AI Explainer config (open-source: Ollama + Mistral) ───────
# Install Ollama from https://ollama.ai  then run: ollama pull mistral
OLLAMA_ENABLED  = False                  # Set True once Ollama is installed
OLLAMA_BASE_URL = "http://localhost:11434"
OLLAMA_MODEL    = "mistral"              # Free, open-source LLM
 
# ── Impact analysis defaults ──────────────────────────────────
MAX_TRAVERSAL_DEPTH = 10