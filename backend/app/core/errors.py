"""Application errors. Each carries the HTTP status and a stable code the API puts in the error body."""


class AppError(Exception):
    status = 500
    code = "internal_error"


class ValidationFailed(AppError):
    status = 422
    code = "validation_failed"


class NotFound(AppError):
    status = 404
    code = "not_found"


class Conflict(AppError):
    status = 409
    code = "conflict"


class AuthFailed(AppError):
    status = 401
    code = "auth_failed"


class PermissionDenied(AppError):
    status = 403
    code = "forbidden"


class TooManyAttempts(AppError):
    status = 429
    code = "too_many_attempts"


class NotConfigured(AppError):
    status = 503
    code = "not_configured"


class AuditChainBroken(AppError):
    """The audit hash chain does not verify."""

    status = 500
    code = "audit_chain_broken"

    def __init__(self, event_id: int, reason: str) -> None:
        super().__init__(f"audit chain broken at event {event_id}: {reason}")
        self.event_id = event_id
        self.reason = reason
