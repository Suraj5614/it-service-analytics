"""
STEP 3: Transform & Clean Incident Data
=========================================
This script reads raw incident data and transforms it into a
clean, analytics-ready format ready to load into Snowflake.

Transformations applied:
  - Parse and normalize priority/impact/urgency to numeric codes
  - Calculate resolution time in hours
  - Classify incidents by SLA breach status
  - Standardize state values
  - Extract date parts for partitioning
  - Clean null values
  - Add derived columns (is_resolved, is_critical, sla_breached, etc.)

Run: python etl/step3_transform.py
Input: data/raw/incidents_raw.json
Output: data/processed/incidents_transformed.json + incidents_transformed.csv
"""

import json
import csv
import logging
from datetime import datetime, timezone
from pathlib import Path

# ─────────────────────────────────────────────
# CONFIGURATION
# ─────────────────────────────────────────────

PROJECT_ROOT = Path(__file__).parent.parent
INPUT_FILE = PROJECT_ROOT / "data" / "raw" / "incidents_raw.json"
OUTPUT_JSON = PROJECT_ROOT / "data" / "processed" / "incidents_transformed.json"
OUTPUT_CSV  = PROJECT_ROOT / "data" / "processed" / "incidents_transformed.csv"

# SLA thresholds by priority (in hours)
# This is a simplified SLA model - adjust for real business rules
SLA_THRESHOLDS = {
    1: 4,   # Critical: 4 hours
    2: 8,   # High: 8 hours
    3: 24,  # Moderate: 24 hours
    4: 72,  # Low: 72 hours
    5: 168  # Planning: 1 week
}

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
# HELPER FUNCTIONS
# ─────────────────────────────────────────────

def parse_priority(priority_str: str | None) -> int:
    """
    Convert ServiceNow priority string to numeric code.
    
    Examples:
      "1 - Critical" → 1
      "2 - High"     → 2
      "3 - Moderate" → 3
    """
    if not priority_str:
        return 5
    
    # Handle both "1 - Critical" format and plain "1" format
    try:
        return int(str(priority_str).split("-")[0].strip().split(" ")[0])
    except (ValueError, IndexError):
        return 5


