"""Process-local daily budgets for generated output tokens."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from threading import Lock


class GenerationBudgetExceeded(RuntimeError):
    """Raised when a generation reservation would exceed the daily token budget."""


class _Reservation:
    def __init__(
        self,
        budget: "DailyOutputTokenBudget",
        day: date,
        reserved_tokens: int,
        *,
        enforced: bool,
    ) -> None:
        self._budget = budget
        self._day = day
        self._reserved_tokens = reserved_tokens
        self._enforced = enforced
        self._actual_tokens: int | None = None

    def settle(self, actual_tokens: int) -> None:
        """Record actual output tokens; reserved capacity remains locked until exit."""
        if actual_tokens < 0:
            raise ValueError("actual_tokens must not be negative.")
        self._actual_tokens = actual_tokens


class DailyOutputTokenBudget:
    """Atomically reserve output-token capacity against a UTC-day budget.

    A limit of zero disables enforcement. Usage is process-local and resets at
    UTC midnight or when the process restarts.
    """

    def __init__(self) -> None:
        self._lock = Lock()
        self._daily_usage: dict[date, list[int]] = {}

    @contextmanager
    def reserve(
        self, output_token_cap: int, daily_limit: int
    ) -> Iterator[_Reservation]:
        """Reserve a request's maximum output before calling the model."""
        if output_token_cap < 1:
            raise ValueError("output_token_cap must be positive.")
        if daily_limit < 0:
            raise ValueError("daily_limit must not be negative.")

        today = datetime.now(UTC).date()
        enforced = daily_limit > 0
        if enforced:
            with self._lock:
                usage = self._daily_usage.setdefault(today, [0, 0])
                projected = usage[0] + usage[1] + output_token_cap
                if projected > daily_limit:
                    raise GenerationBudgetExceeded(
                        "Daily Ollama output-token budget would be exceeded "
                        f"({projected} > {daily_limit})."
                    )
                usage[1] += output_token_cap

        reservation = _Reservation(self, today, output_token_cap, enforced=enforced)
        try:
            yield reservation
        finally:
            if enforced:
                self._finish(reservation)

    def _finish(self, reservation: _Reservation) -> None:
        with self._lock:
            usage = self._daily_usage[reservation._day]
            usage[1] -= reservation._reserved_tokens
            if reservation._actual_tokens is not None:
                usage[0] += reservation._actual_tokens
            if reservation._day != datetime.now(UTC).date() and usage[1] == 0:
                del self._daily_usage[reservation._day]


daily_output_token_budget = DailyOutputTokenBudget()
