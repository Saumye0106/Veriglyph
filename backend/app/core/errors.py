"""Typed exceptions. API handlers map these to HTTP status codes."""


class AppError(Exception):
    """Base class for errors the application raises on purpose."""


class ValidationFailed(AppError):
    """Input is not acceptable (for example a float inside an audit event)."""


class AuditChainBroken(AppError):
    """The audit hash chain does not verify."""

    def __init__(self, event_id: int, reason: str) -> None:
        super().__init__(f"audit chain broken at event {event_id}: {reason}")
        self.event_id = event_id
        self.reason = reason
