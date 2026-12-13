"""Deterministic heating domain, independent of Home Assistant and I/O.

All times are monotonic seconds supplied by the caller. Temperature inputs are
Celsius. Valve state is intentionally inferred from relay polarity (NC / NO).
"""

from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass, field
from typing import Any
from uuid import uuid4

EXERCISE_INTERVAL = 14 * 86400
EXERCISE_DURATION = 300


class ValidationError(ValueError):
    """Configuration or user input is invalid."""


def finite(value: Any, low: float, high: float, label: str) -> float:
    if isinstance(value, bool):
        raise ValidationError(label)
    try:
        result = float(value)
    except (TypeError, ValueError) as err:
        raise ValidationError(label) from err
    if not math.isfinite(result) or not low <= result <= high:
        raise ValidationError(label)
    return result


def text(value: Any, label: str, limit: int = 100) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValidationError(label)
    return value.strip()


def boolean(value: Any, label: str) -> bool:
    if not isinstance(value, bool):
        raise ValidationError(label)
    return value


@dataclass(frozen=True)
class ZoneConfig:
    id: str
    name: str
    group: str = ""
    thermostat: str = ""
    source_kind: str = "st1820"
    temperature_sensor: str = ""
    humidity_sensor: str = ""
    contacts: tuple[str, ...] = ()
    contact_pause: bool = False
    valve_protection: bool = False
    contact_delay: float = 600
    frost: bool = False
    frost_target: float = 8
    source_max_age: float = 10800
    sync_target: bool = True
    ventilation: dict = field(default_factory=dict)
    actuator: str = ""
    references: tuple[str, ...] = ()
    polarity: str = "NC"
    temperature_mode: str = "manual"
    manual_offset: float = 0
    fallback_offset: float = 0
    min_on: float = 3600
    min_off: float = 1800
    cold_tolerance: float = 0.3
    hot_tolerance: float = 0.2
    smoothing: float = 600
    max_age: float = 1800
    min_target: float = 5
    max_target: float = 30
    target_step: float = 0.5
    lease_seconds: float = 86400
    renew_seconds: float = 300

    @classmethod
    def parse(cls, data: dict, *, simulation: bool) -> ZoneConfig:
        if not isinstance(data, dict):
            raise ValidationError("zone")
        allowed = set(cls.__dataclass_fields__)
        if set(data) - allowed:
            raise ValidationError("unknown_zone_field")
        raw = {**asdict(cls(id=uuid4().hex, name="Zone")), **data}
        raw["id"] = text(raw["id"], "id", 64)
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", raw["id"]):
            raise ValidationError("id")
        raw["name"] = text(raw["name"], "name")
        if not isinstance(raw["group"], str) or len(raw["group"]) > 100:
            raise ValidationError("group")
        raw["group"] = raw["group"].strip()
        if raw["source_kind"] not in ("st1820", "climate", "sensor"):
            raise ValidationError("source_kind")
        raw["sync_target"] = boolean(raw["sync_target"], "sync_target")
        for key, domain in (
            ("thermostat", "climate"),
            ("actuator", "switch"),
            ("temperature_sensor", "sensor"),
            ("humidity_sensor", "sensor"),
        ):
            if not isinstance(raw[key], str):
                raise ValidationError(key)
            if raw[key] and not re.fullmatch(rf"{domain}\.[a-z0-9_]+", raw[key]):
                raise ValidationError(key)
            required = key == "actuator" or key == (
                "temperature_sensor" if raw["source_kind"] == "sensor" else "thermostat"
            )
            if not simulation and required and not raw[key]:
                raise ValidationError(key)
        if raw["source_kind"] == "sensor":
            raw["thermostat"] = ""
            raw["sync_target"] = False
        else:
            raw["temperature_sensor"] = ""
        if raw["source_kind"] == "st1820":
            raw["sync_target"] = True
        from .ventilation import VentilationConfig

        raw["ventilation"] = asdict(VentilationConfig.parse(raw["ventilation"]))
        contacts = raw["contacts"]
        if (
            not isinstance(contacts, (list, tuple))
            or len(contacts) > 20
            or any(
                not isinstance(x, str) or not re.fullmatch(r"binary_sensor\.[a-z0-9_]+", x) for x in contacts
            )
            or len(set(contacts)) != len(contacts)
        ):
            raise ValidationError("contacts")
        raw["contacts"] = tuple(contacts)
        for key in ("contact_pause", "frost", "valve_protection"):
            raw[key] = boolean(raw[key], key)
        raw["contact_delay"] = finite(raw["contact_delay"], 0, 86400, "contact_delay")
        raw["frost_target"] = finite(raw["frost_target"], 5, 15, "frost_target")
        refs = raw["references"]
        if not isinstance(refs, (list, tuple)) or len(refs) > 20:
            raise ValidationError("references")
        if any(not isinstance(r, str) or not re.fullmatch(r"sensor\.[a-z0-9_]+", r) for r in refs):
            raise ValidationError("references")
        if len(refs) != len(set(refs)):
            raise ValidationError("duplicate_reference")
        raw["references"] = tuple(refs)
        if raw["polarity"] not in ("NC", "NO"):
            raise ValidationError("polarity")
        if raw["temperature_mode"] not in ("manual", "references"):
            raise ValidationError("temperature_mode")
        if raw["temperature_mode"] == "references" and not refs:
            raise ValidationError("references_required")
        bounds = {
            "manual_offset": (-10, 10),
            "fallback_offset": (-10, 10),
            "min_on": (0, 86400),
            "min_off": (0, 86400),
            "cold_tolerance": (0.05, 5),
            "hot_tolerance": (0.05, 5),
            "smoothing": (0, 3600),
            "max_age": (60, 86400),
            "min_target": (5, 35),
            "max_target": (5, 35),
            "target_step": (0.1, 1),
            "lease_seconds": (600, 86400),
            "renew_seconds": (30, 3600),
            "source_max_age": (60, 86400),
        }
        for key, (low, high) in bounds.items():
            raw[key] = finite(raw[key], low, high, key)
        if raw["min_target"] >= raw["max_target"]:
            raise ValidationError("target_range")
        if raw["renew_seconds"] >= raw["lease_seconds"] / 2:
            raise ValidationError("renew_interval")
        if raw["target_step"] not in (0.1, 0.5, 1.0):
            raise ValidationError("target_step")
        return cls(**raw)

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def target_linked(self):
        return self.source_kind == "st1820" or self.source_kind == "climate" and self.sync_target


