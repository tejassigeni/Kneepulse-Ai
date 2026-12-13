"""Domain exceptions mapped cleanly to HTTP error responses at the API boundary."""


class DomainError(Exception):
    """Base domain exception."""

    status_code: int = 400
    error_code: str = "domain_error"

    def __init__(self, message: str, *, details: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details


class NotFoundError(DomainError):
    status_code = 404
    error_code = "not_found"


class ConflictError(DomainError):
    status_code = 409
    error_code = "conflict"


class SessionClosedError(DomainError):
    status_code = 409
    error_code = "session_closed"


class ValidationDomainError(DomainError):
    status_code = 422
    error_code = "validation_error"


class AuthenticationError(DomainError):
    status_code = 401
    error_code = "unauthorized"


class AuthorizationError(DomainError):
    status_code = 403
    error_code = "forbidden"
