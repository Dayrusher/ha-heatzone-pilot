"""Conservative, report-driven airing inference; never a window contact."""

import math
from collections import deque
from dataclasses import asdict, dataclass

from .core import ValidationError, boolean, finite


@dataclass(frozen=True)
class VentilationConfig:
    enabled: bool = False
    auto_pause: bool = False
    notifications: bool = True
    reminder_enabled: bool = True
    use_humidity: bool = True
    window_seconds: float = 600
    temperature_drop: float = 0.8
    humidity_drop: float = 0.5
    temperature_only_drop: float = 1.5
    confirm_seconds: float = 60
    recovery_rise: float = 0.4
    recovery_seconds: float = 300
    notify_after: float = 600
    remind_after: float = 1200
    repeat_seconds: float = 0
    max_sample_age: float = 1800
    pair_skew: float = 120
    max_pause: float = 3600

    @classmethod
    def parse(cls, data):
        if not isinstance(data, dict) or set(data) - set(cls.__dataclass_fields__):
            raise ValidationError("ventilation_config")
        raw = {**asdict(cls()), **data}
        for key in ("enabled", "auto_pause", "notifications", "reminder_enabled", "use_humidity"):
            raw[key] = boolean(raw[key], key)
        bounds = {
            "window_seconds": (120, 3600),
            "temperature_drop": (0.1, 10),
            "humidity_drop": (0.1, 10),
            "temperature_only_drop": (0.1, 10),
            "confirm_seconds": (0, 900),
            "recovery_rise": (0.1, 5),
            "recovery_seconds": (0, 1800),
            "notify_after": (0, 86400),
            "remind_after": (0, 86400),
            "repeat_seconds": (0, 86400),
            "max_sample_age": (60, 14400),
            "pair_skew": (0, 3600),
            "max_pause": (60, 14400),
        }
        for key, (low, high) in bounds.items():
            raw[key] = finite(raw[key], low, high, key)
        if raw["temperature_only_drop"] < raw["temperature_drop"]:
            raise ValidationError("ventilation_temperature_thresholds")
        if raw["reminder_enabled"] and raw["remind_after"] < raw["notify_after"]:
            raise ValidationError("ventilation_notification_times")
        return cls(**raw)


def absolute_humidity(temperature, humidity):
    """Approximate g/m³ from Celsius and RH%, suitable for indoor trend checks."""
    if not valid_number(temperature, -40, 85) or not valid_number(humidity, 0, 100):
        return None
    vapor_pressure = humidity / 100 * 6.112 * math.exp(17.62 * temperature / (243.12 + temperature))
    return 216.7 * vapor_pressure / (273.15 + temperature)


def valid_number(value, low, high):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and low <= value <= high
    )


