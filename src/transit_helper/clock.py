"""Clock abstraction so that 'now' can be fixed for reproducible demos and tests."""
from __future__ import annotations

from datetime import datetime


class SystemClock:
    def now(self) -> datetime:
        return datetime.now().replace(second=0, microsecond=0)


class FixedClock:
    """Always returns the same instant. Used by tests and the evidence runner."""

    def __init__(self, fixed: datetime):
        self._fixed = fixed.replace(second=0, microsecond=0)

    def now(self) -> datetime:
        return self._fixed

    def set(self, fixed: datetime) -> None:
        self._fixed = fixed.replace(second=0, microsecond=0)


def parse_clock_arg(value: str | None):
    """'2026-12-07 08:30' -> FixedClock, None -> SystemClock."""
    if not value:
        return SystemClock()
    return FixedClock(datetime.strptime(value, "%Y-%m-%d %H:%M"))
