"""Thin Amazon S3 media storage adapter for Attachments, RagDocuments, and generated images."""

from __future__ import annotations

import base64
from collections import OrderedDict
from collections.abc import Sequence
import threading
from typing import Any, Protocol, runtime_checkable

from django.conf import settings


def build_s3_uri(bucket: str, key: str) -> str:
    """Build a canonical s3://bucket/key URI."""
    clean_bucket = bucket.strip().strip('/')
    clean_key = key.lstrip('/')
    return f's3://{clean_bucket}/{clean_key}'


def parse_s3_uri(uri_or_key: str) -> tuple[str, str] | None:
    """Parse a canonical s3://bucket/key URI into (bucket, key), or None if not an s3:// URI."""
    raw = str(uri_or_key or '').strip()
    if not raw.startswith('s3://'):
        return None
    rest = raw[5:]
    if '/' not in rest:
        return None
    bucket, key = rest.split('/', 1)
    if not bucket or not key:
        return None
    return bucket, key


@runtime_checkable
class MediaStorageAdapter(Protocol):
    """Storage seam for binary media objects using canonical keys/URIs and on-read presigned URLs."""

    def put_bytes(self, *, key: str, data: bytes, content_type: str) -> str:
        """Persist binary bytes at key and return canonical s3:// URI."""
        ...

    def get_bytes(self, key_or_uri: str) -> bytes:
        """Read binary bytes for the given canonical key or s3:// URI."""
        ...

    def generate_presigned_url(self, key_or_uri: str, *, expires_in: int | None = None) -> str:
        """Mint a short-lived HTTPS presigned URL (or fallback URL) for key_or_uri."""
        ...

    def delete_objects(self, keys_or_uris: Sequence[str]) -> int:
        """Delete objects identified by canonical keys or s3:// URIs."""
        ...


class S3MediaStorageAdapter:
    """Amazon S3 implementation of MediaStorageAdapter using boto3."""

    def __init__(
        self,
        *,
        bucket: str,
        region: str = 'us-east-1',
        endpoint_url: str = '',
        access_key_id: str = '',
        secret_access_key: str = '',
        presigned_ttl_seconds: int = 900,
        s3_client: Any | None = None,
    ) -> None:
        self.bucket = bucket.strip()
        self.region = region.strip() or 'us-east-1'
        self.endpoint_url = endpoint_url.strip()
        self.access_key_id = access_key_id.strip()
        self.secret_access_key = secret_access_key.strip()
        self.presigned_ttl_seconds = max(60, int(presigned_ttl_seconds))
        self._client = s3_client

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        import boto3

        kwargs: dict[str, Any] = {'region_name': self.region}
        if self.endpoint_url:
            kwargs['endpoint_url'] = self.endpoint_url
        if self.access_key_id and self.secret_access_key:
            kwargs['aws_access_key_id'] = self.access_key_id
            kwargs['aws_secret_access_key'] = self.secret_access_key
        self._client = boto3.client('s3', **kwargs)
        return self._client

    def _resolve_bucket_and_key(self, key_or_uri: str) -> tuple[str, str]:
        parsed = parse_s3_uri(key_or_uri)
        if parsed is not None:
            return parsed
        return self.bucket, str(key_or_uri).lstrip('/')

    def put_bytes(self, *, key: str, data: bytes, content_type: str) -> str:
        clean_key = key.lstrip('/')
        self._get_client().put_object(
            Bucket=self.bucket,
            Key=clean_key,
            Body=data,
            ContentType=content_type,
        )
        return build_s3_uri(self.bucket, clean_key)

    def get_bytes(self, key_or_uri: str) -> bytes:
        bucket, key = self._resolve_bucket_and_key(key_or_uri)
        response = self._get_client().get_object(Bucket=bucket, Key=key)
        body = response['Body']
        return bytes(body.read())

    def generate_presigned_url(self, key_or_uri: str, *, expires_in: int | None = None) -> str:
        bucket, key = self._resolve_bucket_and_key(key_or_uri)
        ttl = max(60, int(expires_in)) if expires_in is not None else self.presigned_ttl_seconds
        return str(
            self._get_client().generate_presigned_url(
                'get_object',
                Params={'Bucket': bucket, 'Key': key},
                ExpiresIn=ttl,
            )
        )

    def delete_objects(self, keys_or_uris: Sequence[str]) -> int:
        grouped: dict[str, list[str]] = {}
        for item in keys_or_uris:
            raw = str(item or '').strip()
            if not raw:
                continue
            bucket, key = self._resolve_bucket_and_key(raw)
            if bucket and key:
                grouped.setdefault(bucket, []).append(key)

        deleted_count = 0
        client = self._get_client()
        for bucket, keys in grouped.items():
            unique_keys = list(dict.fromkeys(keys))
            response = client.delete_objects(
                Bucket=bucket,
                Delete={'Objects': [{'Key': key} for key in unique_keys]},
            )
            deleted = response.get('Deleted') if isinstance(response, dict) else None
            deleted_count += len(deleted) if isinstance(deleted, list) else len(unique_keys)
        return deleted_count


