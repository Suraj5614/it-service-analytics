"""
STEP 4: Load Transformed Data into Snowflake
=============================================
This script loads the cleaned CSV data into Snowflake.

Two modes:
  SIMULATE_SNOWFLAKE = True  → Prints what SQL would run (safe, no account needed)
  SIMULATE_SNOWFLAKE = False → Actually connects to Snowflake and loads data

Run: python etl/step4_load_to_snowflake.py
Input: data/processed/incidents_transformed.csv
Output: Snowflake table ITANALYTICS_DB.INCIDENTS.FACT_INCIDENTS
"""

import os
import csv
import json
import logging
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# ─────────────────────────────────────────────
# CONFIGURATION
# ─────────────────────────────────────────────

# Set to True to safely preview without a real Snowflake account
SIMULATE_SNOWFLAKE = os.getenv("SIMULATE_SNOWFLAKE", "true").lower() == "true"

# Snowflake connection settings (add to .env file)
SNOW_ACCOUNT   = os.getenv("SNOWFLAKE_ACCOUNT", "your_account.us-east-1")
SNOW_USER      = os.getenv("SNOWFLAKE_USER", "your_username")
SNOW_PASSWORD  = os.getenv("SNOWFLAKE_PASSWORD", "your_password")
SNOW_DATABASE  = os.getenv("SNOWFLAKE_DATABASE", "ITANALYTICS_DB")
SNOW_SCHEMA    = os.getenv("SNOWFLAKE_SCHEMA", "INCIDENTS")
SNOW_WAREHOUSE = os.getenv("SNOWFLAKE_WAREHOUSE", "COMPUTE_WH")
SNOW_ROLE      = os.getenv("SNOWFLAKE_ROLE", "SYSADMIN")

TABLE_NAME = "FACT_INCIDENTS"
FULL_TABLE = f"{SNOW_DATABASE}.{SNOW_SCHEMA}.{TABLE_NAME}"

# File paths
PROJECT_ROOT = Path(__file__).parent.parent
INPUT_CSV = PROJECT_ROOT / "data" / "processed" / "incidents_transformed.csv"
STAGING_SQL = PROJECT_ROOT / "data" / "processed" / "snowflake_insert.sql"

# ─────────────────────────────────────────────
# LOGGING SETUP
# ─────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────
# SQL GENERATION
# ─────────────────────────────────────────────

CREATE_TABLE_SQL = f"""
-- ============================================================
-- Create the FACT_INCIDENTS table in Snowflake
-- Run this ONCE to set up the table
-- ============================================================
CREATE DATABASE IF NOT EXISTS {SNOW_DATABASE};
CREATE SCHEMA IF NOT EXISTS {SNOW_DATABASE}.{SNOW_SCHEMA};

CREATE TABLE IF NOT EXISTS {FULL_TABLE} (
    -- Identifiers
    INCIDENT_ID         VARCHAR(50)     NOT NULL,
    INCIDENT_NUMBER     VARCHAR(20)     NOT NULL,
    
    -- Description
    SHORT_DESCRIPTION   VARCHAR(500),
    CATEGORY            VARCHAR(100),
    DESCRIPTION         VARCHAR(2000),
    RESOLUTION_NOTES    VARCHAR(2000),
    
    -- Priority & Severity
    PRIORITY_NUM        INTEGER,
    PRIORITY_LABEL      VARCHAR(20),
    PRIORITY_RAW        VARCHAR(50),
    IMPACT_RAW          VARCHAR(50),
    URGENCY_RAW         VARCHAR(50),
    
    -- Status
    STATE               VARCHAR(50),
    IS_RESOLVED         BOOLEAN,
    IS_OPEN             BOOLEAN,
    IS_CRITICAL         BOOLEAN,
    
    -- Assignment
    ASSIGNED_TO         VARCHAR(200),
    ASSIGNMENT_GROUP    VARCHAR(200),
    CALLER_ID           VARCHAR(200),
    LOCATION            VARCHAR(200),
    
    -- Timestamps
    OPENED_AT           TIMESTAMP_TZ,
    RESOLVED_AT         TIMESTAMP_TZ,
    CLOSED_AT           TIMESTAMP_TZ,
    
    -- Date Dimensions (for easy filtering)
    OPENED_YEAR         INTEGER,
    OPENED_MONTH        INTEGER,
    OPENED_DAY          INTEGER,
    OPENED_WEEKDAY      VARCHAR(10),
    OPENED_HOUR         INTEGER,
    
    -- SLA & Performance
    RESOLUTION_HOURS    FLOAT,
    SLA_THRESHOLD_HOURS INTEGER,
    SLA_BREACHED        BOOLEAN,
    
    -- Pipeline metadata
    PIPELINE_SOURCE     VARCHAR(50),
    PIPELINE_RUN_AT     TIMESTAMP_TZ,
    TRANSFORMED_AT      TIMESTAMP_TZ,
    LOADED_AT           TIMESTAMP_TZ DEFAULT CURRENT_TIMESTAMP(),
    
    -- Constraints
    PRIMARY KEY (INCIDENT_ID)
);

COMMENT ON TABLE {FULL_TABLE} IS 
    'IT Service Analytics - Incident fact table. 
     Source: ServiceNow via Python ETL pipeline.
     Refresh: Daily batch via AWS Lambda.';
"""


