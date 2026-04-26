"""
STEP 1: Fetch Incidents from ServiceNow API (or Mock Data)
==========================================================
This script fetches incident data from ServiceNow.
If USE_MOCK=True (default), it reads from local mock JSON file.
If USE_MOCK=False, it calls the real ServiceNow REST API.

Run: python etl/step1_fetch_incidents.py
Output: data/raw/incidents_raw.json
"""

import os
import json
import logging
import requests
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# ─────────────────────────────────────────────
# CONFIGURATION
# ─────────────────────────────────────────────

# Set USE_MOCK = True to run without a real ServiceNow account
USE_MOCK = os.getenv("USE_MOCK", "true").lower() == "true"

# ServiceNow credentials (only needed if USE_MOCK = False)
SNOW_INSTANCE = os.getenv("SNOW_INSTANCE", "your-instance.service-now.com")
SNOW_USERNAME = os.getenv("SNOW_USERNAME", "your_username")
SNOW_PASSWORD = os.getenv("SNOW_PASSWORD", "your_password")

# File paths
PROJECT_ROOT = Path(__file__).parent.parent
MOCK_DATA_PATH = PROJECT_ROOT / "data" / "mock" / "incidents.json"
OUTPUT_PATH = PROJECT_ROOT / "data" / "raw" / "incidents_raw.json"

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
# FUNCTIONS
# ─────────────────────────────────────────────

def fetch_from_mock() -> list[dict]:
    """Load mock incident data from local JSON file."""
    logger.info(f"📂 Loading mock data from: {MOCK_DATA_PATH}")
    
    if not MOCK_DATA_PATH.exists():
        raise FileNotFoundError(
            f"Mock data file not found at {MOCK_DATA_PATH}. "
            "Make sure you're running from the project root."
        )
    
    with open(MOCK_DATA_PATH, "r") as f:
        data = json.load(f)
    
    logger.info(f"✅ Loaded {len(data)} mock incidents successfully.")
    return data


def fetch_from_servicenow() -> list[dict]:
    """
    Fetch incidents from real ServiceNow REST API.
    
    ServiceNow Table API docs:
    https://developer.servicenow.com/dev.do#!/reference/api/sandiego/rest/c_TableAPI
    """
    url = f"https://{SNOW_INSTANCE}/api/now/table/incident"
    
    params = {
        "sysparm_limit": 100,         # How many records to fetch
        "sysparm_offset": 0,           # Pagination offset
        "sysparm_display_value": True, # Get human-readable values
        "sysparm_fields": (            # Only fetch fields we need
            "sys_id,number,short_description,category,priority,state,"
            "assigned_to,assignment_group,opened_at,resolved_at,closed_at,"
            "caller_id,location,impact,urgency,description,resolution_notes,"
            "sys_created_on,sys_updated_on"
        )
    }
    
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json"
    }
    
    logger.info(f"🌐 Connecting to ServiceNow: {SNOW_INSTANCE}")
    logger.info(f"📡 Fetching incidents from Table API...")
    
    response = requests.get(
        url,
        auth=(SNOW_USERNAME, SNOW_PASSWORD),
        params=params,
        headers=headers,
        timeout=30
    )
    
    if response.status_code == 401:
        raise PermissionError(
            "❌ Authentication failed. Check SNOW_USERNAME and SNOW_PASSWORD in .env"
        )
    elif response.status_code == 404:
        raise ValueError(
            f"❌ Instance not found. Check SNOW_INSTANCE in .env. "
            f"It should look like: dev12345.service-now.com"
        )
    
    response.raise_for_status()
    
    data = response.json().get("result", [])
    logger.info(f"✅ Fetched {len(data)} incidents from ServiceNow.")
    return data


def add_metadata(records: list[dict]) -> list[dict]:
    """Add pipeline metadata to each record for tracking."""
    pipeline_run_time = datetime.utcnow().isoformat() + "Z"
    source = "MOCK" if USE_MOCK else "SERVICENOW_API"
    
    for record in records:
        record["_pipeline_source"] = source
        record["_pipeline_run_at"] = pipeline_run_time
        record["_pipeline_version"] = "1.0.0"
    
    return records


def save_raw_data(records: list[dict]) -> str:
    """Save raw data to JSON file in data/raw/ folder."""
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    
    output_data = {
        "metadata": {
            "extracted_at": datetime.utcnow().isoformat() + "Z",
            "source": "MOCK" if USE_MOCK else "SERVICENOW_API",
            "total_records": len(records),
            "schema_version": "1.0"
        },
        "incidents": records
    }
    
    with open(OUTPUT_PATH, "w") as f:
        json.dump(output_data, f, indent=2, default=str)
    
    logger.info(f"💾 Raw data saved to: {OUTPUT_PATH}")
    return str(OUTPUT_PATH)


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────

def main():
    logger.info("=" * 60)
    logger.info("  STEP 1: Fetching Incident Data from ServiceNow")
    logger.info("=" * 60)
    
    if USE_MOCK:
        logger.info("🎭 Mode: MOCK DATA (no real ServiceNow needed)")
        incidents = fetch_from_mock()
    else:
        logger.info("🔗 Mode: REAL ServiceNow API")
        incidents = fetch_from_servicenow()
    
    # Add pipeline tracking metadata
    incidents = add_metadata(incidents)
    
    # Save raw data
    output_file = save_raw_data(incidents)
    
    logger.info("─" * 60)
    logger.info(f"✅ STEP 1 COMPLETE!")
    logger.info(f"   Records fetched : {len(incidents)}")
    logger.info(f"   Output file     : {output_file}")
    logger.info("─" * 60)
    logger.info("👉 Next step: python etl/step2_upload_to_s3.py")


if __name__ == "__main__":
    main()
