-- ================================================================
-- IT Service Analytics Platform - Snowflake Setup Script
-- ================================================================
-- PURPOSE: Run these commands in your Snowflake SQL Worksheet
--          to set up the entire database, tables, and views.
--
-- HOW TO USE:
--   1. Log in at https://app.snowflake.com
--   2. Click "Projects" → "Worksheets" → "+ Worksheet"
--   3. Paste this entire file and click "Run All"
-- ================================================================


-- ================================================================
-- SECTION 1: DATABASE & SCHEMA SETUP
-- ================================================================

-- Create a dedicated database for this project
CREATE DATABASE IF NOT EXISTS ITANALYTICS_DB
    DATA_RETENTION_TIME_IN_DAYS = 7  -- Keep 7 days of time-travel history
    COMMENT = 'IT Service Analytics Platform - Incident Intelligence';

-- Create schema to organize tables
CREATE SCHEMA IF NOT EXISTS ITANALYTICS_DB.INCIDENTS
    COMMENT = 'ServiceNow incident data loaded via ETL pipeline';

-- Switch context to our new database and schema
USE DATABASE ITANALYTICS_DB;
USE SCHEMA INCIDENTS;


-- ================================================================
-- SECTION 2: WAREHOUSE SETUP
-- ================================================================
-- A virtual warehouse is Snowflake's compute resource
-- We use X-SMALL for this project to stay in the free tier

CREATE WAREHOUSE IF NOT EXISTS COMPUTE_WH
    WAREHOUSE_SIZE = 'X-SMALL'
    AUTO_SUSPEND = 60           -- Suspend after 60 seconds of inactivity (saves credits)
    AUTO_RESUME = TRUE          -- Automatically wake up when queries run
    COMMENT = 'Default compute for IT Analytics ETL and queries';

USE WAREHOUSE COMPUTE_WH;


-- ================================================================
-- SECTION 3: FACT TABLE
-- ================================================================
-- This is our main fact table - one row per IT incident

CREATE TABLE IF NOT EXISTS ITANALYTICS_DB.INCIDENTS.FACT_INCIDENTS (
    
    -- ── Identifiers ──────────────────────────────────────────────
    INCIDENT_ID         VARCHAR(50)     NOT NULL,
    INCIDENT_NUMBER     VARCHAR(20)     NOT NULL,
    
    -- ── Descriptive Fields ───────────────────────────────────────
    SHORT_DESCRIPTION   VARCHAR(500),
    DESCRIPTION         VARCHAR(2000),
    RESOLUTION_NOTES    VARCHAR(2000),
    CATEGORY            VARCHAR(100),
    
    -- ── Priority & Severity ──────────────────────────────────────
    -- priority_num: 1=Critical, 2=High, 3=Moderate, 4=Low, 5=Planning
    PRIORITY_NUM        INTEGER,
    PRIORITY_LABEL      VARCHAR(20),
    PRIORITY_RAW        VARCHAR(50),
    IMPACT_RAW          VARCHAR(50),
    URGENCY_RAW         VARCHAR(50),
    
    -- ── Status ───────────────────────────────────────────────────
    STATE               VARCHAR(50),
    IS_RESOLVED         BOOLEAN,
    IS_OPEN             BOOLEAN,
    IS_CRITICAL         BOOLEAN,     -- TRUE if priority = 1 (Critical)
    
    -- ── Assignment ───────────────────────────────────────────────
    ASSIGNED_TO         VARCHAR(200),
    ASSIGNMENT_GROUP    VARCHAR(200),
    CALLER_ID           VARCHAR(200),
    LOCATION            VARCHAR(200),
    
    -- ── Timestamps ───────────────────────────────────────────────
    OPENED_AT           TIMESTAMP_TZ,
    RESOLVED_AT         TIMESTAMP_TZ,
    CLOSED_AT           TIMESTAMP_TZ,
    
    -- ── Date Dimensions ──────────────────────────────────────────
    -- These make time-based queries much faster
    OPENED_YEAR         INTEGER,
    OPENED_MONTH        INTEGER,
    OPENED_DAY          INTEGER,
    OPENED_WEEKDAY      VARCHAR(10),    -- Monday, Tuesday, etc.
    OPENED_HOUR         INTEGER,        -- 0-23
    
    -- ── SLA & Performance ────────────────────────────────────────
    RESOLUTION_HOURS    FLOAT,          -- Actual resolution time
    SLA_THRESHOLD_HOURS INTEGER,        -- Target resolution time for this priority
    SLA_BREACHED        BOOLEAN,        -- TRUE if resolved after SLA threshold
    
    -- ── Pipeline Metadata ────────────────────────────────────────
    PIPELINE_SOURCE     VARCHAR(50),    -- 'MOCK' or 'SERVICENOW_API'
    PIPELINE_RUN_AT     TIMESTAMP_TZ,   -- When the ETL pipeline ran
    TRANSFORMED_AT      TIMESTAMP_TZ,   -- When data was transformed
    LOADED_AT           TIMESTAMP_TZ DEFAULT CURRENT_TIMESTAMP(),  -- When loaded to Snowflake
    
    -- ── Constraints ──────────────────────────────────────────────
    PRIMARY KEY (INCIDENT_ID)
)
CLUSTER BY (OPENED_YEAR, OPENED_MONTH, PRIORITY_NUM)  -- Optimize for time-based queries
COMMENT = 'IT incident fact table. Source: ServiceNow. Refreshed daily.';


