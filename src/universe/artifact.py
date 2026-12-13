"""Combined, verifiable audit artifact for two IDX universe snapshots."""
from __future__ import annotations

import hashlib
import json
from typing import Any

from src.universe.audit_report import build_universe_audit_report
from src.universe.diff import diff_universe_snapshots
from src.universe.history import (
    build_change_history_entry,
    serialize_change_history_entry,
)
from src.universe.snapshot import serialize_directory_snapshot


ARTIFACT_SCHEMA_VERSION = 1


def _canonical_json(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def build_universe_audit_artifact(
    previous: dict[str, Any],
    current: dict[str, Any],
) -> dict[str, Any]:
    """Bundle validated snapshots, current audit, diff, and history entry."""
    serialize_directory_snapshot(previous)
    serialize_directory_snapshot(current)
    diff = diff_universe_snapshots(previous, current)
    history = build_change_history_entry(previous, current)
    body = {
        "schema_version": ARTIFACT_SCHEMA_VERSION,
        "previous_snapshot": previous,
        "current_snapshot": current,
        "current_audit_report": build_universe_audit_report(current["records"]),
        "snapshot_diff": diff,
        "change_history_entry": history,
    }
    return {
        **body,
        "artifact_sha256": hashlib.sha256(_canonical_json(body)).hexdigest(),
    }


def serialize_universe_audit_artifact(artifact: dict[str, Any]) -> str:
    """Validate nested checksums and artifact checksum before serialization."""
    if not isinstance(artifact, dict):
        raise ValueError("audit artifact must be an object")
    required = {
        "schema_version", "previous_snapshot", "current_snapshot",
        "current_audit_report", "snapshot_diff", "change_history_entry",
        "artifact_sha256",
    }
    if not required.issubset(artifact):
        raise ValueError("audit artifact is missing required metadata")

    serialize_directory_snapshot(artifact["previous_snapshot"])
    serialize_directory_snapshot(artifact["current_snapshot"])
    serialize_change_history_entry(artifact["change_history_entry"])

    body = {key: value for key, value in artifact.items() if key != "artifact_sha256"}
    expected = hashlib.sha256(_canonical_json(body)).hexdigest()
    if artifact["artifact_sha256"] != expected:
        raise ValueError("audit artifact checksum does not match content")
    return json.dumps(artifact, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
