"""Monotonic wall-clock deadlines shared by one research workflow."""

from time import monotonic


class ResearchDeadlineExceeded(TimeoutError):
    """Raised when a research workflow uses its configured time allowance."""


class ResearchDeadline:
    """Track the remaining wall-clock time available to a research run."""

    def __init__(self, timeout_seconds: float) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than zero.")
        self._expires_at = monotonic() + timeout_seconds

    @property
    def expired(self) -> bool:
        """Whether the workflow has reached its deadline."""
        return monotonic() >= self._expires_at

    def remaining_seconds(self) -> float:
        """Return positive remaining seconds or raise when time is exhausted."""
        remaining = self._expires_at - monotonic()
        if remaining <= 0:
            raise ResearchDeadlineExceeded("Research workflow deadline exceeded.")
        return remaining

    def call_timeout(self, maximum_seconds: float) -> float:
        """Bound one blocking provider call by this run's remaining time."""
        return min(maximum_seconds, self.remaining_seconds())

    def check(self) -> None:
        """Raise when the deadline has elapsed."""
        self.remaining_seconds()
