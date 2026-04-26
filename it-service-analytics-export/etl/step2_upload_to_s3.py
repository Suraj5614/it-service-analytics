"""
STEP 2: Upload Raw Data to AWS S3 (or Simulate Locally)
=========================================================
This script uploads the raw incident JSON to an S3 bucket.
If USE_LOCAL_SIM=True (default), it simulates S3 by saving to a local folder.
If USE_LOCAL_SIM=False, it uploads to a real AWS S3 bucket.

Run: python etl/step2_upload_to_s3.py
Input: data/raw/incidents_raw.json
Output: data/s3_simulation/ (local) OR s3://your-bucket/ (real AWS)
"""

import os
import json
import shutil
import logging
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# ─────────────────────────────────────────────
# CONFIGURATION
# ─────────────────────────────────────────────

# Set USE_LOCAL_SIM = True to skip real AWS and simulate locally
USE_LOCAL_SIM = os.getenv("USE_LOCAL_SIM", "true").lower() == "true"

# AWS Configuration (only needed if USE_LOCAL_SIM = False)
AWS_BUCKET_NAME = os.getenv("AWS_BUCKET_NAME", "your-s3-bucket-name")
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")

# S3 key prefix (folder path inside the bucket)
S3_PREFIX = "servicenow/incidents"

# File paths
PROJECT_ROOT = Path(__file__).parent.parent
INPUT_FILE = PROJECT_ROOT / "data" / "raw" / "incidents_raw.json"
LOCAL_SIM_PATH = PROJECT_ROOT / "data" / "s3_simulation"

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

def generate_s3_key() -> str:
    """
    Generate an S3 object key with date partitioning.
    
    Example output:
      servicenow/incidents/year=2024/month=01/day=05/incidents_20240105_143200.json
    
    This is a best practice called "partition pruning" - 
    it allows Athena/Glue to skip reading unnecessary data.
    """
    now = datetime.utcnow()
    date_partition = f"year={now.year}/month={now.strftime('%m')}/day={now.strftime('%d')}"
    filename = f"incidents_{now.strftime('%Y%m%d_%H%M%S')}.json"
    return f"{S3_PREFIX}/{date_partition}/{filename}"


def simulate_s3_upload(s3_key: str) -> str:
    """
    Simulate S3 upload by copying file to local folder.
    This mirrors the same folder structure you'd have in S3.
    """
    local_dest = LOCAL_SIM_PATH / s3_key
    local_dest.parent.mkdir(parents=True, exist_ok=True)
    
    shutil.copy2(INPUT_FILE, local_dest)
    
    logger.info(f"📁 [SIMULATION] File 'uploaded' to local S3 simulation:")
    logger.info(f"   Local path : {local_dest}")
    logger.info(f"   (In real AWS this would be: s3://{AWS_BUCKET_NAME}/{s3_key})")
    
    return str(local_dest)


def upload_to_real_s3(s3_key: str) -> str:
    """
    Upload file to real AWS S3 bucket.
    Requires:
      - boto3 installed
      - AWS credentials configured (via .env or ~/.aws/credentials)
    """
    try:
        import boto3
        from botocore.exceptions import ClientError, NoCredentialsError
    except ImportError:
        raise ImportError(
            "boto3 not installed. Run: pip install boto3\n"
            "Or set USE_LOCAL_SIM=true in .env to skip real S3."
        )
    
    try:
        s3_client = boto3.client(
            "s3",
            region_name=AWS_REGION,
            aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
            aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY")
        )
        
        logger.info(f"☁️  Connecting to AWS S3...")
        logger.info(f"   Bucket : {AWS_BUCKET_NAME}")
        logger.info(f"   Key    : {s3_key}")
        
        s3_client.upload_file(
            str(INPUT_FILE),
            AWS_BUCKET_NAME,
            s3_key,
            ExtraArgs={
                "ContentType": "application/json",
                "ServerSideEncryption": "AES256",  # Encrypt at rest
                "Metadata": {
                    "pipeline": "it-service-analytics",
                    "uploaded-at": datetime.utcnow().isoformat()
                }
            }
        )
        
        s3_uri = f"s3://{AWS_BUCKET_NAME}/{s3_key}"
        logger.info(f"✅ Successfully uploaded to: {s3_uri}")
        return s3_uri
        
    except NoCredentialsError:
        raise PermissionError(
            "❌ AWS credentials not found.\n"
            "Options:\n"
            "  1. Add AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY to .env\n"
            "  2. Run: aws configure\n"
            "  3. Set USE_LOCAL_SIM=true to skip real AWS"
        )
    except ClientError as e:
        error_code = e.response["Error"]["Code"]
        if error_code == "NoSuchBucket":
            raise ValueError(
                f"❌ Bucket '{AWS_BUCKET_NAME}' does not exist.\n"
                f"Create it first in AWS Console or run:\n"
                f"  aws s3 mb s3://{AWS_BUCKET_NAME} --region {AWS_REGION}"
            )
        raise


def save_upload_manifest(s3_key: str, location: str):
    """Save a manifest file so the next step knows where data was stored."""
    manifest = {
        "uploaded_at": datetime.utcnow().isoformat() + "Z",
        "s3_key": s3_key,
        "location": location,
        "mode": "local_simulation" if USE_LOCAL_SIM else "aws_s3",
        "source_file": str(INPUT_FILE)
    }
    
    manifest_path = PROJECT_ROOT / "data" / "raw" / "upload_manifest.json"
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)
    
    logger.info(f"📋 Upload manifest saved to: {manifest_path}")


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────

def main():
    logger.info("=" * 60)
    logger.info("  STEP 2: Uploading Data to AWS S3")
    logger.info("=" * 60)
    
    # Validate input file exists
    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"❌ Input file not found: {INPUT_FILE}\n"
            "Did you run Step 1 first? → python etl/step1_fetch_incidents.py"
        )
    
    # Load and show stats
    with open(INPUT_FILE) as f:
        data = json.load(f)
    record_count = len(data.get("incidents", []))
    
    logger.info(f"📄 Input file: {INPUT_FILE}")
    logger.info(f"   Records  : {record_count}")
    logger.info(f"   File size: {INPUT_FILE.stat().st_size / 1024:.1f} KB")
    
    # Generate the S3 object key
    s3_key = generate_s3_key()
    logger.info(f"🔑 S3 Key: {s3_key}")
    
    # Upload
    if USE_LOCAL_SIM:
        logger.info("💻 Mode: LOCAL SIMULATION (no AWS account needed)")
        location = simulate_s3_upload(s3_key)
    else:
        logger.info("☁️  Mode: REAL AWS S3")
        location = upload_to_real_s3(s3_key)
    
    # Save manifest for next steps
    save_upload_manifest(s3_key, location)
    
    logger.info("─" * 60)
    logger.info(f"✅ STEP 2 COMPLETE!")
    logger.info(f"   Records uploaded : {record_count}")
    logger.info(f"   Destination      : {location}")
    logger.info("─" * 60)
    logger.info("👉 Next step: python etl/step3_transform.py")


if __name__ == "__main__":
    main()
