import os
import re
from functools import lru_cache
from uuid import uuid4
import boto3
from botocore.config import Config

from app.core.config import AWS_DEFAULT_REGION, get_bucket_name

s3_client = boto3.client(
    "s3",
    region_name=AWS_DEFAULT_REGION or None,
    config=Config(signature_version="s3v4"),
)


@lru_cache(maxsize=4)
def get_regional_s3_client(bucket_name: str):
    """Resolve the actual AWS region of bucket_name so SigV4 presigned URLs always match."""
    region = None
    try:
        res = s3_client.head_bucket(Bucket=bucket_name)
        region = res.get("ResponseMetadata", {}).get("HTTPHeaders", {}).get("x-amz-bucket-region")
    except Exception as exc:
        resp = getattr(exc, "response", {}) or {}
        region = resp.get("ResponseMetadata", {}).get("HTTPHeaders", {}).get("x-amz-bucket-region")

    if not region:
        region = AWS_DEFAULT_REGION or "us-east-1"

    return boto3.client(
        "s3",
        region_name=region,
        config=Config(signature_version="s3v4"),
    )


def sanitize_filename(filename: str) -> str:
    base = os.path.basename(filename or "file").strip()
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base)
    return cleaned or "file"


def build_lecture_s3_key(class_id: str, teacher_id: str, filename: str) -> str:
    return f"lectures/{class_id}/{teacher_id}/{uuid4()}_{sanitize_filename(filename)}"


def build_submission_s3_key(assignment_id: str, student_id: str, filename: str) -> str:
    return f"submissions/{assignment_id}/{student_id}/{uuid4()}_{sanitize_filename(filename)}"


def generate_presigned_upload_url(
    object_key: str,
    content_type: str,
    expires_in: int = 900,
) -> str:
    bucket_name = get_bucket_name()
    client = get_regional_s3_client(bucket_name)
    return client.generate_presigned_url(
        "put_object",
        Params={
            "Bucket": bucket_name,
            "Key": object_key,
            "ContentType": content_type,
        },
        ExpiresIn=expires_in,
    )


def generate_presigned_download_url(
    object_key: str,
    expires_in: int = 900,
) -> str:
    bucket_name = get_bucket_name()
    client = get_regional_s3_client(bucket_name)
    return client.generate_presigned_url(
        "get_object",
        Params={
            "Bucket": bucket_name,
            "Key": object_key,
        },
        ExpiresIn=expires_in,
    )
