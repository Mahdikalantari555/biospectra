"""Local application configuration and path sandboxing.

The backend only reads and writes files below configured roots. Roots come
from ``BIOSPECTRA_DATA_DIR`` (application data) and the optional
``BIOSPECTRA_ALLOWED_PATHS`` list (``:``-separated extra read roots, e.g. a
folder of Sentinel-2 scenes chosen by the user).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from biospectra.core.errors import PathNotAllowedError

_PACKAGE_DIR = Path(__file__).resolve().parent.parent  # .../src/biospectra
_DEFAULT_DATA_DIR = _PACKAGE_DIR.parents[1] / "data"  # .../studio-app/data


def _split_paths(raw: str) -> list[Path]:
    return [Path(item).expanduser() for item in raw.split(os.pathsep) if item.strip()]


@dataclass(frozen=True, slots=True)
class AppConfig:
    data_dir: Path
    allowed_read_roots: tuple[Path, ...] = field(default_factory=tuple)

    @classmethod
    def from_env(cls) -> "AppConfig":
        data_dir = Path(os.environ.get("BIOSPECTRA_DATA_DIR", str(_DEFAULT_DATA_DIR))).resolve()
        extra = _split_paths(os.environ.get("BIOSPECTRA_ALLOWED_PATHS", ""))
        roots = tuple(dict.fromkeys([data_dir, *(p.resolve() for p in extra)]))
        return cls(data_dir=data_dir, allowed_read_roots=roots)

    @property
    def runs_dir(self) -> Path:
        return self.data_dir / "runs"

    @property
    def srf_dir(self) -> Path:
        return self.data_dir / "srf"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    def ensure_directories(self) -> None:
        for path in (self.data_dir, self.runs_dir, self.srf_dir, self.uploads_dir):
            path.mkdir(parents=True, exist_ok=True)

    def check_read_path(self, raw_path: str | Path) -> Path:
        """Resolve ``raw_path`` and require it to live under an allowed root."""
        candidate = Path(raw_path).expanduser()
        if not candidate.is_absolute():
            candidate = (self.data_dir / candidate).resolve()
        else:
            candidate = candidate.resolve()
        for root in self.allowed_read_roots:
            try:
                candidate.relative_to(root)
            except ValueError:
                continue
            return candidate
        raise PathNotAllowedError(
            f"مسیر خارج از محدوده مجاز است: {candidate}",
            details={"allowed_roots": [str(root) for root in self.allowed_read_roots]},
        )


CONFIG = AppConfig.from_env()
