-- ============================================================
-- SQL TRANSFORMATION DEFINITIONS
-- These define the data pipeline and table dependencies
-- Each file = one transformation = one edge in the lineage graph
-- ============================================================
 
-- ============================================================
-- LAYER: BRONZE -> SILVER
-- ============================================================
 
-- Transform ID: T001
-- Target: silver.clean_members
-- Sources: bronze.raw_members
-- Description: Clean and standardize member data
 
CREATE OR REPLACE TABLE silver.clean_members AS
SELECT
    member_id,
    UPPER(TRIM(first_name))         AS first_name,
    UPPER(TRIM(last_name))          AS last_name,
    date_of_birth,
    FLOOR((JULIANDAY('now') - JULIANDAY(date_of_birth)) / 365.25) AS age,
    CASE
        WHEN gender = 'M' THEN 'Male'
        WHEN gender = 'F' THEN 'Female'
        ELSE 'Unknown'
    END                              AS gender,
    UPPER(state)                     AS state,
    zip_code,
    plan_id,
    enrollment_date,
    termination_date,
    CASE
        WHEN is_active = 1 THEN 'Active'
        ELSE 'Terminated'
    END                              AS enrollment_status,
    DATE('now')                      AS etl_load_date
FROM bronze.raw_members
WHERE member_id IS NOT NULL
  AND date_of_birth IS NOT NULL;
 
 
-- ============================================================
-- Transform ID: T002
-- Target: silver.clean_claims
-- Sources: bronze.raw_claims, silver.clean_members
-- Description: Clean claims and join with member info
 
CREATE OR REPLACE TABLE silver.clean_claims AS
SELECT
    c.claim_id,
    c.member_id,
    m.first_name                     AS member_first_name,
    m.last_name                      AS member_last_name,
    m.state                          AS member_state,
    m.plan_id,
    c.provider_id,
    c.service_date,
    c.claim_type,
    c.diagnosis_code,
    c.procedure_code,
    CAST(c.billed_amount AS REAL)    AS billed_amount,
    CAST(c.allowed_amount AS REAL)   AS allowed_amount,
    CAST(c.paid_amount AS REAL)      AS paid_amount,
    c.billed_amount - c.paid_amount  AS member_responsibility,
    c.status                         AS claim_status,
    c.submitted_date,
    JULIANDAY(c.submitted_date) - JULIANDAY(c.service_date) AS days_to_submit,
    DATE('now')                      AS etl_load_date
FROM bronze.raw_claims c
LEFT JOIN silver.clean_members m
    ON c.member_id = m.member_id
WHERE c.claim_id IS NOT NULL;
 
 
-- ============================================================
-- Transform ID: T003
-- Target: silver.clean_providers
-- Sources: bronze.raw_providers
-- Description: Clean and standardize provider data
 
CREATE OR REPLACE TABLE silver.clean_providers AS
SELECT
    provider_id,
    UPPER(TRIM(provider_name))       AS provider_name,
    specialty,
    npi_number,
    tax_id,
    UPPER(TRIM(city))                AS city,
    UPPER(TRIM(state))               AS state,
    zip_code,
    CASE
        WHEN network_status = 'in_network'  THEN 'In-Network'
        WHEN network_status = 'out_of_network' THEN 'Out-of-Network'
        ELSE 'Unknown'
    END                              AS network_status,
    effective_date,
    DATE('now')                      AS etl_load_date
FROM bronze.raw_providers
WHERE provider_id IS NOT NULL;
 
 
-- ============================================================
-- Transform ID: T004
-- Target: silver.enriched_claims
-- Sources: silver.clean_claims, silver.clean_providers, bronze.ref_diagnosis
-- Description: Enrich claims with provider and diagnosis details
 
CREATE OR REPLACE TABLE silver.enriched_claims AS
SELECT
    cc.claim_id,
    cc.member_id,
    cc.member_first_name,
    cc.member_last_name,
    cc.member_state,
    cc.plan_id,
    cc.provider_id,
    cp.provider_name,
    cp.specialty                     AS provider_specialty,
    cp.network_status                AS provider_network_status,
    cc.service_date,
    cc.claim_type,
    cc.diagnosis_code,
    rd.diagnosis_description,
    rd.category                      AS diagnosis_category,
    rd.chronic_flag,
    cc.procedure_code,
    cc.billed_amount,
    cc.allowed_amount,
    cc.paid_amount,
    cc.member_responsibility,
    cc.claim_status,
    cc.submitted_date,
    cc.days_to_submit,
    DATE('now')                      AS etl_load_date
