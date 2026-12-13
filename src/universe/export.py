"""Portable JSON export envelope for a verified IDX universe audit artifact."""
from __future__ import annotations

import hashlib
from typing import Any

from src.universe.artifact import serialize_universe_audit_artifact


EXPORT_FORMAT = "idx-universe-audit-json"
EXPORT_VERSION = 1


def build_universe_audit_export(artifact: dict[str, Any]) -> dict[str, Any]:
    """Prepare a deterministic export descriptor and validated JSON payload."""
    payload = serialize_universe_audit_artifact(artifact)
    payload_bytes = payload.encode("utf-8")
    export_sha256 = hashlib.sha256(payload_bytes).hexdigest()
    current_hash = artifact["current_snapshot"]["records_sha256"]
    filename = f"idx-universe-audit-{current_hash[:12]}.json"
    return {
        "format": EXPORT_FORMAT,
        "export_version": EXPORT_VERSION,
        "filename": filename,
        "media_type": "application/json; charset=utf-8",
        "encoding": "utf-8",
        "byte_length": len(payload_bytes),
        "export_sha256": export_sha256,
        "payload": payload,
    }


def validate_universe_audit_export(export: dict[str, Any]) -> str:
    """Validate export descriptor, payload digest, and nested artifact integrity."""
    if not isinstance(export, dict):
        raise ValueError("export must be an object")
    required = {
        "format", "export_version", "filename", "media_type",
        "encoding", "byte_length", "export_sha256", "payload",
    }
    if not required.issubset(export):
        raise ValueError("export is missing required metadata")
    if export["format"] != EXPORT_FORMAT or export["export_version"] != EXPORT_VERSION:
        raise ValueError("unsupported universe audit export format")
    if export["encoding"] != "utf-8":
        raise ValueError("unsupported export encoding")
    if not isinstance(export["payload"], str):
        raise ValueError("export payload must be a string")

    payload_bytes = export["payload"].encode("utf-8")
    if len(payload_bytes) != export["byte_length"]:
        raise ValueError("export byte_length does not match payload")
    if hashlib.sha256(payload_bytes).hexdigest() != export["export_sha256"]:
        raise ValueError("export checksum does not match payload")

    # Parse and validate the nested audit artifact before accepting the export.
    import json
    from src.universe.artifact import serialize_universe_audit_artifact

    try:
        artifact = json.loads(export["payload"])
    except json.JSONDecodeError as exc:
        raise ValueError("export payload is not valid JSON") from exc
    canonical_payload = serialize_universe_audit_artifact(artifact)
    if canonical_payload != export["payload"]:
        raise ValueError("export payload is not in canonical serialized form")
    expected_filename = (
        f"idx-universe-audit-{artifact['current_snapshot']['records_sha256'][:12]}.json"
    )
    if export["filename"] != expected_filename:
        raise ValueError("export filename does not match snapshot identity")
    return export["payload"]
