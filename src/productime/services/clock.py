"""Injectable time source so scheduling can be tested without waiting."""

import time
from datetime import datetime, timedelta
from typing import Protocol


class Clock(Protocol):
    def elapsed_ns(self) -> int: ...

    def now(self) -> datetime: ...


class SystemClock:
    def elapsed_ns(self) -> int:
        """Linux boot time includes suspend and ignores changes to the calendar clock."""
        return time.clock_gettime_ns(time.CLOCK_BOOTTIME)

    def now(self) -> datetime:
        return datetime.now()


class FakeClock:
    """Advance elapsed time independently of calendar corrections."""

    def __init__(self, start: datetime):
        self._start = start
        self._elapsed_ns = 1_000_000_000_000
        self._wall_offset_ns = 0

    def advance(self, seconds: float) -> None:
        delta = round(seconds * 1_000_000_000)
        self._elapsed_ns += delta
        self._wall_offset_ns += delta

    def suspend(self, seconds: float) -> None:
        self.advance(seconds)

    def shift_wall(self, seconds: float) -> None:
        """Simulate the user or NTP changing the system clock."""
        self._wall_offset_ns += round(seconds * 1_000_000_000)

    def elapsed_ns(self) -> int:
        return self._elapsed_ns

    def now(self) -> datetime:
        return self._start + timedelta(microseconds=self._wall_offset_ns // 1000)
