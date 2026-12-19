"""Provenance helpers shared by results, experiments and exports."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

import biospectra


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def software_version() -> str:
    return str(getattr(biospectra, "__version__", "unknown"))


def stable_hash(payload: Any) -> str:
    """SHA-256 of a canonical JSON encoding; used to fingerprint inputs."""
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()[:16]


def base_provenance() -> dict[str, Any]:
    return {
        "software": "biospectra-studio",
        "software_version": software_version(),
        "created_at": utc_now_iso(),
    }
