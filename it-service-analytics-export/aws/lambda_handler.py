"""
AWS Lambda Handler - IT Service Analytics ETL Pipeline
=======================================================
This Lambda function runs the full ETL pipeline on a schedule.

DEPLOYMENT:
  1. Zip this file + requirements: zip lambda.zip lambda_handler.py requirements.txt
  2. Upload to AWS Lambda console
  3. Set environment variables (same as .env file)
  4. Set trigger: EventBridge rule (cron schedule)

TRIGGER EXAMPLE (daily at 2 AM UTC):
  EventBridge rule: cron(0 2 * * ? *)

LOCAL TESTING:
  python aws/lambda_handler.py
"""

import os
import sys
import json
import logging
import subprocess
from datetime import datetime

# Set up logging for Lambda (CloudWatch compatible)
logger = logging.getLogger()
logger.setLevel(logging.INFO)


def run_script(script_name: str) -> dict:
    """Run a Python ETL script and capture result."""
    script_path = os.path.join("/var/task/etl", script_name)
    
    # In Lambda, /var/task is where your code is deployed
    # Locally, use relative path
    if not os.path.exists(script_path):
        script_path = os.path.join(os.path.dirname(__file__), "..", "etl", script_name)
    
    logger.info(f"Running script: {script_name}")
    
    result = subprocess.run(
        [sys.executable, script_path],
        capture_output=True,
        text=True,
        timeout=300  # 5 minute timeout per step
    )
    
    if result.stdout:
        logger.info(result.stdout)
    if result.stderr:
        logger.warning(result.stderr)
    
    return {
        "script": script_name,
        "success": result.returncode == 0,
        "returncode": result.returncode
    }


def lambda_handler(event: dict, context) -> dict:
    """
    Main Lambda handler - called by AWS when the function is triggered.
    
    Parameters:
        event   - Data passed to the function (from EventBridge or manual invoke)
        context - Lambda runtime info (memory, timeout remaining, etc.)
    
    Returns:
        dict with statusCode and body (standard Lambda response format)
    """
    
    start_time = datetime.utcnow()
    logger.info("=" * 60)
    logger.info("IT Service Analytics ETL Pipeline - Lambda Invocation")
    logger.info(f"Started: {start_time.isoformat()}Z")
    logger.info(f"Event: {json.dumps(event)}")
    logger.info("=" * 60)
    
    pipeline_steps = [
        "step1_fetch_incidents.py",
        "step2_upload_to_s3.py",
        "step3_transform.py",
        "step4_load_to_snowflake.py"
    ]
    
    results = []
    
    for script in pipeline_steps:
        logger.info(f"Starting: {script}")
        step_result = run_script(script)
        results.append(step_result)
        
        if not step_result["success"]:
            # Pipeline failed - return error response
            error_msg = f"Pipeline failed at: {script}"
            logger.error(error_msg)
            
            return {
                "statusCode": 500,
                "body": json.dumps({
                    "success": False,
                    "error": error_msg,
                    "completed_steps": results,
                    "duration_seconds": (datetime.utcnow() - start_time).total_seconds()
                })
            }
        
        logger.info(f"Completed: {script} ✅")
    
    # All steps succeeded
    duration = (datetime.utcnow() - start_time).total_seconds()
    
    logger.info("=" * 60)
    logger.info(f"✅ Pipeline completed successfully in {duration:.1f}s")
    logger.info("=" * 60)
    
    return {
        "statusCode": 200,
        "body": json.dumps({
            "success": True,
            "message": "ETL pipeline completed successfully",
            "steps_completed": len(results),
            "duration_seconds": duration,
            "completed_at": datetime.utcnow().isoformat() + "Z"
        })
    }


# ─────────────────────────────────────────────
# LOCAL TESTING
# ─────────────────────────────────────────────

if __name__ == "__main__":
    """Run Lambda handler locally for testing."""
    
    print("🧪 Testing Lambda handler locally...")
    print("Note: This will run the full pipeline on your local machine.\n")
    
    # Simulate a Lambda invocation
    test_event = {
        "source": "manual-test",
        "time": datetime.utcnow().isoformat() + "Z",
        "detail": {"trigger": "manual_local_test"}
    }
    
    # Fake context object
    class MockContext:
        function_name = "it-analytics-etl"
        memory_limit_in_mb = 512
        aws_request_id = "local-test-123"
        
        def get_remaining_time_in_millis(self):
            return 300000  # 5 minutes
    
    result = lambda_handler(test_event, MockContext())
    
    print("\n" + "=" * 60)
    print("Lambda Response:")
    print(json.dumps(result, indent=2))
    print("=" * 60)
