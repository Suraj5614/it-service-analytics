"""
AWS S3 Bucket Setup Script
===========================
Run this ONCE to create your S3 bucket for the project.

Prerequisites:
  1. AWS account created at https://aws.amazon.com
  2. AWS CLI installed: https://aws.amazon.com/cli/
  3. AWS configured: run `aws configure` in your terminal
     (You'll need: Access Key ID, Secret Access Key, region)

Run: python aws/setup_s3.py
"""

import os
import sys
import json
import logging
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)

BUCKET_NAME = os.getenv("AWS_BUCKET_NAME", "it-service-analytics-data")
AWS_REGION  = os.getenv("AWS_REGION", "us-east-1")


def create_s3_bucket():
    """Create an S3 bucket with security best practices."""
    
    try:
        import boto3
        from botocore.exceptions import ClientError
    except ImportError:
        print("❌ boto3 not installed. Run: pip install boto3")
        sys.exit(1)
    
    s3 = boto3.client("s3", region_name=AWS_REGION)
    
    logger.info(f"☁️  Creating S3 bucket: {BUCKET_NAME} in {AWS_REGION}")
    
    try:
        # Create bucket
        if AWS_REGION == "us-east-1":
            # us-east-1 does NOT accept LocationConstraint
            s3.create_bucket(Bucket=BUCKET_NAME)
        else:
            s3.create_bucket(
                Bucket=BUCKET_NAME,
                CreateBucketConfiguration={"LocationConstraint": AWS_REGION}
            )
        
        logger.info(f"✅ Bucket created: s3://{BUCKET_NAME}")
        
        # Block all public access (security best practice)
        s3.put_public_access_block(
            Bucket=BUCKET_NAME,
            PublicAccessBlockConfiguration={
                "BlockPublicAcls": True,
                "IgnorePublicAcls": True,
                "BlockPublicPolicy": True,
                "RestrictPublicBuckets": True
            }
        )
        logger.info("🔒 Public access blocked (data is private)")
        
        # Enable versioning (lets you recover deleted files)
        s3.put_bucket_versioning(
            Bucket=BUCKET_NAME,
            VersioningConfiguration={"Status": "Enabled"}
        )
        logger.info("📚 Versioning enabled")
        
        # Enable server-side encryption
        s3.put_bucket_encryption(
            Bucket=BUCKET_NAME,
            ServerSideEncryptionConfiguration={
                "Rules": [{
                    "ApplyServerSideEncryptionByDefault": {
                        "SSEAlgorithm": "AES256"
                    }
                }]
            }
        )
        logger.info("🔐 Server-side encryption enabled (AES256)")
        
        # Add lifecycle rule to delete files older than 90 days
        s3.put_bucket_lifecycle_configuration(
            Bucket=BUCKET_NAME,
            LifecycleConfiguration={
                "Rules": [{
                    "ID": "delete-old-raw-files",
                    "Status": "Enabled",
                    "Filter": {"Prefix": "servicenow/"},
                    "Expiration": {"Days": 90},
                    "NoncurrentVersionExpiration": {"NoncurrentDays": 30}
                }]
            }
        )
        logger.info("♻️  Lifecycle rule set: files auto-deleted after 90 days")
        
        # Add project tags
        s3.put_bucket_tagging(
            Bucket=BUCKET_NAME,
            Tagging={
                "TagSet": [
                    {"Key": "Project", "Value": "ITServiceAnalytics"},
                    {"Key": "Environment", "Value": "Development"},
                    {"Key": "ManagedBy", "Value": "Python-ETL"}
                ]
            }
        )
        logger.info("🏷️  Tags added")
        
        print("\n" + "=" * 60)
        print(f"✅ S3 Bucket Setup Complete!")
        print(f"   Bucket: s3://{BUCKET_NAME}")
        print(f"   Region: {AWS_REGION}")
        print(f"\nNext step: Update AWS_BUCKET_NAME in your .env file")
        print("=" * 60)
        
    except ClientError as e:
        error_code = e.response["Error"]["Code"]
        
        if error_code == "BucketAlreadyOwnedByYou":
            logger.info(f"✅ Bucket already exists and you own it: s3://{BUCKET_NAME}")
        elif error_code == "BucketAlreadyExists":
            logger.error(
                f"❌ Bucket name '{BUCKET_NAME}' is taken by someone else.\n"
                f"S3 bucket names are globally unique. Try a more specific name like:\n"
                f"  {BUCKET_NAME}-{BUCKET_NAME.replace('-', '')[:8]}-prod"
            )
            sys.exit(1)
        elif error_code in ("InvalidAccessKeyId", "SignatureDoesNotMatch"):
            logger.error(
                "❌ AWS credentials are invalid.\n"
                "Run: aws configure\n"
                "Or add AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY to .env"
            )
            sys.exit(1)
        else:
            raise


if __name__ == "__main__":
    create_s3_bucket()