def generate_insert_sql(rows: list[dict]) -> str:
    """Generate MERGE (upsert) SQL for Snowflake to avoid duplicates."""
    
    def sql_val(val):
        """Convert Python value to SQL-safe string."""
        if val is None or val == "":
            return "NULL"
        if isinstance(val, bool):
            return str(val).upper()
        if isinstance(val, (int, float)):
            return str(val)
        # Escape single quotes in strings
        escaped = str(val).replace("'", "''")
        return f"'{escaped}'"
    
    value_rows = []
    for row in rows:
        vals = ", ".join([
            sql_val(row.get("incident_id")),
            sql_val(row.get("incident_number")),
            sql_val(row.get("short_description")),
            sql_val(row.get("category")),
            sql_val(row.get("description")),
            sql_val(row.get("resolution_notes")),
            sql_val(row.get("priority_num")),
            sql_val(row.get("priority_label")),
            sql_val(row.get("priority_raw")),
            sql_val(row.get("impact_raw")),
            sql_val(row.get("urgency_raw")),
            sql_val(row.get("state")),
            sql_val(row.get("is_resolved")),
            sql_val(row.get("is_open")),
            sql_val(row.get("is_critical")),
            sql_val(row.get("assigned_to")),
            sql_val(row.get("assignment_group")),
            sql_val(row.get("caller_id")),
            sql_val(row.get("location")),
            sql_val(row.get("opened_at")),
            sql_val(row.get("resolved_at")),
            sql_val(row.get("closed_at")),
            sql_val(row.get("opened_year")),
            sql_val(row.get("opened_month")),
            sql_val(row.get("opened_day")),
            sql_val(row.get("opened_weekday")),
            sql_val(row.get("opened_hour")),
            sql_val(row.get("resolution_hours")),
            sql_val(row.get("sla_threshold_hours")),
            sql_val(row.get("sla_breached")),
            sql_val(row.get("pipeline_source")),
            sql_val(row.get("pipeline_run_at")),
            sql_val(row.get("transformed_at")),
        ])
        value_rows.append(f"  ({vals})")
    
    columns = (
        "INCIDENT_ID, INCIDENT_NUMBER, SHORT_DESCRIPTION, CATEGORY, "
        "DESCRIPTION, RESOLUTION_NOTES, "
        "PRIORITY_NUM, PRIORITY_LABEL, PRIORITY_RAW, IMPACT_RAW, URGENCY_RAW, "
        "STATE, IS_RESOLVED, IS_OPEN, IS_CRITICAL, "
        "ASSIGNED_TO, ASSIGNMENT_GROUP, CALLER_ID, LOCATION, "
        "OPENED_AT, RESOLVED_AT, CLOSED_AT, "
        "OPENED_YEAR, OPENED_MONTH, OPENED_DAY, OPENED_WEEKDAY, OPENED_HOUR, "
        "RESOLUTION_HOURS, SLA_THRESHOLD_HOURS, SLA_BREACHED, "
        "PIPELINE_SOURCE, PIPELINE_RUN_AT, TRANSFORMED_AT"
    )
    
    values_str = ",\n".join(value_rows)
    
    # MERGE = upsert (insert if new, update if exists)
    # This makes the pipeline idempotent - safe to re-run
    merge_sql = f"""
-- ============================================================
-- MERGE (Upsert) into FACT_INCIDENTS
-- Generated: {datetime.utcnow().isoformat()}Z
-- Records: {len(rows)}
-- ============================================================
MERGE INTO {FULL_TABLE} AS target
USING (
  SELECT * FROM VALUES
{values_str}
  AS source({columns})
) AS source
ON target.INCIDENT_ID = source.INCIDENT_ID
WHEN MATCHED THEN
  UPDATE SET
    target.STATE            = source.STATE,
    target.IS_RESOLVED      = source.IS_RESOLVED,
    target.IS_OPEN          = source.IS_OPEN,
    target.RESOLVED_AT      = source.RESOLVED_AT,
    target.CLOSED_AT        = source.CLOSED_AT,
    target.RESOLUTION_HOURS = source.RESOLUTION_HOURS,
    target.SLA_BREACHED     = source.SLA_BREACHED,
    target.RESOLUTION_NOTES = source.RESOLUTION_NOTES,
    target.ASSIGNED_TO      = source.ASSIGNED_TO,
    target.PIPELINE_RUN_AT  = source.PIPELINE_RUN_AT,
    target.TRANSFORMED_AT   = source.TRANSFORMED_AT,
    target.LOADED_AT        = CURRENT_TIMESTAMP()
WHEN NOT MATCHED THEN
  INSERT ({columns}, LOADED_AT)
  VALUES (source.{', source.'.join(columns.split(', '))}, CURRENT_TIMESTAMP());
"""
    return merge_sql