def validate_assignments(zones: list[ZoneConfig]) -> None:
    for attr in ("id", "thermostat", "actuator"):
        values = [getattr(z, attr) for z in zones if getattr(z, attr)]
        if len(values) != len(set(values)):
            raise ValidationError(f"duplicate_{attr}")


@dataclass(frozen=True)
class Reading:
    value: float | None
    age: float = 0
    available: bool = True

    def valid(self, max_age: float) -> bool:
        return (
            self.available
            and self.value is not None
            and not isinstance(self.value, bool)
            and math.isfinite(self.value)
            and -40 <= self.value <= 85
            and math.isfinite(self.age)
            and -60 <= self.age <= max_age
        )


@dataclass(frozen=True)
class Temperature:
    value: float | None
    source: str
    severity: str | None = None
    issue: str | None = None
    reference_mean: float | None = None
    valid_references: int = 0


def choose_temperature(config: ZoneConfig, wall: Reading, references: list[Reading]) -> Temperature:
    wall_max_age = config.source_max_age if config.source_kind == "sensor" else config.max_age
    if config.temperature_mode == "references":
        values = [r.value for r in references if r.valid(config.max_age)]
        if values:
            mean = sum(values) / len(values)
            missing = len(values) < len(config.references)
            return Temperature(
                mean,
                "references",
                "info" if missing else None,
                "reference_partial" if missing else None,
                mean,
                len(values),
            )
        if wall.valid(wall_max_age):
            return Temperature(wall.value + config.fallback_offset, "fallback", "info", "reference_fallback")
    elif wall.valid(wall_max_age):
        return Temperature(
            wall.value + config.manual_offset,
            {"st1820": "st1820", "climate": "thermostat", "sensor": "sensor"}[config.source_kind],
        )
    return Temperature(None, "none", "alarm", "no_temperature")


