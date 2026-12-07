"""Errors that callers can display without a traceback."""


class TrackerError(Exception):
    """Base application error."""


class StorageError(TrackerError):
    """The saved file cannot be safely read or changed."""


class APIError(TrackerError):
    """A service was unavailable or returned invalid data."""


class ConfigurationError(TrackerError):
    """Explicit endpoint selection or valid settings are required."""