-- ================================================================
-- SECTION 4: ANALYTICS VIEWS
-- ================================================================
-- Views are like saved SQL queries - no data stored, always fresh

-- View 1: Priority Summary
CREATE OR REPLACE VIEW V_PRIORITY_SUMMARY AS
SELECT
    PRIORITY_LABEL,
    PRIORITY_NUM,
    COUNT(*)                                                        AS TOTAL_INCIDENTS,
    SUM(CASE WHEN IS_RESOLVED THEN 1 ELSE 0 END)                   AS RESOLVED_COUNT,
    SUM(CASE WHEN IS_OPEN THEN 1 ELSE 0 END)                       AS OPEN_COUNT,
    ROUND(AVG(RESOLUTION_HOURS), 2)                                 AS AVG_RESOLUTION_HOURS,
    MAX(SLA_THRESHOLD_HOURS)                                        AS SLA_THRESHOLD_HOURS,
    SUM(CASE WHEN SLA_BREACHED THEN 1 ELSE 0 END)                  AS SLA_BREACH_COUNT,
    ROUND(
        SUM(CASE WHEN SLA_BREACHED THEN 1 ELSE 0 END) * 100.0 
        / NULLIF(SUM(CASE WHEN IS_RESOLVED THEN 1 ELSE 0 END), 0),
        1
    )                                                               AS SLA_BREACH_RATE_PCT
FROM FACT_INCIDENTS
GROUP BY PRIORITY_LABEL, PRIORITY_NUM
ORDER BY PRIORITY_NUM;

-- View 2: Team Performance
CREATE OR REPLACE VIEW V_TEAM_PERFORMANCE AS
SELECT
    ASSIGNMENT_GROUP                                                AS TEAM,
    COUNT(*)                                                        AS TOTAL_ASSIGNED,
    SUM(CASE WHEN IS_RESOLVED THEN 1 ELSE 0 END)                   AS RESOLVED,
    ROUND(
        SUM(CASE WHEN IS_RESOLVED THEN 1 ELSE 0 END) * 100.0 / COUNT(*),
        1
    )                                                               AS RESOLUTION_RATE_PCT,
    ROUND(AVG(RESOLUTION_HOURS), 2)                                 AS AVG_RESOLUTION_HRS,
    MIN(RESOLUTION_HOURS)                                           AS FASTEST_RESOLUTION_HRS,
    MAX(RESOLUTION_HOURS)                                           AS SLOWEST_RESOLUTION_HRS,
    SUM(CASE WHEN IS_CRITICAL THEN 1 ELSE 0 END)                   AS CRITICAL_INCIDENTS,
    SUM(CASE WHEN SLA_BREACHED THEN 1 ELSE 0 END)                  AS SLA_BREACHES
FROM FACT_INCIDENTS
GROUP BY ASSIGNMENT_GROUP
ORDER BY TOTAL_ASSIGNED DESC;

-- View 3: Monthly Trend
CREATE OR REPLACE VIEW V_MONTHLY_TREND AS
SELECT
    OPENED_YEAR                                                     AS YEAR,
    OPENED_MONTH                                                    AS MONTH,
    TO_VARCHAR(DATE_FROM_PARTS(OPENED_YEAR, OPENED_MONTH, 1), 'YYYY-MM') AS MONTH_LABEL,
    COUNT(*)                                                        AS TOTAL_INCIDENTS,
    SUM(CASE WHEN IS_CRITICAL THEN 1 ELSE 0 END)                   AS CRITICAL_INCIDENTS,
    SUM(CASE WHEN IS_RESOLVED THEN 1 ELSE 0 END)                   AS RESOLVED,
    ROUND(AVG(RESOLUTION_HOURS), 2)                                 AS AVG_RESOLUTION_HRS,
    SUM(CASE WHEN SLA_BREACHED THEN 1 ELSE 0 END)                  AS SLA_BREACHES