class InMemoryMediaStorageAdapter:
    """Bounded in-memory fallback adapter used when ENV_S3_BUCKET is not configured."""

    def __init__(self, *, bucket: str = 'local-dev', max_items: int = 200) -> None:
        self.bucket = bucket
        self._max_items = max(1, max_items)
        self._lock = threading.Lock()
        self._objects: OrderedDict[str, tuple[bytes, str]] = OrderedDict()

    def put_bytes(self, *, key: str, data: bytes, content_type: str) -> str:
        clean_key = key.lstrip('/')
        with self._lock:
            self._objects[clean_key] = (data, content_type)
            while len(self._objects) > self._max_items:
                self._objects.popitem(last=False)
        return build_s3_uri(self.bucket, clean_key)

    def get_bytes(self, key_or_uri: str) -> bytes:
        parsed = parse_s3_uri(key_or_uri)
        key = parsed[1] if parsed is not None else str(key_or_uri).lstrip('/')
        with self._lock:
            entry = self._objects.get(key)
        if entry is None:
            raise FileNotFoundError(f'Object not found in memory storage: {key}')
        return entry[0]

    def generate_presigned_url(self, key_or_uri: str, *, expires_in: int | None = None) -> str:
        _ = expires_in
        parsed = parse_s3_uri(key_or_uri)
        key = parsed[1] if parsed is not None else str(key_or_uri).lstrip('/')
        with self._lock:
            entry = self._objects.get(key)
        if entry is None:
            return ''
        raw_bytes, content_type = entry
        encoded = base64.b64encode(raw_bytes).decode('ascii')
        return f'data:{content_type};base64,{encoded}'

    def delete_objects(self, keys_or_uris: Sequence[str]) -> int:
        deleted = 0
        with self._lock:
            for item in keys_or_uris:
                parsed = parse_s3_uri(item)
                key = parsed[1] if parsed is not None else str(item).lstrip('/')
                if key in self._objects:
                    del self._objects[key]
                    deleted += 1
        return deleted


_fallback_memory_storage = InMemoryMediaStorageAdapter()


def get_media_storage() -> MediaStorageAdapter:
    """Return configured S3MediaStorageAdapter or in-memory fallback when S3_BUCKET is unset."""
    bucket = str(getattr(settings, 'S3_BUCKET', '') or '').strip()
    if bucket:
        return S3MediaStorageAdapter(
            bucket=bucket,
            region=str(getattr(settings, 'S3_REGION', 'us-east-1') or 'us-east-1'),
            endpoint_url=str(getattr(settings, 'S3_ENDPOINT_URL', '') or ''),
            access_key_id=str(getattr(settings, 'S3_ACCESS_KEY_ID', '') or ''),
            secret_access_key=str(getattr(settings, 'S3_SECRET_ACCESS_KEY', '') or ''),
            presigned_ttl_seconds=int(getattr(settings, 'S3_PRESIGNED_TTL_SECONDS', 900) or 900),
        )
    return _fallback_memory_storage


def collect_s3_targets(
    *,
    attachments: Sequence[Any] = (),
    rag_documents: Sequence[Any] = (),
    turns: Sequence[Any] = (),
) -> list[str]:
    """Collect canonical S3 keys/URIs from Attachments, RagDocuments, and Turn artifacts."""
    targets: list[str] = []
    for att in attachments:
        key_or_uri = getattr(att, 's3_uri', '') or getattr(att, 's3_key', '')
        if key_or_uri:
            targets.append(key_or_uri)
    for doc in rag_documents:
        key_or_uri = getattr(doc, 's3_uri', '') or getattr(doc, 's3_key', '')
        if key_or_uri:
            targets.append(key_or_uri)
    for turn in turns:
        for artifact in (getattr(turn, 'artifacts', None) or []):
            if isinstance(artifact, dict):
                key_or_uri = artifact.get('s3_uri') or artifact.get('s3_key')
                if key_or_uri:
                    targets.append(str(key_or_uri))
    return targets
