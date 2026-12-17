"""Domain-specific errors exposed by the backend."""


class BioSpectraError(Exception):
    """Base class for expected application errors."""


class ModelUnavailableError(BioSpectraError):
    """Raised when the optional physical-model dependency is unavailable."""


class ValidationError(BioSpectraError, ValueError):
    """Raised when scientific inputs violate a declared contract."""