FROM FACT_INCIDENTS
WHERE OPENED_YEAR IS NOT NULL AND OPENED_MONTH IS NOT NULL
GROUP BY OPENED_YEAR, OPENED_MONTH
ORDER BY OPENED_YEAR, OPENED_MONTH;

-- View 4: Category Analysis
CREATE OR REPLACE VIEW V_CATEGORY_ANALYSIS AS
SELECT
    CATEGORY,
    COUNT(*)                                                        AS TOTAL,
    SUM(CASE WHEN IS_CRITICAL THEN 1 ELSE 0 END)                   AS CRITICAL,
    ROUND(AVG(RESOLUTION_HOURS), 2)                                 AS AVG_RESOLUTION_HRS,
    SUM(CASE WHEN SLA_BREACHED THEN 1 ELSE 0 END)                  AS SLA_BREACHES,
    LISTAGG(DISTINCT ASSIGNMENT_GROUP, ', ')                        AS HANDLING_TEAMS
FROM FACT_INCIDENTS
GROUP BY CATEGORY
ORDER BY TOTAL DESC;


-- ================================================================
-- SECTION 5: VERIFICATION QUERIES
-- ================================================================
-- Run these to confirm everything loaded correctly

-- 5.1: Count all records
SELECT 
    'Total Records' AS metric, 
    COUNT(*)::VARCHAR AS value 
FROM FACT_INCIDENTS

UNION ALL

SELECT 'Resolved', SUM(CASE WHEN IS_RESOLVED THEN 1 ELSE 0 END)::VARCHAR FROM FACT_INCIDENTS
UNION ALL
SELECT 'Critical', SUM(CASE WHEN IS_CRITICAL THEN 1 ELSE 0 END)::VARCHAR FROM FACT_INCIDENTS
UNION ALL
SELECT 'SLA Breaches', SUM(CASE WHEN SLA_BREACHED THEN 1 ELSE 0 END)::VARCHAR FROM FACT_INCIDENTS;

-- 5.2: Priority breakdown
SELECT * FROM V_PRIORITY_SUMMARY;

-- 5.3: Team performance
SELECT * FROM V_TEAM_PERFORMANCE;

-- 5.4: Sample records
SELECT 
    INCIDENT_NUMBER,
    SHORT_DESCRIPTION,
    PRIORITY_LABEL,
    STATE,
    RESOLUTION_HOURS,
    SLA_BREACHED
FROM FACT_INCIDENTS
ORDER BY OPENED_AT DESC
LIMIT 10;


-- ================================================================
-- SECTION 6: USEFUL ANALYTICAL QUERIES
-- ================================================================

-- Q1: What categories have the worst SLA performance?
SELECT
    CATEGORY,
    COUNT(*) AS TOTAL,
    ROUND(AVG(RESOLUTION_HOURS), 1) AS AVG_HOURS,
    SUM(CASE WHEN SLA_BREACHED THEN 1 ELSE 0 END) AS BREACHES
FROM FACT_INCIDENTS
WHERE IS_RESOLVED = TRUE
GROUP BY CATEGORY
ORDER BY BREACHES DESC;

-- Q2: Which day of the week has the most critical incidents?
SELECT
    OPENED_WEEKDAY,
    COUNT(*) AS INCIDENTS,
    SUM(CASE WHEN IS_CRITICAL THEN 1 ELSE 0 END) AS CRITICAL
FROM FACT_INCIDENTS
GROUP BY OPENED_WEEKDAY
ORDER BY 
    CASE OPENED_WEEKDAY 
        WHEN 'Monday' THEN 1 WHEN 'Tuesday' THEN 2 WHEN 'Wednesday' THEN 3
        WHEN 'Thursday' THEN 4 WHEN 'Friday' THEN 5 
        WHEN 'Saturday' THEN 6 WHEN 'Sunday' THEN 7 
    END;

-- Q3: Agent performance ranking
SELECT
    ASSIGNED_TO,
    COUNT(*) AS TOTAL_ASSIGNED,
    ROUND(AVG(RESOLUTION_HOURS), 1) AS AVG_RESOLUTION_HRS,
    SUM(CASE WHEN SLA_BREACHED THEN 1 ELSE 0 END) AS SLA_BREACHES
FROM FACT_INCIDENTS
WHERE IS_RESOLVED = TRUE
GROUP BY ASSIGNED_TO
ORDER BY AVG_RESOLUTION_HRS ASC;
