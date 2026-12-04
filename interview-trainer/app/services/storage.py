"""Object storage wrapper (S3 / MinIO)."""

import uuid

import boto3
from botocore.exceptions import ClientError

from app.core.config import get_settings


class Storage:
    """Thin wrapper around an S3-compatible bucket."""

    def __init__(self) -> None:
        """Create a boto3 client from application settings."""
        settings = get_settings()
        self._bucket = settings.s3_bucket
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
        )

    def put(self, filename: str, data: bytes, content_type: str) -> str:
        """Store bytes and return the generated storage key."""
        key = f"{uuid.uuid4().hex}/{filename}"
        self._client.put_object(
            Bucket=self._bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )
        return key

    def get(self, key: str) -> bytes:
        """Download an object by its storage key."""
        response = self._client.get_object(Bucket=self._bucket, Key=key)
        return response["Body"].read()

    def ensure_bucket(self) -> None:
        """Create the bucket if it does not exist yet."""
        try:
            self._client.head_bucket(Bucket=self._bucket)
        except ClientError:
            self._client.create_bucket(Bucket=self._bucket)
