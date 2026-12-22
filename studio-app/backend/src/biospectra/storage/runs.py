"""Run-record persistence: configuration, logs, status and artifact references."""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

from biospectra.core.errors import NotFoundError, ValidationError

_RUN_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")
_SAFE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def validate_run_id(run_id: str) -> str:
    if not _RUN_ID_PATTERN.match(run_id):
        raise ValidationError(f"Invalid run id: {run_id!r}")
    return run_id


class RunStore:
    """Filesystem store: ``{root}/{run_id}.json`` plus ``{root}/{run_id}/`` artifacts."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _record_path(self, run_id: str) -> Path:
        return self.root / f"{validate_run_id(run_id)}.json"

    def artifacts_dir(self, run_id: str) -> Path:
        path = self.root / validate_run_id(run_id)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def save(self, record: dict[str, Any]) -> Path:
        run_id = validate_run_id(str(record.get("run_id", "")))
        target = self._record_path(run_id)
        payload = json.dumps(record, ensure_ascii=False, indent=2, default=str)
        # Atomic replace so a crash never leaves a truncated record.
        fd, tmp_name = tempfile.mkstemp(dir=self.root, prefix=f".{run_id}-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
            os.replace(tmp_name, target)
        except BaseException:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise
        return target

    def load(self, run_id: str) -> dict[str, Any]:
        path = self._record_path(run_id)
        if not path.is_file():
            raise NotFoundError(f"Run not found: {run_id}")
        with path.open("r", encoding="utf-8") as handle:
            record = json.load(handle)
        if not isinstance(record, dict):
            raise ValidationError(f"Corrupt run record: {run_id}")
        return record

    def exists(self, run_id: str) -> bool:
        try:
            return self._record_path(run_id).is_file()
        except ValidationError:
            return False

    def list(self) -> list[dict[str, Any]]:
        summaries: list[dict[str, Any]] = []
        for path in sorted(self.root.glob("*.json")):
            try:
                with path.open("r", encoding="utf-8") as handle:
                    record = json.load(handle)
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(record, dict):
                continue
            meta = record.get("metadata") or {}
            summaries.append(
                {
                    "run_id": record.get("run_id", path.stem),
                    "kind": record.get("kind"),
                    "state": record.get("state"),
                    "created_at": record.get("created_at"),
                    "finished_at": record.get("finished_at"),
                    "message": record.get("message", ""),
                    "error": record.get("error"),
                    "title": meta.get("title", ""),
                    "notes": meta.get("notes", ""),
                    "tags": list(meta.get("tags") or []),
                }
            )
        summaries.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
        return summaries

    def summary(self, run_id: str) -> dict[str, Any]:
        record = self.load(run_id)
        meta = record.get("metadata") or {}
        return {
            "run_id": record.get("run_id", run_id),
            "kind": record.get("kind"),
            "state": record.get("state"),
            "created_at": record.get("created_at"),
            "finished_at": record.get("finished_at"),
            "message": record.get("message", ""),
            "error": record.get("error"),
            "title": meta.get("title", ""),
            "notes": meta.get("notes", ""),
            "tags": list(meta.get("tags") or []),
        }

    def update_metadata(
        self,
        run_id: str,
        *,
        title: str | None = None,
        notes: str | None = None,
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        record = self.load(run_id)
        meta = dict(record.get("metadata") or {})
        if title is not None:
            meta["title"] = str(title)
        if notes is not None:
            meta["notes"] = str(notes)
        if tags is not None:
            meta["tags"] = [str(tag).strip() for tag in tags if str(tag).strip()]
        record["metadata"] = meta
        self.save(record)
        return self.summary(run_id)

    def delete(self, run_id: str) -> bool:
        path = self._record_path(run_id)
        if not path.is_file():
            raise NotFoundError(f"Run not found: {run_id}")
        path.unlink()
        artifacts_dir = self.root / validate_run_id(run_id)
        if artifacts_dir.is_dir():
            shutil.rmtree(artifacts_dir)
        return True

    def write_artifact_text(self, run_id: str, name: str, content: str) -> str:
        path = self._artifact_path(run_id, name)
        path.write_text(content, encoding="utf-8")
        return name

    def write_artifact_bytes(self, run_id: str, name: str, content: bytes) -> str:
        path = self._artifact_path(run_id, name)
        path.write_bytes(content)
        return name

    def read_artifact_text(self, run_id: str, name: str) -> str:
        return self._artifact_path(run_id, name).read_text(encoding="utf-8")

    def artifact_path(self, run_id: str, name: str) -> Path:
        path = self._artifact_path(run_id, name)
        if not path.is_file():
            raise NotFoundError(f"Artifact not found: {name}")
        return path

    def list_artifacts(self, run_id: str) -> list[dict[str, Any]]:
        directory = self.artifacts_dir(run_id)
        items = []
        for path in sorted(directory.rglob("*")):
            if path.is_file():
                items.append(
                    {
                        "name": str(path.relative_to(directory)),
                        "size": path.stat().st_size,
                    }
                )
        return items

    def _artifact_path(self, run_id: str, name: str) -> Path:
        validate_run_id(run_id)
        path = Path(name)
        parts = path.parts
        # Reject traversal, absolute names and hidden segments; artifacts live
        # under the run directory only.
        if path.is_absolute() or not parts or any(part in ("..", "") for part in parts):
            raise ValidationError(f"Invalid artifact name: {name!r}")
        if any(part.startswith(".") for part in parts):
            raise ValidationError(f"Invalid artifact name: {name!r}")
        base = self.artifacts_dir(run_id).resolve()
        target = (base / name).resolve()
        try:
            target.relative_to(base)
        except ValueError as exc:
            raise ValidationError(f"Invalid artifact name: {name!r}") from exc
        target.parent.mkdir(parents=True, exist_ok=True)
        return target
