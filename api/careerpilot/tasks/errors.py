"""How a background task says it didn't work out."""

from datetime import datetime


class TaskError(Exception):
    """An expected failure, with whether trying again makes sense and from when."""

    def __init__(
        self, message: str, *, retryable: bool = True, retry_at: datetime | None = None
    ) -> None:
        super().__init__(message)
        self.retryable = retryable
        self.retry_at = retry_at