def relay_for_open(polarity: str, opened: bool) -> bool:
    return opened if polarity == "NC" else not opened


@dataclass
class ZoneState:
    target: float = 21
    enabled: bool = True
    manual_reopen_pending: bool = False
    opened: bool | None = False
    relay: bool | None = False
    last_transition: float | None = None
    lease_deadline: float | None = None
    last_renewed: float | None = None
    filtered: float | None = None
    filter_source: str = "none"
    last_evaluated: float | None = None
    temperature: Temperature = field(default_factory=lambda: Temperature(None, "none"))
    reason: str = "initializing"
    exercise_until: float | None = None
    blocked_seconds: float = 0
    heating_seconds: float = 0
    cycles: int = 0


class Controller:
    """Hysteresis, dwell times and a local-device lease model.

    A future hardware adapter must implement the lease on the device. This
    release only models its deadline and never claims a physical command.
    """

    def __init__(self, config: ZoneConfig, *, target: float = 21):
        self.config = config
        self.state = ZoneState(
            relay=relay_for_open(config.polarity, False),
        )
        self.set_target(max(config.min_target, min(config.max_target, target)))

    def normalize_target(self, value: Any) -> float:
        value = finite(value, self.config.min_target, self.config.max_target, "target")
        step = self.config.target_step
        # All setpoints are positive. Round halves upwards rather than using
        # Python's even-number tie break (22.5 -> 22 at a one-degree step).
        snapped = round(math.floor(value / step + 0.5 + 1e-9) * step, 2)
        return min(self.config.max_target, max(self.config.min_target, snapped))

    def set_target(self, value: Any) -> float:
        self.state.target = self.normalize_target(value)
        return self.state.target

    def set_enabled(self, value: bool) -> None:
        value = boolean(value, "enabled")
        if not value:
            self.state.manual_reopen_pending = False
        elif not self.state.enabled:
            # Only an explicit OFF -> ON edge releases the current closed dwell.
            # Keep transition timestamps intact for statistics and minimum-on.
            self.state.manual_reopen_pending = self.state.opened is not True
        self.state.enabled = value

    def _switch(self, opened: bool, now: float) -> None:
        s = self.state
        if s.opened != opened:
            s.last_transition = now
            if opened:
                s.cycles += 1
        s.opened = opened
        if opened:
            s.manual_reopen_pending = False
        s.relay = relay_for_open(self.config.polarity, opened)
        if not opened:
            s.lease_deadline = None
            s.last_renewed = None

    def evaluate(
        self,
        now: float,
        wall: Reading,
        references: list[Reading],
        *,
        summer: bool = False,
        running: bool = True,
        actuator_available: bool = True,
        local_timeout: bool = True,
        ventilation_hold: bool = False,
        window_hold: bool = False,
        effective_target: float | None = None,
        exercise_due: bool = False,
        exercise_allowed: bool = False,
    ) -> ZoneState:
        s, c = self.state, self.config
        if not local_timeout:
            s.lease_deadline = s.last_renewed = None
        elapsed = max(0, now - s.last_evaluated) if s.last_evaluated is not None else 0
        if s.opened:
            until = min(now, s.lease_deadline) if s.lease_deadline is not None else now
            s.heating_seconds += max(0, until - (s.last_evaluated if s.last_evaluated is not None else now))
        s.last_evaluated = now
        s.blocked_seconds = 0
        expired = s.opened and s.lease_deadline is not None and now >= s.lease_deadline
        if expired:
            self._switch(False, s.lease_deadline)
            s.reason = "lease_expired"
        if not running:
            s.manual_reopen_pending = False
            s.filtered = None
            s.filter_source = "none"
            s.reason = "lease_expired" if expired or s.reason == "lease_expired" else "controller_paused"
            return s
        s.temperature = choose_temperature(c, wall, references)
        # A maintenance opening has no heat demand. Evaluate real demand
        # first so an existing opening can become a regular heating cycle.
        hold = not s.enabled or ventilation_hold or window_hold
        valid = actuator_available and s.temperature.value is not None
        setpoint = s.target if effective_target is None else effective_target
        if not summer and not hold and valid:
            value = s.temperature.value
            if s.filtered is None or s.filter_source != s.temperature.source or not c.smoothing:
                s.filtered = value
            elif elapsed:
                s.filtered += (1 - math.exp(-elapsed / c.smoothing)) * (value - s.filtered)
            s.filter_source = s.temperature.source
        else:
            s.filtered, s.filter_source = None, "none"
        demand = s.filtered is not None and s.filtered <= setpoint - c.cold_tolerance
        exercising = s.exercise_until is not None
        eligible = not hold and valid and c.valve_protection and exercise_allowed and not demand
        if eligible and (
            (exercising and s.opened and now < s.exercise_until)
            or (not exercising and exercise_due and s.opened is False)
        ):
            if not exercising:
                s.manual_reopen_pending = False
                s.exercise_until = now + EXERCISE_DURATION
                self._switch(True, now)
                if local_timeout:
                    s.last_renewed, s.lease_deadline = now, s.exercise_until
            s.reason = "valve_exercise"
            return s
        if exercising:
            s.exercise_until = None
            if not demand:
                self._switch(False, now)
                if not summer and not hold and valid:
                    s.reason = "exercise_ended"
                    return s
            else:
                # Promote the short device timer without a closing pulse.
                s.last_renewed = None
                if s.opened:
                    s.last_transition = now
        if summer or not s.enabled or ventilation_hold or window_hold:
            s.manual_reopen_pending = False
            s.filtered = None
            s.filter_source = "none"
            self._switch(False, now)
            s.reason = (
                "summer"
                if summer
                else "disabled"
                if not s.enabled
                else "window_open"
                if window_hold
                else "ventilation"
            )
            return s
        if s.temperature.value is None:
            # No lease renewal. Preserve the last command until its local expiry.
            s.filtered = None
            s.filter_source = "none"
            s.reason = "lease_expired" if expired or s.reason == "lease_expired" else "no_temperature"
            return s
        if not actuator_available:
            s.filtered = None
            s.filter_source = "none"
            s.reason = "lease_expired" if expired or s.reason == "lease_expired" else "actuator_unavailable"
            return s
        desired = s.opened
        if s.filtered <= setpoint - c.cold_tolerance:
            desired = True
        elif s.filtered >= setpoint + c.hot_tolerance:
            desired = False
        if desired != s.opened and s.last_transition is not None:
            required = c.min_on if s.opened else 0 if s.manual_reopen_pending else c.min_off
            remaining = max(0, required - (now - s.last_transition))
            if remaining:
                s.blocked_seconds = remaining
                s.reason = "minimum_on" if s.opened else "minimum_off"
                desired = s.opened
            else:
                s.reason = "heating" if desired else "satisfied"
        else:
            s.reason = "heating" if desired else "satisfied"
        self._switch(desired, now)
        if local_timeout and s.opened and (s.last_renewed is None or now - s.last_renewed >= c.renew_seconds):
            s.last_renewed = now
            s.lease_deadline = now + c.lease_seconds
        return s

    def snapshot(self, now: float) -> dict:
        result = asdict(self.state)
        result["lease_remaining"] = (
            max(0, self.state.lease_deadline - now) if self.state.lease_deadline else None
        )
        return result