class VentilationDetector:
    def __init__(self):
        self.samples = deque(maxlen=4096)
        self.active = False
        self.started = self.pending_since = self.recovery_since = None
        self.low_temperature = self.last_report_at = self.last_id = None
        self.status = "disabled"
        self.mode = "none"
        self.absolute = None
        self.drop = self.moisture_drop = 0
        self.sent_open = False
        self.last_reminder = None

    def update(self, now, data, settings, *, running=True):
        c = VentilationConfig(**settings)
        if not c.enabled:
            self.status = "disabled"
            self.active = False
            return None
        temperature = data.get("wall")
        age = data.get("sample_age", data.get("ages", {}).get("wall", 0))
        usable = (
            running
            and data.get("wall_online", False)
            and valid_number(temperature, -40, 85)
            and valid_number(age, 0, c.max_sample_age)
        )
        if not usable:
            self.status = "stale"
            self.pending_since = self.recovery_since = None
            return None
        humidity = data.get("humidity")
        humidity_age = data.get("humidity_age", age)
        paired = (
            c.use_humidity
            and valid_number(humidity_age, 0, c.max_sample_age)
            and abs(age - humidity_age) <= c.pair_skew
        )
        absolute = absolute_humidity(temperature, humidity) if paired else None
        report_id = data.get("sample_id", (temperature, humidity))
        fresh = report_id != self.last_id
        ended = None
        if fresh:
            report_at = now - age
            if self.last_report_at is not None and report_at < self.last_report_at - 1:
                self.status = "stale"
                self.pending_since = self.recovery_since = None
                return None
            if self.last_report_at is not None and report_at - self.last_report_at > c.max_sample_age:
                # Never bridge a sensor outage with an assumed trend/session.
                self.__init__()
            self.last_id, self.last_report_at = report_id, report_at
            self.absolute = absolute
            while self.samples and report_at - self.samples[0][0] > c.window_seconds:
                self.samples.popleft()
            signal = None
            for old_at, old_temperature, old_absolute in self.samples:
                if not 0 < report_at - old_at <= c.window_seconds:
                    continue
                drop = old_temperature - temperature
                moisture_drop = (
                    old_absolute - absolute if old_absolute is not None and absolute is not None else None
                )
                if (
                    drop + 1e-9 >= c.temperature_drop
                    and moisture_drop is not None
                    and moisture_drop + 1e-9 >= c.humidity_drop
                ):
                    signal = ("combined", drop, moisture_drop)
                    break
                if drop + 1e-9 >= c.temperature_only_drop:
                    signal = ("temperature_only", drop, moisture_drop or 0)
            self.samples.append((report_at, temperature, absolute))
            if self.active:
                self.low_temperature = min(self.low_temperature, temperature)
                if temperature + 1e-9 >= self.low_temperature + c.recovery_rise:
                    if self.recovery_since is None:
                        self.recovery_since = now
                else:
                    self.recovery_since = None
            elif signal:
                self.mode, self.drop, self.moisture_drop = signal
                if self.pending_since is None:
                    self.pending_since = now
            else:
                self.pending_since = None
        if self.last_report_at is None or now - self.last_report_at > c.max_sample_age:
            self.status = "stale"
            return None
        if (
            not self.active
            and self.pending_since is not None
            and now - self.pending_since >= c.confirm_seconds
        ):
            self.active, self.started = True, self.pending_since
            self.pending_since = None
            self.low_temperature = temperature
            self.sent_open, self.last_reminder = False, None
        if (
            self.active
            and self.recovery_since is not None
            and now - self.recovery_since >= c.recovery_seconds
        ):
            ended = now - self.started
            self.active = False
            self.started = self.recovery_since = None
            self.samples.clear()
            self.samples.append((self.last_report_at, temperature, absolute))
        self.status = (
            "airing"
            if self.active
            else "pending"
            if self.pending_since is not None
            else "learning"
            if len(self.samples) < 2
            else "idle"
        )
        return ended

    def snapshot(self, now, settings):
        c = VentilationConfig(**settings)
        elapsed = max(0, now - self.started) if self.active and self.started is not None else 0
        return {
            "active": self.active,
            "status": self.status,
            "mode": self.mode,
            "elapsed": elapsed,
            "sample_age": None if self.last_report_at is None else max(0, now - self.last_report_at),
            "absolute_humidity": self.absolute,
            "temperature_drop": self.drop,
            "humidity_drop": self.moisture_drop,
            "heating_paused": c.enabled and c.auto_pause and self.active and elapsed < c.max_pause,
            "pause_remaining": max(0, c.max_pause - elapsed) if c.auto_pause and self.active else 0,
        }

    def notices(self, now, settings):
        c = VentilationConfig(**settings)
        if not c.notifications or not self.active or self.status == "stale":
            return []
        elapsed = max(0, now - self.started)
        result = []
        if not self.sent_open and elapsed >= c.notify_after:
            result.append("ventilation_open")
            self.sent_open = True
        if (
            c.reminder_enabled
            and elapsed >= c.remind_after
            and (
                self.last_reminder is None
                or c.repeat_seconds > 0
                and now - self.last_reminder >= c.repeat_seconds
            )
        ):
            result.append("ventilation_reminder")
            self.last_reminder = now
        return [
            {
                "issue": issue,
                "elapsed": elapsed,
                "severity": "info",
                "rule": "Lüftungshinweis" if issue == "ventilation_open" else "Fenster prüfen",
            }
            for issue in result
        ]
