"""Application singletons: model, SRF catalog, run store and job manager."""

from __future__ import annotations

import json
from pathlib import Path

from biospectra.core.config import CONFIG
from biospectra.core.errors import SRFError
from biospectra.execution.jobs import JobManager
from biospectra.models.prosail_adapter import ProsailForwardModel
from biospectra.observation.srf import SRFCatalog, build_default_catalog
from biospectra.storage.runs import RunStore

CONFIG.ensure_directories()

MODEL = ProsailForwardModel()
STORE = RunStore(CONFIG.runs_dir)
JOBS = JobManager(STORE)


def _build_catalog() -> SRFCatalog:
    catalog = build_default_catalog()
    # Re-register SRF sets imported by earlier sessions (sidecar JSON files).
    for sidecar in sorted(CONFIG.srf_dir.glob("*.json")):
        try:
            meta = json.loads(sidecar.read_text(encoding="utf-8"))
            csv_path = CONFIG.srf_dir / meta["csv"]
            if not csv_path.is_file():
                continue
            catalog.import_csv(
                str(meta["id"]),
                csv_path,
                source=str(meta["source"]),
                version=str(meta["version"]),
                authority=meta.get("authority", "authoritative"),
            )
        except (OSError, ValueError, KeyError, SRFError, json.JSONDecodeError):
            continue  # a corrupt sidecar must not prevent startup
    return catalog


CATALOG = _build_catalog()


def srf_lookup(srf_id: str):
    return CATALOG.get(srf_id)


def srf_available(srf_id: str) -> bool:
    try:
        CATALOG.get(srf_id)
    except Exception:
        return False
    return True
