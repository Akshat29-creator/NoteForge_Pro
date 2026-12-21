"""Private MinIO object storage with per-user prefixes, lifecycle rule, ownership checks, and 60s presigned URLs."""

from __future__ import annotations

import hashlib
import io
import os
import uuid
from datetime import timedelta
from typing import Any
from urllib.parse import urlparse

from minio import Minio
from minio.commonconfig import ENABLED, Filter
from minio.lifecycleconfig import Expiration, LifecycleConfig, Rule

MAX_UPLOAD_BYTES = 50 * 1024 * 1024
ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "image/png",
    "image/jpeg",
    "image/webp",
    "text/plain",
    "text/markdown",
    "text/csv",
    "application/json",
    "application/zip",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def build_object_key(user_id: uuid.UUID | str, project_id: uuid.UUID | str, *, temp: bool = False) -> str:
    uid = str(uuid.UUID(str(user_id)))
    pid = str(uuid.UUID(str(project_id)))
    prefix = "tmp/" if temp else ""
    return f"{prefix}{uid}/{pid}/{uuid.uuid4().hex}"


def verify_object_ownership(user_id: uuid.UUID | str, object_key: str) -> bool:
    uid = str(uuid.UUID(str(user_id)))
    clean = (object_key or "").lstrip("/")
    if ".." in clean.split("/"):
        return False
    return clean.startswith(f"{uid}/") or clean.startswith(f"tmp/{uid}/")


class MinioObjectStore:
    def __init__(
        self,
        *,
        endpoint: str | None = None,
        access_key: str | None = None,
        secret_key: str | None = None,
        bucket: str | None = None,
        presign_ttl_s: int | None = None,
        temp_expiry_days: int | None = None,
    ) -> None:
        raw_ep = endpoint or os.getenv("MINIO_ENDPOINT", "http://minio:9000")
        parsed = urlparse(raw_ep if "://" in raw_ep else f"http://{raw_ep}")
        self.endpoint_host = parsed.netloc or raw_ep
        self.secure = parsed.scheme == "https"
        self.bucket = bucket or os.getenv("MINIO_BUCKET", "noteforge-files")
        self.presign_ttl_s = int(presign_ttl_s) if presign_ttl_s is not None else int(os.getenv("MINIO_PRESIGN_TTL_SECONDS", "60"))
        self.temp_expiry_days = int(temp_expiry_days) if temp_expiry_days is not None else int(os.getenv("MINIO_TEMP_EXPIRY_DAYS", "3"))
        self.client = Minio(
            self.endpoint_host,
            access_key=access_key or os.environ["MINIO_ROOT_USER"],
            secret_key=secret_key or os.environ["MINIO_ROOT_PASSWORD"],
            secure=self.secure,
        )

    def ensure_private_bucket(self) -> None:
        """Create private bucket (NO public policy) + lifecycle expiration rule for tmp/ objects."""
        if not self.client.bucket_exists(self.bucket):
            self.client.make_bucket(self.bucket)
        # Apply lifecycle expiry for tmp/ prefix
        cfg = LifecycleConfig(
            [
                Rule(
                    ENABLED,
                    rule_filter=Filter(prefix="tmp/"),
                    rule_id="expire-temp-objects",
                    expiration=Expiration(days=self.temp_expiry_days),
                )
            ]
        )
        self.client.set_bucket_lifecycle(self.bucket, cfg)

    def put_user_object(
        self,
        *,
        user_id: uuid.UUID | str,
        project_id: uuid.UUID | str,
        data: bytes,
        content_type: str = "application/octet-stream",
        temp: bool = False,
    ) -> dict[str, Any]:
        if len(data) > MAX_UPLOAD_BYTES:
            raise ValueError(f"Upload exceeds {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit.")
        if content_type not in ALLOWED_CONTENT_TYPES and content_type != "application/octet-stream":
            raise ValueError(f"Disallowed content type: {content_type}")
        key = build_object_key(user_id, project_id, temp=temp)
        digest = hashlib.sha256(data).hexdigest()
        self.client.put_object(
            self.bucket,
            key,
            data=io.BytesIO(data),
            length=len(data),
            content_type=content_type,
            metadata={"sha256": digest, "owner": str(user_id)},
        )
        return {"bucket": self.bucket, "object_key": key, "size_bytes": len(data), "sha256": digest, "content_type": content_type}

    def get_user_object(self, *, user_id: uuid.UUID | str, object_key: str) -> bytes:
        if not verify_object_ownership(user_id, object_key):
            raise PermissionError("Object access denied: ownership check failed.")
        resp = self.client.get_object(self.bucket, object_key)
        try:
            return resp.read()
        finally:
            resp.close()
            resp.release_conn()

    def presign_get_url(self, *, user_id: uuid.UUID | str, object_key: str, ttl_seconds: int | None = None) -> str:
        if not verify_object_ownership(user_id, object_key):
            raise PermissionError("Presign denied: ownership check failed.")
        ttl = min(300, max(10, int(ttl_seconds or self.presign_ttl_s)))
        return self.client.presigned_get_object(self.bucket, object_key, expires=timedelta(seconds=ttl))

    def delete_user_object(self, *, user_id: uuid.UUID | str, object_key: str) -> None:
        if not verify_object_ownership(user_id, object_key):
            raise PermissionError("Delete denied: ownership check failed.")
        self.client.remove_object(self.bucket, object_key)
