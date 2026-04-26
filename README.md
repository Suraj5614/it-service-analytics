# 🖥️ IT Service Analytics & Incident Intelligence Platform

> A production-style data engineering project simulating an enterprise IT analytics pipeline.
> Built with **ServiceNow → AWS S3 → Python ETL → Snowflake → Streamlit Dashboard**.

[![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://python.org)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.40-red.svg)](https://streamlit.io)
[![Snowflake](https://img.shields.io/badge/Snowflake-Data%20Warehouse-29B5E8.svg)](https://snowflake.com)
[![AWS](https://img.shields.io/badge/AWS-S3%20%7C%20Lambda-FF9900.svg)](https://aws.amazon.com)

---

## 📌 Project Overview

This project demonstrates a **full end-to-end data engineering pipeline** for IT Service Management analytics. It ingests incident data from ServiceNow, stages it in AWS S3, transforms it with Python, loads it into Snowflake, and displays key metrics on a Streamlit dashboard.

**Key skills demonstrated:**
- REST API data extraction (ServiceNow Table API)
- Cloud storage with AWS S3 (partitioned object naming)
- ETL transformations with Python (data cleaning, SLA logic, derived columns)
- Data warehousing with Snowflake (MERGE/upsert, views, clustering)
- Dashboard development with Streamlit + Plotly
- Production patterns: idempotent pipelines, manifest files, simulation modes

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                     IT SERVICE ANALYTICS PIPELINE                   │
└─────────────────────────────────────────────────────────────────────┘

  ┌──────────────┐     ┌──────────────┐     ┌──────────────────────┐
  │  ServiceNow  │────▶│    AWS S3    │────▶│    Python ETL        │
  │  (Source)    │ API │  (Raw Store) │ ETL │    (Transform)       │
  │              │     │              │     │                      │
  │ Incidents DB │     │ Partitioned  │     │ • Parse priorities   │
  │ REST API     │     │ JSON files   │     │ • Calc resolution    │
  │ Table API    │     │ year/month/  │     │ • SLA breach check   │
  └──────────────┘     │ day/         │     │ • Normalize fields   │
                       └──────────────┘     └──────────┬───────────┘
                                                        │
                                                        ▼
  ┌──────────────┐     ┌──────────────────────────────────────────┐
  │  Streamlit   │◀────│              Snowflake                   │
  │  Dashboard   │ SQL │         Data Warehouse                   │
  │              │     │                                          │
  │ • KPI cards  │     │  ITANALYTICS_DB                         │
  │ • Charts     │     │  └── INCIDENTS                          │
  │ • SLA table  │     │      ├── FACT_INCIDENTS (main table)    │
  │ • Filters    │     │      ├── V_PRIORITY_SUMMARY (view)      │
  └──────────────┘     │      ├── V_TEAM_PERFORMANCE (view)      │
                       │      └── V_MONTHLY_TREND (view)         │
                       └──────────────────────────────────────────┘

  ┌──────────────────────────────────────────────────────────────────┐
  │  AWS Lambda (Optional)                                           │
  │  Trigger: EventBridge cron → daily at 2 AM UTC                  │
  │  Action: Runs full pipeline automatically                        │
  └──────────────────────────────────────────────────────────────────┘
```

## 📁 Folder Structure

```
it-service-analytics/
│
├── data/
│   ├── mock/
│   │   └── incidents.json          ← 20 realistic mock ServiceNow incidents
│   ├── raw/                        ← Step 1 output (API response)
│   ├── processed/                  ← Step 3 output (transformed CSV + JSON)
│   └── s3_simulation/              ← Step 2 output (local S3 mirror)
│
├── etl/
│   ├── step1_fetch_incidents.py    ← Fetch from ServiceNow or mock
│   ├── step2_upload_to_s3.py       ← Upload to S3 (or simulate locally)
│   ├── step3_transform.py          ← Clean, enrich, calculate metrics
│   ├── step4_load_to_snowflake.py  ← MERGE into Snowflake
│   └── run_pipeline.py             ← Runs all 4 steps in order
│
├── snowflake/
│   └── setup.sql                   ← Full Snowflake DDL + views + queries
│
├── aws/
│   ├── lambda_handler.py           ← AWS Lambda function code
│   └── setup_s3.py                 ← Script to create S3 bucket
│
├── dashboard/
│   └── app.py                      ← Streamlit dashboard
│
├── .env.example                    ← Template for credentials
├── .gitignore                      ← Excludes secrets and data
├── requirements.txt                ← Python dependencies
└── README.md                       ← This file
```

---

## ⚡ Quick Start (No Cloud Accounts Needed!)

### Step 1: Clone & Set Up Python Environment

```bash
# Clone the project
git clone https://github.com/yourusername/it-service-analytics.git
cd it-service-analytics

# Create a virtual environment (recommended)
python -m venv venv

# Activate it:
# On Mac/Linux:
source venv/bin/activate
# On Windows:
venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### Step 2: Configure Environment

```bash
# Copy the example config file
cp .env.example .env

# Open .env in any text editor
# The defaults work perfectly for local testing:
#   USE_MOCK=true           → uses mock data (no ServiceNow needed)
#   USE_LOCAL_SIM=true      → simulates S3 locally (no AWS needed)
#   SIMULATE_SNOWFLAKE=true → generates SQL file (no Snowflake needed)
```

### Step 3: Run the Pipeline

```bash
# Option A: Run all steps at once
python etl/run_pipeline.py

# Option B: Run step by step (better for learning)
python etl/step1_fetch_incidents.py    # Fetch/load incidents
python etl/step2_upload_to_s3.py       # Upload to S3
python etl/step3_transform.py          # Transform data
python etl/step4_load_to_snowflake.py  # Load to Snowflake
```

**Expected output after running:**
```
✅ STEP 1 COMPLETE! Records fetched: 20
✅ STEP 2 COMPLETE! File uploaded to: data/s3_simulation/...
✅ STEP 3 COMPLETE! Resolved: 17 (85%) | Critical: 7 | Avg resolution: 7.8h
✅ STEP 4 COMPLETE! SQL saved to: data/processed/snowflake_insert.sql
```

### Step 4: Launch the Dashboard

```bash
streamlit run dashboard/app.py
```

Open your browser to **http://localhost:8501** 🎉

---

## 🌐 Setting Up Real Cloud Accounts (Optional)

### ServiceNow (Free Developer Instance)

1. Go to https://developer.servicenow.com
2. Click "Sign Up" → Create a free account
3. Request a Personal Developer Instance (PDI) - it's free!
4. In `.env`: set `USE_MOCK=false` and fill in `SNOW_INSTANCE`, `SNOW_USERNAME`, `SNOW_PASSWORD`

### AWS S3

1. Create a free account at https://aws.amazon.com
2. Go to **IAM** → Create a user with **S3 Full Access** policy
3. Create **Access Keys** for that user
4. Run: `aws configure` OR add keys to `.env`
5. Create your S3 bucket: `python aws/setup_s3.py`
6. In `.env`: set `USE_LOCAL_SIM=false` and fill in `AWS_*` values

### Snowflake (30-Day Free Trial)

1. Sign up at https://signup.snowflake.com (no credit card required)
2. Choose **AWS** as cloud provider and **US East (N. Virginia)** as region
3. Once logged in, open a **SQL Worksheet**
4. Copy and run `snowflake/setup.sql` entirely
5. In `.env`: set `SIMULATE_SNOWFLAKE=false` and fill in `SNOWFLAKE_*` values

---

## 📊 Dashboard Metrics

| Metric | Description |
|---|---|
| Total Incidents | Count of all incidents in the dataset |
| Resolved | Count and percentage of resolved/closed incidents |
| Critical | Count of Priority 1 (Critical) incidents |
| Open/In Progress | Incidents still requiring attention |
| Avg Resolution Time | Average hours from open to resolved |
| SLA Breaches | Incidents that exceeded their resolution SLA |

**Charts:**
- Priority distribution (bar chart)
- Category breakdown (donut chart)
- Resolution time by priority vs SLA threshold
- Team workload comparison
- SLA breach analysis table

---

## 🗄️ Snowflake Schema

### Main Table: `FACT_INCIDENTS`

| Column | Type | Description |
|---|---|---|
| `INCIDENT_ID` | VARCHAR | Unique ID (primary key) |
| `INCIDENT_NUMBER` | VARCHAR | Human-readable (INC0001001) |
| `PRIORITY_NUM` | INTEGER | 1=Critical, 2=High, 3=Moderate, 4=Low |
| `STATE` | VARCHAR | Open/In Progress/Resolved/Closed |
| `RESOLUTION_HOURS` | FLOAT | Actual time to resolve |
| `SLA_THRESHOLD_HOURS` | INTEGER | Target hours for this priority |
| `SLA_BREACHED` | BOOLEAN | True if resolved after SLA |
| `IS_RESOLVED` | BOOLEAN | Quick filter for resolved status |
| `OPENED_YEAR/MONTH/DAY` | INTEGER | Date dimensions for easy filtering |

### Views

| View | Purpose |
|---|---|
| `V_PRIORITY_SUMMARY` | SLA performance by priority |
| `V_TEAM_PERFORMANCE` | Workload and resolution metrics per team |
| `V_MONTHLY_TREND` | Incident volume over time |
| `V_CATEGORY_ANALYSIS` | Which categories cause the most incidents |

---

## 🤖 AWS Lambda (Scheduling the Pipeline)

To run the pipeline automatically every day:

1. Deploy code to Lambda:
```bash
zip -r lambda.zip etl/ data/mock/ aws/lambda_handler.py requirements.txt
# Upload this ZIP in AWS Console → Lambda → Create function
```

2. Set Environment Variables in Lambda (same as your `.env`)

3. Create an **EventBridge Rule**:
   - Schedule: `cron(0 2 * * ? *)` (runs at 2 AM UTC daily)
   - Target: Your Lambda function

---

## 🎤 How to Explain This in an Interview

> *"I built an end-to-end IT Service Analytics platform that ingests incident data from ServiceNow's REST API, stages it in AWS S3 using date-partitioned naming for efficient querying, applies a Python ETL pipeline that handles data cleaning, SLA breach detection, and priority normalization, then loads it into Snowflake using MERGE statements to ensure idempotency. I also built a Streamlit dashboard on top of it showing KPIs like average resolution time and SLA breach rates. The whole pipeline can be triggered via AWS Lambda on a daily schedule. For local development and demos, I built simulation modes so it runs without any real cloud accounts."*

**Key talking points:**
- **Data flow**: ServiceNow REST API → S3 raw layer → Python transforms → Snowflake warehouse → dashboard
- **Production patterns**: MERGE (upsert) for idempotency, partitioned S3 keys, environment-based config
- **SLA logic**: Priority-based thresholds (Critical=4h, High=8h, etc.), breach detection
- **Simulation modes**: Designed for local development without cloud costs

---

## 📝 License

MIT License - free to use for learning and portfolio purposes.

---

*Built as a portfolio project demonstrating full-stack data engineering with ServiceNow, AWS, Snowflake, and Python.*
