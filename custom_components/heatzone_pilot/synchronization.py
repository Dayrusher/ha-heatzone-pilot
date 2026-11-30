"""Setpoint synchronization with acknowledgements and no deferred offline writes."""

import math
from dataclasses import dataclass

from .core import ValidationError, finite


@dataclass
class SetpointSync:
    target: float = 21
    pending: float | None = None
    pending_since: float | None = None
    old_wall: float | None = None
    failed_target: float | None = None
    status: str = "initializing"
    timeout: float = 15

    def request(self, value: float, wall: float | None, now: float, *, online: bool) -> float:
        if not online:
            self.status = "offline"
            raise ValidationError("thermostat_offline")
        value = finite(value, 5, 35, "target")
        if self.pending is not None:
            raise ValidationError("synchronization_pending")
        self.old_wall, self.pending, self.pending_since = wall, value, now
        self.failed_target = None
        self.status = "pending"
        return value

    def observe(self, wall: float | None, now: float, *, online: bool) -> float:
        if not online:
            self.fail("offline")
            return self.target
        if wall is None or not math.isfinite(wall) or not 5 <= wall <= 35:
            self.fail("invalid_wall_target")
            return self.target
        if self.pending is not None:
            if abs(wall - self.pending) < 0.049:
                self.target = wall
                self.pending = self.pending_since = None
                self.failed_target = None
                self.status = "synchronized"
            elif self.old_wall is not None and abs(wall - self.old_wall) >= 0.049:
                # A different device value (physical edit or normalization) wins.
                self.target = wall
                self.pending = self.pending_since = None
                self.failed_target = None
                self.status = "device_changed"
            elif self.pending_since is not None and now - self.pending_since >= self.timeout:
                self.target = wall
                self.fail("not_confirmed")
            return self.target
        self.target = wall
        # An unchanged old setpoint does not resolve a failed write. Keep the
        # failure visible until a new request or a different device value arrives.
        if self.status != "not_confirmed" or self.old_wall is None or abs(wall - self.old_wall) >= 0.049:
            self.status = "synchronized"
            self.failed_target = None
        return self.target

    def fail(self, reason: str = "failed") -> None:
        self.failed_target = self.pending if reason == "not_confirmed" else None
        self.pending = self.pending_since = None
        self.status = reason
