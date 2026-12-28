"""Evidence manifest for manually captured official IDX directory responses.

No network access is performed. Callers must supply the captured response pages
and their observed HTTP metadata.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

from src.universe.pipeline import build_snapshot_from_directory_pages


OFFICIAL_DIRECTORY_URL = "https://www.idx.co.id/id/data-pasar/data-saham/daftar-saham"
CAPTURE_SCHEMA_VERSION = 1


def _canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def build_directory_capture_manifest(
    pages: list[dict[str, Any]],
    *,
    source_url: str,
    retrieved_at: datetime,
    http_status: int,
    content_type: str,
) -> dict[str, Any]:
    """Validate supplied capture metadata and bind it to a normalized snapshot."""
    parsed = urlparse(source_url)
    if parsed.scheme != "https" or parsed.netloc.lower() not in {
        "www.idx.co.id", "idx.co.id"
    }:
        raise ValueError("source_url must use the official HTTPS IDX host")
    if parsed.path.rstrip("/") != urlparse(OFFICIAL_DIRECTORY_URL).path.rstrip("/"):
        raise ValueError("source_url is not the official listed-share directory")
    if http_status != 200:
        raise ValueError("captured HTTP status must be 200")
    if not isinstance(content_type, str) or "json" not in content_type.lower():
        raise ValueError("captured content_type must identify JSON")
    if retrieved_at.tzinfo is None:
        raise ValueError("retrieved_at must be timezone-aware")
    retrieved_utc = retrieved_at.astimezone(timezone.utc)

    snapshot = build_snapshot_from_directory_pages(
        pages,
        source_url=source_url,
        retrieved_at=retrieved_utc,
    )
    pages_sha256 = hashlib.sha256(_canonical_bytes(pages)).hexdigest()
    body = {
        "schema_version": CAPTURE_SCHEMA_VERSION,
        "source_url": source_url,
        "retrieved_at": retrieved_utc.isoformat(),
        "http_status": http_status,
        "content_type": content_type.strip(),
        "page_count": len(pages),
        "raw_pages_sha256": pages_sha256,
        "snapshot_records_sha256": snapshot["records_sha256"],
        "record_count": snapshot["record_count"],
        "snapshot": snapshot,
        "raw_pages": pages,
    }
    return {
        **body,
        "manifest_sha256": hashlib.sha256(_canonical_bytes(body)).hexdigest(),
    }


def validate_directory_capture_manifest(manifest: dict[str, Any]) -> None:
    """Revalidate nested snapshot, raw-page digest, and manifest digest."""
    if not isinstance(manifest, dict):
        raise ValueError("capture manifest must be an object")
    required = {
        "schema_version", "source_url", "retrieved_at", "http_status",
        "content_type", "page_count", "raw_pages_sha256",
        "snapshot_records_sha256", "record_count", "snapshot",
        "manifest_sha256",
    }
    if not required.issubset(manifest):
        raise ValueError("capture manifest is missing required metadata")
    raw_pages = manifest["raw_pages"]
    if not isinstance(raw_pages, list) or len(raw_pages) != manifest["page_count"]:
        raise ValueError("capture manifest raw page count mismatch")
    if hashlib.sha256(_canonical_bytes(raw_pages)).hexdigest() != manifest["raw_pages_sha256"]:
        raise ValueError("capture manifest raw page checksum mismatch")
    snapshot = build_snapshot_from_directory_pages(
        raw_pages,
        source_url=manifest["source_url"],
        retrieved_at=datetime.fromisoformat(manifest["retrieved_at"]),
    )
    if snapshot["records_sha256"] != manifest["snapshot_records_sha256"]:
        raise ValueError("capture manifest snapshot checksum mismatch")
    if snapshot != manifest["snapshot"]:
        raise ValueError("capture manifest snapshot does not match raw pages")
    body = {key: value for key, value in manifest.items()
            if key not in {"manifest_sha256", "raw_pages"}}
    body["raw_pages"] = raw_pages
    if hashlib.sha256(_canonical_bytes(body)).hexdigest() != manifest["manifest_sha256"]:
        raise ValueError("capture manifest checksum does not match content")