# ─────────────────────────────────────────────
# SNOWFLAKE LOADER
# ─────────────────────────────────────────────

def load_to_snowflake(rows: list[dict]):
    """Connect to Snowflake and execute the MERGE statement."""
    try:
        import snowflake.connector
    except ImportError:
        raise ImportError(
            "snowflake-connector-python not installed.\n"
            "Run: pip install snowflake-connector-python\n"
            "Or set SIMULATE_SNOWFLAKE=true in .env to skip real connection."
        )
    
    logger.info("❄️  Connecting to Snowflake...")
    logger.info(f"   Account   : {SNOW_ACCOUNT}")
    logger.info(f"   Database  : {SNOW_DATABASE}")
    logger.info(f"   Schema    : {SNOW_SCHEMA}")
    logger.info(f"   Warehouse : {SNOW_WAREHOUSE}")
    
    conn = snowflake.connector.connect(
        account=SNOW_ACCOUNT,
        user=SNOW_USER,
        password=SNOW_PASSWORD,
        database=SNOW_DATABASE,
        schema=SNOW_SCHEMA,
        warehouse=SNOW_WAREHOUSE,
        role=SNOW_ROLE,
        application="ITServiceAnalytics-ETL"
    )
    
    cursor = conn.cursor()
    
    try:
        # Set context
        cursor.execute(f"USE WAREHOUSE {SNOW_WAREHOUSE}")
        cursor.execute(f"USE DATABASE {SNOW_DATABASE}")
        cursor.execute(f"USE SCHEMA {SNOW_SCHEMA}")
        
        # Run the MERGE
        merge_sql = generate_insert_sql(rows)
        logger.info(f"🔄 Executing MERGE for {len(rows)} records...")
        cursor.execute(merge_sql)
        
        # Get results
        result = cursor.fetchone()
        logger.info(f"✅ MERGE complete!")
        if result:
            logger.info(f"   Rows inserted : {result[0] if result else 'N/A'}")
            logger.info(f"   Rows updated  : {result[1] if len(result) > 1 else 'N/A'}")
        
    finally:
        cursor.close()
        conn.close()
        logger.info("🔌 Snowflake connection closed.")


