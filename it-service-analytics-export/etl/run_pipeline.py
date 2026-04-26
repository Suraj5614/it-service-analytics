"""
RUN FULL PIPELINE
=================
Runs all 4 ETL steps in sequence.

Usage:
  python etl/run_pipeline.py

This is the equivalent of an AWS Lambda orchestrator or
a simple Airflow DAG runner for local testing.
"""

import subprocess
import sys
import logging
from datetime import datetime
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
logger = logging.getLogger(__name__)

SCRIPTS_DIR = Path(__file__).parent

PIPELINE_STEPS = [
    ("Step 1: Fetch Incidents",      "step1_fetch_incidents.py"),
    ("Step 2: Upload to S3",         "step2_upload_to_s3.py"),
    ("Step 3: Transform Data",       "step3_transform.py"),
    ("Step 4: Load to Snowflake",    "step4_load_to_snowflake.py"),
]


def run_step(step_name: str, script_name: str) -> bool:
    """Run a single pipeline step as a subprocess."""
    script_path = SCRIPTS_DIR / script_name
    
    logger.info("=" * 60)
    logger.info(f"🚀 Running: {step_name}")
    logger.info("=" * 60)
    
    start = datetime.utcnow()
    result = subprocess.run(
        [sys.executable, str(script_path)],
        capture_output=False,  # Let output stream to console
    )
    duration = (datetime.utcnow() - start).total_seconds()
    
    if result.returncode == 0:
        logger.info(f"✅ {step_name} completed in {duration:.1f}s")
        return True
    else:
        logger.error(f"❌ {step_name} FAILED (exit code: {result.returncode})")
        return False


def main():
    pipeline_start = datetime.utcnow()
    
    print("\n" + "=" * 60)
    print("  IT SERVICE ANALYTICS PLATFORM - FULL PIPELINE RUN")
    print(f"  Started: {pipeline_start.strftime('%Y-%m-%d %H:%M:%S')} UTC")
    print("=" * 60 + "\n")
    
    results = []
    for step_name, script_name in PIPELINE_STEPS:
        success = run_step(step_name, script_name)
        results.append((step_name, success))
        
        if not success:
            logger.error(f"\n❌ Pipeline ABORTED at: {step_name}")
            logger.error("Fix the error above and re-run.")
            sys.exit(1)
    
    # Final summary
    duration = (datetime.utcnow() - pipeline_start).total_seconds()
    
    print("\n" + "=" * 60)
    print("  PIPELINE COMPLETE - SUMMARY")
    print("=" * 60)
    for step_name, success in results:
        status = "✅" if success else "❌"
        print(f"  {status} {step_name}")
    print(f"\n  Total time: {duration:.1f} seconds")
    print("=" * 60 + "\n")
    
    logger.info("🎉 All pipeline steps completed successfully!")
    logger.info("👉 Now run: streamlit run dashboard/app.py")


if __name__ == "__main__":
    main()
