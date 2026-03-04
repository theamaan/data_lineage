# Data Lineage & Impact Analysis
 
**100% Open-Source** — No Databricks Premium, no paid APIs, no license keys.
 
## What This Does
 
You have tables that depend on each other:
```
raw_members ──► clean_members ──► enriched_claims ──► claims_summary
raw_claims  ──► clean_claims  ──┘                 └──► provider_performance
raw_providers ─► clean_providers ┘                 └──► member_risk_profile
```
 
**This tool answers:**
- If I change `raw_claims`, what tables break? → **Impact Analysis**
- How bad is the damage? → **Impact Score** (1.0 = immediate, 0.5 = cascading)
- Which schemas/layers are affected? → **Schema mapping**
- What does each SQL transformation actually do? → **AI Explanation**
- Which exact columns flow where? → **Column-level lineage**
 
---
 
## Tech Stack (All Free)
 
| Component | Tool | Why |
|-----------|------|-----|
| SQL Parsing | sqlglot | Extracts table/column lineage from SQL |
| Graph Engine | NetworkX | In-memory graph traversal, BFS, scoring |
| Metadata Store | SQLite | Persists lineage data — no database server needed |
| Dashboard | Streamlit | Interactive web UI |
| Visualization | Graphviz | DAG diagrams of table dependencies |
| AI Explainer | Ollama + Mistral | Local LLM (optional, runs on your machine) |
| Data Handling | Pandas | CSV loading, data frames |
 
---
 
## Quick Start (Step by Step)
 
### Step 1: Install Python dependencies
 
```bash
cd data_lineage
pip install -r requirements.txt
```
 
### Step 2: Install Graphviz system package
 
**Windows:**
```bash
# Download from: https://graphviz.org/download/
# Or use chocolatey:
choco install graphviz
```
 
**Mac:**
```bash
brew install graphviz
```
 
**Linux:**
```bash
sudo apt-get install graphviz
```
 
### Step 3: Run the main script
 
```bash
python main.py
```
 
This will:
1. Parse all SQL transformations from `sql/transformations.sql`
2. Build the lineage graph (stored in `lineage.db`)
3. Run impact analysis on every bronze table
4. Print results to the terminal
 
### Step 4: Run with data loaded
 
```bash
python main.py --load-data
```
 
This also loads the CSV files into SQLite so you can verify the data.
 
### Step 5: Analyze a specific table
 
```bash
python main.py --table silver.enriched_claims
```
 
### Step 6: Launch the dashboard
 
```bash
streamlit run dashboard.py
```
 
Opens a web browser with:
- **Overview** — all tables, dependencies, metrics
- **Lineage Graph** — visual DAG diagram
- **Impact Analysis** — pick a table, see what breaks
- **Column Lineage** — column-to-column mapping
- **SQL Explorer** — view SQL + plain-English explanation
 
### Step 7 (Optional): Enable AI Explanations
 
```bash
# Install Ollama (free, local, open-source)
# Download from: https://ollama.ai
 
# Pull the Mistral model (free, ~4GB)
ollama pull mistral
 
# Start the server
ollama serve
```
 
Then edit `config.py` and set:
```python
OLLAMA_ENABLED = True
```
 
---
 
## Project Structure
 
```
data_lineage/
├── config.py                  # All configuration in one place
├── main.py                    # Command-line entry point
├── dashboard.py               # Streamlit web dashboard
├── requirements.txt           # Python dependencies
├── lineage.db                 # SQLite metadata (auto-generated)
│
├── data/                      # Raw sample data
│   ├── raw_members.csv        # 20 member records
│   ├── raw_claims.csv         # 30 claim records
│   ├── raw_providers.csv      # 8 provider records
│   └── ref_diagnosis.csv      # 10 diagnosis codes
│
├── sql/
│   └── transformations.sql    # 7 SQL transformations (bronze→silver→gold)
│
└── src/
    ├── __init__.py
    ├── lineage_extractor.py   # Parses SQL → table & column lineage
    ├── graph_builder.py       # Builds NetworkX graph + SQLite persistence
    ├── impact_analyzer.py     # BFS traversal, scoring, risk assessment
    ├── ai_explainer.py        # Template + Ollama AI explanations
    └── data_loader.py         # Loads CSVs into SQLite for testing
```
 
---
 
## Data Pipeline (What We're Tracking)
 
### Bronze Layer (Raw)
| Table | Rows | Description |
|-------|------|-------------|
| raw_members | 20 | Member enrollment data |
| raw_claims | 30 | Healthcare claims |
| raw_providers | 8 | Provider directory |
| ref_diagnosis | 10 | Diagnosis code reference |
 
### Silver Layer (Cleaned)
| Table | Sources | Description |
|-------|---------|-------------|
| clean_members | raw_members | Standardized names, ages, status |
| clean_claims | raw_claims + clean_members | Claims joined with member info |
| clean_providers | raw_providers | Standardized provider data |
| enriched_claims | clean_claims + clean_providers + ref_diagnosis | Fully enriched claims |
 
### Gold Layer (Aggregated)
| Table | Sources | Description |
|-------|---------|-------------|
| claims_summary | enriched_claims | Monthly claims by member |
| provider_performance | enriched_claims | Provider metrics & denial rates |
| member_risk_profile | enriched_claims + clean_members | Risk scoring per member |
 
---
 
## Impact Score Explained
 
When you change a table, we calculate how "badly" each dependent table is affected:
 
| Depth | Score | Meaning |
|-------|-------|---------|
| 1 | 1.000 | **Direct dependent** — breaks immediately |
| 2 | 0.500 | **Transitive** — breaks because its source breaks |
| 3 | 0.333 | **Cascade** — 3 hops away, still affected |
| 4 | 0.250 | **Distant** — 4 hops, lower urgency |
 
**Example:** If you change `bronze.raw_claims`:
- `silver.clean_claims` → score 1.0 (direct)
- `silver.enriched_claims` → score 0.5 (transitive via clean_claims)
- `gold.claims_summary` → score 0.333 (3 hops)
- `gold.provider_performance` → score 0.333 (3 hops)
- `gold.member_risk_profile` → score 0.333 (3 hops)
 
---
 
## Adding Your Own Tables
 
1. Add your SQL transformation to `sql/transformations.sql`
2. Follow the pattern:
   ```sql
   CREATE OR REPLACE TABLE schema.table_name AS
   SELECT ...
   FROM source_table
   JOIN other_table ON ...
   ```
3. Re-run `python main.py` — lineage is auto-detected!
 
Download
Source Code Source code packages for the latest stable and development versions of Graphviz are available, along with instructions for anonymous access to the sources using Git.
Executable Packages...