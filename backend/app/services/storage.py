"""S3-compatible object storage. Stored files are never replaced."""

from __future__ import annotations

import hashlib
from functools import lru_cache

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from backend.app.core.config import get_settings


class AlreadyStored(RuntimeError):
    pass


@lru_cache
def _client():
    s = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=s.s3_endpoint,
        aws_access_key_id=s.s3_access_key,
        aws_secret_access_key=s.s3_secret_key.get_secret_value(),
        region_name="us-east-1",
        config=Config(
            s3={"addressing_style": "path"}, retries={"max_attempts": 4, "mode": "standard"}, connect_timeout=5,
            request_checksum_calculation="when_required", response_checksum_validation="when_required",
        ),
    )  # fmt: skip


def _bucket() -> str:
    return get_settings().s3_bucket


def ensure_bucket() -> None:
    try:
        _client().head_bucket(Bucket=_bucket())
    except ClientError:
        _client().create_bucket(Bucket=_bucket())


def exists(key: str) -> bool:
    try:
        _client().head_object(Bucket=_bucket(), Key=key)
        return True
    except ClientError as exc:
        if exc.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
            return False
        raise


def put(key: str, data: bytes, media_type: str = "application/octet-stream") -> str:
    """Store a new object and return its SHA-256.

    Writing the same bytes to the same key again is accepted, so a retried task is safe.
    """
    digest = hashlib.sha256(data).hexdigest()
    if exists(key):
        if hashlib.sha256(get(key)).hexdigest() != digest:
            raise AlreadyStored(f"{key} already holds different content")
        return digest
    _client().put_object(Bucket=_bucket(), Key=key, Body=data, ContentType=media_type, Metadata={"sha256": digest})
    return digest


def get(key: str) -> bytes:
    return _client().get_object(Bucket=_bucket(), Key=key)["Body"].read()


def healthy() -> bool:
    _client().head_bucket(Bucket=_bucket())
    return True