FROM silver.clean_claims cc
LEFT JOIN silver.clean_providers cp
    ON cc.provider_id = cp.provider_id
LEFT JOIN bronze.ref_diagnosis rd
    ON cc.diagnosis_code = rd.diagnosis_code;
 
 
-- ============================================================
-- LAYER: SILVER -> GOLD
-- ============================================================
 
-- Transform ID: T005
-- Target: gold.claims_summary
-- Sources: silver.enriched_claims
-- Description: Aggregate claims by member and month
 
CREATE OR REPLACE TABLE gold.claims_summary AS
SELECT
    member_id,
    member_first_name,
    member_last_name,
    member_state,
    plan_id,
    SUBSTR(service_date, 1, 7)       AS service_month,
    claim_type,
    COUNT(*)                         AS total_claims,
    SUM(billed_amount)               AS total_billed,
    SUM(allowed_amount)              AS total_allowed,
    SUM(paid_amount)                 AS total_paid,
    SUM(member_responsibility)       AS total_member_cost,
    AVG(paid_amount)                 AS avg_paid_per_claim,
    COUNT(DISTINCT provider_id)      AS unique_providers,
    COUNT(DISTINCT diagnosis_code)   AS unique_diagnoses,
    DATE('now')                      AS etl_load_date
FROM silver.enriched_claims
GROUP BY
    member_id, member_first_name, member_last_name,
    member_state, plan_id,
    SUBSTR(service_date, 1, 7),
    claim_type;
 
 
-- ============================================================
-- Transform ID: T006
-- Target: gold.provider_performance
-- Sources: silver.enriched_claims
-- Description: Provider-level performance metrics
 
CREATE OR REPLACE TABLE gold.provider_performance AS
SELECT
    provider_id,
    provider_name,
    provider_specialty,
    provider_network_status,
    COUNT(DISTINCT member_id)        AS total_patients,
    COUNT(*)                         AS total_claims,
    SUM(billed_amount)               AS total_billed,
    SUM(paid_amount)                 AS total_paid,
    AVG(paid_amount)                 AS avg_paid_per_claim,
    SUM(paid_amount) / SUM(billed_amount) AS payment_ratio,
    SUM(CASE WHEN claim_status = 'denied' THEN 1 ELSE 0 END) AS denied_claims,
    CAST(SUM(CASE WHEN claim_status = 'denied' THEN 1 ELSE 0 END) AS REAL)
        / COUNT(*) * 100             AS denial_rate_pct,
    AVG(days_to_submit)              AS avg_days_to_submit,
    COUNT(DISTINCT diagnosis_code)   AS unique_diagnoses,
    DATE('now')                      AS etl_load_date
FROM silver.enriched_claims
GROUP BY
    provider_id, provider_name,
    provider_specialty, provider_network_status;
 
 
-- ============================================================
-- Transform ID: T007
-- Target: gold.member_risk_profile
-- Sources: silver.enriched_claims, silver.clean_members
-- Description: Member risk scoring based on chronic conditions and spend
 
CREATE OR REPLACE TABLE gold.member_risk_profile AS
SELECT
    m.member_id,
    m.first_name,
    m.last_name,
    m.age,
    m.state,
    m.plan_id,
    m.enrollment_status,
    COUNT(DISTINCT ec.claim_id)      AS total_claims,
    SUM(ec.paid_amount)              AS total_cost,
    COUNT(DISTINCT ec.diagnosis_code) AS unique_conditions,
    SUM(ec.chronic_flag)             AS chronic_condition_count,
    CASE
        WHEN SUM(ec.chronic_flag) >= 3 THEN 'High'
        WHEN SUM(ec.chronic_flag) >= 1 THEN 'Medium'
        ELSE 'Low'
    END                              AS risk_level,
    CASE
        WHEN SUM(ec.paid_amount) > 1000 THEN 'High Utilizer'
        WHEN SUM(ec.paid_amount) > 500  THEN 'Medium Utilizer'
        ELSE 'Low Utilizer'
    END                              AS utilization_tier,
    DATE('now')                      AS etl_load_date
FROM silver.clean_members m
LEFT JOIN silver.enriched_claims ec
    ON m.member_id = ec.member_id
GROUP BY
    m.member_id, m.first_name, m.last_name,
    m.age, m.state, m.plan_id, m.enrollment_status;