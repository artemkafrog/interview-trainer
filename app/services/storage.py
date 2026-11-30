"""File storage for uploads: local disk (default) or S3-compatible."""

import uuid
from pathlib import Path

from app.core.config import get_settings


class LocalBackend:
    """Store files in a directory (a shared Docker volume)."""

    def __init__(self, root: str) -> None:
        """Remember the root directory."""
        self._root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        """Resolve a key and make sure it stays inside the root."""
        path = (self._root / key).resolve()
        if self._root not in path.parents:
            raise ValueError("Invalid storage key")
        return path

    def put(self, key: str, data: bytes, content_type: str) -> None:
        """Write bytes to disk."""
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def get(self, key: str) -> bytes:
        """Read bytes from disk."""
        return self._path(key).read_bytes()

    def ensure_bucket(self) -> None:
        """Create the root directory if needed."""
        self._root.mkdir(parents=True, exist_ok=True)


class S3Backend:
    """Store files in an S3-compatible bucket."""

    def __init__(self) -> None:
        """Create a boto3 client from application settings."""
        import boto3

        settings = get_settings()
        self._bucket = settings.s3_bucket
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
        )

    def put(self, key: str, data: bytes, content_type: str) -> None:
        """Upload bytes to the bucket."""
        self._client.put_object(
            Bucket=self._bucket, Key=key, Body=data, ContentType=content_type
        )

    def get(self, key: str) -> bytes:
        """Download bytes from the bucket."""
        response = self._client.get_object(Bucket=self._bucket, Key=key)
        return response["Body"].read()

    def ensure_bucket(self) -> None:
        """Create the bucket if it does not exist yet."""
        from botocore.exceptions import ClientError

        try:
            self._client.head_bucket(Bucket=self._bucket)
        except ClientError:
            self._client.create_bucket(Bucket=self._bucket)


class Storage:
    """Facade that picks the backend from application settings."""

    def __init__(self) -> None:
        """Select the local or S3 backend."""
        settings = get_settings()
        if settings.storage_backend == "s3":
            self._backend: LocalBackend | S3Backend = S3Backend()
        else:
            self._backend = LocalBackend(settings.local_storage_dir)

    def put(self, filename: str, data: bytes, content_type: str) -> str:
        """Store bytes and return the generated storage key."""
        key = f"{uuid.uuid4().hex}/{filename}"
        self._backend.put(key, data, content_type)
        return key

    def get(self, key: str) -> bytes:
        """Return stored bytes by key."""
        return self._backend.get(key)

    def ensure_bucket(self) -> None:
        """Prepare the storage location."""
        self._backend.ensure_bucket()
