class IngestionError(Exception):
    """Base exception for data ingestion errors."""


class IngestionValidationError(IngestionError):
    """Raised when uploaded file or request data fails validation."""


class FileTooLargeError(IngestionError):
    """Raised when an uploaded file exceeds configured size limits."""


class ResourceNotFoundError(IngestionError):
    """Raised when a requested dataset, data source, or import job is not found."""


class DatabaseConnectionError(IngestionError):
    """Raised when connecting to or reading from an external database fails."""


class AccessDeniedError(IngestionError):
    """Raised when an authenticated user is not authorized to access a resource."""
