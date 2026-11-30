"""Cumulative valve observations; never restore an assumed live valve state."""

from dataclasses import dataclass

from .core import ValidationError, finite


@dataclass
class ValveStatistics:
    heating_seconds: float = 0
    cycles: int = 0
    opened: bool | None = None
    observed_at: float | None = None
    deadline: float | None = None

    def observe(self, opened: bool | None, now: float, deadline: float | None = None):
        # A missing report breaks the observation interval. Do not estimate
        # heating time or invent an opening across an outage/restart.
        if opened is not None and self.opened is True and self.observed_at is not None:
            until = min(now, self.deadline) if self.deadline is not None else now
            self.heating_seconds += max(0, until - self.observed_at)
        if opened is True and self.opened is False:
            self.cycles += 1
        self.opened, self.observed_at, self.deadline = opened, now, deadline

    def export(self):
        return {"heating_seconds": self.heating_seconds, "cycles": self.cycles}

    @classmethod
    def restore(cls, data):
        if not isinstance(data, dict) or set(data) - {"heating_seconds", "cycles"}:
            raise ValidationError("statistics_storage")
        seconds = finite(data.get("heating_seconds", 0), 0, 1e12, "statistics_storage")
        cycles = data.get("cycles", 0)
        if isinstance(cycles, bool) or not isinstance(cycles, int) or not 0 <= cycles <= 10**12:
            raise ValidationError("statistics_storage")
        return cls(heating_seconds=seconds, cycles=cycles)