def parse_datetime(dt_str: str | None) -> datetime | None:
    """
    Parse ISO 8601 datetime string to Python datetime.
    Returns None if the string is empty or null.
    """
    if not dt_str:
        return None
    
    # Handle multiple formats
    formats = [
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%dT%H:%M:%S.%fZ",
        "%Y-%m-%d %H:%M:%S"
    ]
    
    for fmt in formats:
        try:
            return datetime.strptime(dt_str, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    
    logger.warning(f"⚠️  Could not parse datetime: {dt_str}")
    return None


def calculate_resolution_hours(opened_at: str | None, resolved_at: str | None) -> float | None:
    """
    Calculate how many hours it took to resolve an incident.
    Returns None if the incident is not yet resolved.
    """
    opened = parse_datetime(opened_at)
    resolved = parse_datetime(resolved_at)
    
    if not opened or not resolved:
        return None
    
    delta = resolved - opened
    hours = delta.total_seconds() / 3600
    return round(hours, 2)


def check_sla_breached(priority_num: int, resolution_hours: float | None) -> bool | None:
    """
    Check if an incident breached its SLA.
    
    Returns:
      True  = SLA was breached (took too long)
      False = SLA was met (resolved within threshold)
      None  = Not yet resolved (can't determine)
    """
    if resolution_hours is None:
        return None
    
    threshold = SLA_THRESHOLDS.get(priority_num, 72)
    return resolution_hours > threshold


def normalize_state(state: str | None) -> str:
    """Normalize state values to a consistent set."""
    if not state:
        return "Unknown"
    
    state_lower = state.lower().strip()
    
    state_map = {
        "open": "Open",
        "1": "Open",
        "in progress": "In Progress",
        "work in progress": "In Progress",
        "2": "In Progress",
        "3": "On Hold",
        "on hold": "On Hold",
        "resolved": "Resolved",
        "6": "Resolved",
        "closed": "Closed",
        "7": "Closed",
        "cancelled": "Cancelled",
        "8": "Cancelled"
    }
    
    return state_map.get(state_lower, state.title())


def extract_team_from_string(value: str | None) -> str:
    """
    Extract just the name from ServiceNow display value.
    ServiceNow sometimes returns: {"display_value": "Alice Johnson", "link": "..."}
    or just "Alice Johnson" as a string.
    """
    if not value:
        return "Unassigned"
    if isinstance(value, dict):
        return value.get("display_value", "Unassigned")
    return str(value)


# ─────────────────────────────────────────────
# MAIN TRANSFORMATION FUNCTION
# ─────────────────────────────────────────────

def transform_incident(raw: dict) -> dict:
    """
    Transform a single raw incident record into clean analytics format.
    
    This is the core ETL transformation function. Each field is
    explicitly mapped and typed - no surprises in the warehouse.
    """
    # --- Parse core fields ---
    priority_num = parse_priority(raw.get("priority"))
    resolution_hours = calculate_resolution_hours(
        raw.get("opened_at"), raw.get("resolved_at")
    )
    sla_breached = check_sla_breached(priority_num, resolution_hours)
    state = normalize_state(raw.get("state"))
    
    # Parse datetimes for date dimension extraction
    opened_dt = parse_datetime(raw.get("opened_at"))
    resolved_dt = parse_datetime(raw.get("resolved_at"))
    
    # --- Build transformed record ---
    transformed = {
        # ── Identifiers ───────────────────────────────────────
        "incident_id": raw.get("sys_id", ""),
        "incident_number": raw.get("number", ""),
        
        # ── Descriptive ───────────────────────────────────────
        "short_description": (raw.get("short_description") or "")[:500],
        "description": (raw.get("description") or "")[:2000],
        "resolution_notes": (raw.get("resolution_notes") or "")[:2000],
        "category": (raw.get("category") or "Uncategorized").title(),
        
        # ── Priority & Severity ───────────────────────────────
        "priority_raw": raw.get("priority", ""),
        "priority_num": priority_num,
        "priority_label": {
            1: "Critical", 2: "High", 3: "Moderate",
            4: "Low", 5: "Planning"
        }.get(priority_num, "Unknown"),
        "impact_raw": raw.get("impact", ""),
        "urgency_raw": raw.get("urgency", ""),
        
        # ── Assignment ────────────────────────────────────────
        "assigned_to": extract_team_from_string(raw.get("assigned_to")),
        "assignment_group": extract_team_from_string(raw.get("assignment_group")),
        "caller_id": raw.get("caller_id", ""),
        "location": (raw.get("location") or "Unknown").title(),
        
        # ── Status ────────────────────────────────────────────
        "state": state,
        "is_resolved": state in ("Resolved", "Closed"),
        "is_open": state in ("Open", "In Progress"),
        "is_critical": priority_num == 1,
        
        # ── Timestamps ────────────────────────────────────────
        "opened_at": raw.get("opened_at"),
        "resolved_at": raw.get("resolved_at"),
        "closed_at": raw.get("closed_at"),
        
        # Date parts for easier SQL filtering / partitioning
        "opened_year": opened_dt.year if opened_dt else None,
        "opened_month": opened_dt.month if opened_dt else None,
        "opened_day": opened_dt.day if opened_dt else None,
        "opened_weekday": opened_dt.strftime("%A") if opened_dt else None,
        "opened_hour": opened_dt.hour if opened_dt else None,
        
        # ── SLA & Performance ─────────────────────────────────
        "resolution_hours": resolution_hours,
        "sla_threshold_hours": SLA_THRESHOLDS.get(priority_num),
        "sla_breached": sla_breached,
        
        # ── Pipeline Metadata ─────────────────────────────────
        "pipeline_source": raw.get("_pipeline_source", "UNKNOWN"),
        "pipeline_run_at": raw.get("_pipeline_run_at"),
        "transformed_at": datetime.utcnow().isoformat() + "Z",
    }
    
    return transformed


def get_csv_fieldnames(records: list[dict]) -> list[str]:
    """Get consistent ordered fieldnames for CSV output."""
    return [
        "incident_id", "incident_number", "short_description", "category",
        "priority_num", "priority_label", "priority_raw",
        "impact_raw", "urgency_raw",
        "state", "is_resolved", "is_open", "is_critical",
        "assigned_to", "assignment_group", "caller_id", "location",
        "opened_at", "resolved_at", "closed_at",
        "opened_year", "opened_month", "opened_day", "opened_weekday", "opened_hour",
        "resolution_hours", "sla_threshold_hours", "sla_breached",
        "description", "resolution_notes",
        "pipeline_source", "pipeline_run_at", "transformed_at"
    ]


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────

def main():
    logger.info("=" * 60)
    logger.info("  STEP 3: Transforming Incident Data")
    logger.info("=" * 60)
    
    # Load raw data
    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"❌ Input file not found: {INPUT_FILE}\n"
            "Run Step 1 first: python etl/step1_fetch_incidents.py"
        )
    
    with open(INPUT_FILE) as f:
        raw_data = json.load(f)
    
    raw_incidents = raw_data.get("incidents", [])
    logger.info(f"📄 Loaded {len(raw_incidents)} raw incidents")
    
    # Apply transformations
    logger.info("🔄 Applying transformations...")
    transformed = []
    errors = []
    
    for i, raw in enumerate(raw_incidents):
        try:
            clean = transform_incident(raw)
            transformed.append(clean)
        except Exception as e:
            errors.append({"index": i, "error": str(e), "record": raw.get("number")})
            logger.warning(f"⚠️  Error transforming record {raw.get('number')}: {e}")
    
    logger.info(f"✅ Successfully transformed: {len(transformed)} records")
    if errors:
        logger.warning(f"⚠️  Failed to transform : {len(errors)} records")
    
    # ── Quick Stats ──────────────────────────────────────────
    total = len(transformed)
    resolved = sum(1 for r in transformed if r["is_resolved"])
    critical = sum(1 for r in transformed if r["is_critical"])
    sla_breached = sum(1 for r in transformed if r["sla_breached"] is True)
    avg_resolution = (
        sum(r["resolution_hours"] for r in transformed if r["resolution_hours"] is not None)
        / max(resolved, 1)
    )
    
    logger.info("─" * 60)
    logger.info("📊 Transformation Statistics:")
    logger.info(f"   Total incidents    : {total}")
    logger.info(f"   Resolved           : {resolved} ({resolved/total*100:.0f}%)")
    logger.info(f"   Critical           : {critical}")
    logger.info(f"   SLA breached       : {sla_breached}")
    logger.info(f"   Avg resolution hrs : {avg_resolution:.1f}h")
    
    # ── Save Outputs ─────────────────────────────────────────
    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    
    # Save JSON
    output_payload = {
        "metadata": {
            "transformed_at": datetime.utcnow().isoformat() + "Z",
            "total_records": len(transformed),
            "transformation_version": "1.0.0",
            "errors": errors
        },
        "incidents": transformed
    }
    
    with open(OUTPUT_JSON, "w") as f:
        json.dump(output_payload, f, indent=2, default=str)
    logger.info(f"💾 JSON saved to: {OUTPUT_JSON}")
    
    # Save CSV (for easy Snowflake COPY INTO loading)
    fieldnames = get_csv_fieldnames(transformed)
    with open(OUTPUT_CSV, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(transformed)
    logger.info(f"💾 CSV saved to: {OUTPUT_CSV}")
    
    logger.info("─" * 60)
    logger.info("✅ STEP 3 COMPLETE!")
    logger.info("─" * 60)
    logger.info("👉 Next step: python etl/step4_load_to_snowflake.py")


if __name__ == "__main__":
    main()
