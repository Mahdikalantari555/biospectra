"""Domain-specific errors and the backend error taxonomy.

Every expected failure carries a stable machine-readable ``code`` and an HTTP
status so the typed frontend client can react without string matching.
"""

from __future__ import annotations

from typing import Any


class BioSpectraError(Exception):
    """Base class for expected application errors."""

    code = "biospectra_error"
    http_status = 400

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.details: dict[str, Any] = details or {}

    def to_dict(self) -> dict[str, Any]:
        return {"error": self.code, "message": str(self), "details": self.details}


class ValidationError(BioSpectraError, ValueError):
    """Raised when scientific inputs violate a declared contract."""

    code = "validation_error"
    http_status = 422


class ModelUnavailableError(BioSpectraError):
    """Raised when the optional physical-model dependency is unavailable."""

    code = "model_unavailable"
    http_status = 503


class ModelExecutionError(BioSpectraError):
    """Raised when the physical model fails while executing a valid input."""

    code = "model_execution_error"
    http_status = 400


class SRFError(ValidationError):
    """Raised when spectral-response data are missing, invalid or not allowed."""

    code = "srf_error"
    http_status = 422


class NotFoundError(BioSpectraError):
    """Raised when a requested record or artifact does not exist."""

    code = "not_found"
    http_status = 404


class ConflictError(BioSpectraError):
    """Raised when a request conflicts with current application state."""

    code = "conflict"
    http_status = 409


class DependencyUnavailableError(BioSpectraError):
    """Raised when an optional runtime dependency (e.g. rasterio) is missing."""

    code = "dependency_unavailable"
    http_status = 503


class PathNotAllowedError(BioSpectraError):
    """Raised when a file path falls outside the configured sandbox."""

    code = "path_not_allowed"
    http_status = 403


class JobCancelled(BioSpectraError):
    """Raised inside cooperative cancellation checkpoints."""

    code = "job_cancelled"
    http_status = 409