def simulate_load(rows: list[dict]):
    """Simulate Snowflake load by generating and saving SQL to file."""
    logger.info("🎭 [SIMULATION] Generating Snowflake SQL (not executing)...")
    
    # Generate the CREATE TABLE SQL
    setup_sql = CREATE_TABLE_SQL
    
    # Generate MERGE SQL
    merge_sql = generate_insert_sql(rows)
    
    full_sql = f"""
-- ============================================================
-- IT Service Analytics Platform - Snowflake Setup
-- Generated by ETL Pipeline (Simulation Mode)
-- ============================================================
-- INSTRUCTIONS:
--   1. Log in to your Snowflake account at snowflake.com
--   2. Open a SQL Worksheet
--   3. Copy and paste this entire file
--   4. Execute all statements
-- ============================================================

{setup_sql}

{merge_sql}

-- ── Verification Queries ──────────────────────────────────────
SELECT COUNT(*) AS TOTAL_RECORDS FROM {FULL_TABLE};

SELECT 
    PRIORITY_LABEL,
    COUNT(*) AS INCIDENT_COUNT,
    ROUND(AVG(RESOLUTION_HOURS), 2) AS AVG_RESOLUTION_HOURS,
    SUM(CASE WHEN SLA_BREACHED THEN 1 ELSE 0 END) AS SLA_BREACHES
FROM {FULL_TABLE}
GROUP BY PRIORITY_LABEL
ORDER BY MIN(PRIORITY_NUM);
"""
    
    with open(STAGING_SQL, "w") as f:
        f.write(full_sql)
    
    logger.info(f"💾 SQL saved to: {STAGING_SQL}")
    logger.info(f"   Open this file in Snowflake SQL Worksheet to execute manually.")
    
    # Preview first few records
    logger.info("─" * 60)
    logger.info("📋 Preview of first 3 records to be loaded:")
    for row in rows[:3]:
        logger.info(
            f"   [{row['incident_number']}] {row['short_description'][:50]} | "
            f"Priority: {row['priority_label']} | "
            f"State: {row['state']} | "
            f"Resolution: {row['resolution_hours']}h"
        )


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────

def main():
    logger.info("=" * 60)
    logger.info("  STEP 4: Loading Data into Snowflake")
    logger.info("=" * 60)
    
    # Validate input
    if not INPUT_CSV.exists():
        raise FileNotFoundError(
            f"❌ Input file not found: {INPUT_CSV}\n"
            "Run Step 3 first: python etl/step3_transform.py"
        )
    
    # Read CSV
    logger.info(f"📄 Reading transformed data from: {INPUT_CSV}")
    rows = []
    with open(INPUT_CSV, newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    
    logger.info(f"   Loaded {len(rows)} records from CSV")
    
    # Load or simulate
    if SIMULATE_SNOWFLAKE:
        logger.info("🎭 Mode: SIMULATION (no Snowflake account needed)")
        simulate_load(rows)
    else:
        logger.info("❄️  Mode: REAL Snowflake connection")
        load_to_snowflake(rows)
    
    logger.info("─" * 60)
    logger.info("✅ STEP 4 COMPLETE!")
    logger.info("─" * 60)
    logger.info("👉 Next step: python dashboard/app.py")


if __name__ == "__main__":
    main()
