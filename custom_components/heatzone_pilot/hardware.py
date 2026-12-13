"""Device protocol over an injected Shelly RPC connection, with read-back checks.

No networking or HA imports here. The production transport reuses the official
Shelly integration; tests supply an independent device emulator.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

from .core import EXERCISE_DURATION, ValidationError, finite, relay_for_open

OFFSET_BASE_KEY = "heatzone_pilot_offset_base_v1"
LEGACY_OFFSET_BASE_KEY = "heatzone_pilot.offset_base.v1"


class DeviceError(ValidationError):
    """A device operation could not be verified."""


def number(value):
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
        raise DeviceError("invalid_device_response")
    return float(value)


def mapping(value):
    if not isinstance(value, dict):
        raise DeviceError("invalid_device_response")
    return value


@dataclass
class ActuatorReading:
    relay: bool
    opened: bool
    remaining: float | None
    local_timeout: bool = True


class ShellyProtocol:
    def __init__(self, transport):
        self.transport = transport

    def actor_id(self, config):
        resolver = getattr(self.transport, "switch_id", None)
        return resolver(config.actuator) if resolver else 0

    async def calibration_baseline(self, config, current_offset):
        # Persist only our own small anchor, so removing/re-adding an HA entry
        # cannot mistake our already-applied offset for a new baseline.
        key = OFFSET_BASE_KEY
        listing = await self.transport.call(config.thermostat, "KVS.List", {"match": key})
        if not isinstance(listing, dict) or not isinstance(listing.get("keys"), dict):
            raise DeviceError("offset_baseline_unavailable")
        if key not in listing["keys"]:
            # Firmware >= 2.0.1 rejects dotted keys. Preserve an older anchor
            # where readable; never replace it with an already-corrected offset.
            legacy = await self.transport.call(
                config.thermostat, "KVS.List", {"match": LEGACY_OFFSET_BASE_KEY}
            )
            if not isinstance(legacy, dict) or not isinstance(legacy.get("keys"), dict):
                raise DeviceError("offset_baseline_unavailable")
            if LEGACY_OFFSET_BASE_KEY in legacy["keys"]:
                saved = await self.transport.call(
                    config.thermostat, "KVS.Get", {"key": LEGACY_OFFSET_BASE_KEY}
                )
                current_offset = self._baseline(saved)
            current_offset = finite(current_offset, -10, 10, "offset_baseline_unavailable")
            await self.transport.call(
                config.thermostat, "KVS.Set", {"key": key, "value": {"schema": 1, "baseline": current_offset}}
            )
        saved = await self.transport.call(config.thermostat, "KVS.Get", {"key": key})
        return self._baseline(saved)

    @staticmethod
    def _baseline(saved):
        value = saved.get("value") if isinstance(saved, dict) else None
        if not isinstance(value, dict) or value.get("schema") != 1:
            raise DeviceError("offset_baseline_unavailable")
        return finite(value.get("baseline"), -10, 10, "offset_baseline_unavailable")

    async def actor_status(self, config):
        response = await self.transport.call(config.actuator, "Shelly.GetStatus", {})
        response = mapping(response)
        status, system = (
            mapping(response.get(f"switch:{self.actor_id(config)}", {})),
            mapping(response.get("sys", {})),
        )
        output = status.get("output")
        if not isinstance(output, bool) or status.get("errors"):
            raise DeviceError("actuator_status_invalid")
        opened = output if config.polarity == "NC" else not output
        remaining = None
        duration = status.get("timer_duration")
        if duration is not None and number(duration) > 0:
            remaining = max(
                0, number(status.get("timer_started_at")) + number(duration) - number(system.get("unixtime"))
            )
        return ActuatorReading(output, opened, remaining)

    async def prepare(self, config):
        # Own the valve's input/start/timer behavior; do not touch protection
        # thresholds, networking, cloud access or unrelated device settings.
        closed_relay = relay_for_open(config.polarity, False)
        expected = {
            "initial_state": "on" if relay_for_open(config.polarity, False) else "off",
            "in_mode": "detached",
            "auto_on": closed_relay,
            "auto_off": not closed_relay,
            # A deliberate reboot can retain the relay but lose toggle_after.
            # The persistent polarity-specific timer restarts on boot, providing
            # a new bounded interval even while HA is unavailable.
            "auto_on_delay" if closed_relay else "auto_off_delay": finite(
                config.lease_seconds, 600, 86400, "lease_seconds"
            ),
        }
        actor_id = self.actor_id(config)
        current = await self.transport.call(config.actuator, "Switch.GetConfig", {"id": actor_id})
        current = mapping(current)
        if any(current.get(key) != value for key, value in expected.items()):
            result = await self.transport.call(
                config.actuator, "Switch.SetConfig", {"id": actor_id, "config": expected}
            )
            if result and mapping(result).get("restart_required"):
                raise DeviceError("device_restart_required")
            current = await self.transport.call(config.actuator, "Switch.GetConfig", {"id": actor_id})
            current = mapping(current)
            if any(current.get(key) != value for key, value in expected.items()):
                raise DeviceError("actuator_config_not_confirmed")

    async def set_valve(self, config, opened, *, exercise=False):
        if not isinstance(opened, bool):
            raise DeviceError("invalid_valve_command")
        params = {"id": self.actor_id(config), "on": relay_for_open(config.polarity, opened)}
        if opened:
            params["toggle_after"] = (
                EXERCISE_DURATION if exercise else finite(config.lease_seconds, 600, 86400, "lease_seconds")
            )
        # Renew by setting the SAME state plus a fresh timer. Never toggle or
        # send an intervening closing command merely to extend the lease.
        try:
            await self.transport.call(config.actuator, "Switch.Set", params)
            result = await self.actor_status(config)
            if result.opened != opened:
                raise DeviceError("output_not_confirmed")
            if opened and (
                result.remaining is None
                or not params["toggle_after"] - 10 <= result.remaining <= params["toggle_after"] + 2
            ):
                raise DeviceError("lease_not_confirmed")
            if not opened and result.remaining is not None and result.remaining > 0:
                raise DeviceError("timer_cancel_not_confirmed")
        except DeviceError:
            if opened:
                try:
                    await self.transport.call(
                        config.actuator,
                        "Switch.Set",
                        {"id": self.actor_id(config), "on": relay_for_open(config.polarity, False)},
                    )
                except DeviceError:
                    pass
            raise
        return result

    async def wall(self, config):
        service = await self.transport.call(config.thermostat, "Service.GetConfig", {"id": 0})
        current = await self.transport.call(
            config.thermostat, "Number.GetStatus", {"owner": "service:0", "role": "current_temperature"}
        )
        target = await self.transport.call(
            config.thermostat, "Number.GetStatus", {"owner": "service:0", "role": "target_temperature"}
        )
        service, current, target = mapping(service), mapping(current), mapping(target)
        unit = service.get("temp_unit")
        if unit not in ("C", "F"):
            raise DeviceError("unsupported_device_unit")
        offset = number(service.get("temp_offset")) / (1.8 if unit == "F" else 1)
        # Service-owned temperature numbers are Celsius, including when the
        # display/Service.temp_offset use Fahrenheit (manufacturer contract).
        return {
            "temperature": number(current.get("value")),
            "target": number(target.get("value")),
            "offset": offset,
            "unit": unit,
            "stamp": number(current.get("last_update_ts")),
        }

    async def set_target(self, config, value):
        await self.transport.call(
            config.thermostat,
            "Number.Set",
            {
                "owner": "service:0",
                "role": "target_temperature",
                "value": finite(value, config.min_target, config.max_target, "target"),
            },
        )

    async def get_target(self, config):
        response = await self.transport.call(
            config.thermostat, "Number.GetStatus", {"owner": "service:0", "role": "target_temperature"}
        )
        return finite(mapping(response).get("value"), 5, 35, "invalid_wall_target")

    async def set_offset(self, config, offset, unit):
        offset = finite(offset, -5, 5, "device_offset_range")
        result = await self.transport.call(
            config.thermostat,
            "Service.SetConfig",
            {"id": 0, "config": {"temp_offset": round(offset * (1.8 if unit == "F" else 1), 2)}},
        )
        if result and mapping(result).get("restart_required"):
            raise DeviceError("device_restart_required")
        confirmed = await self.transport.call(config.thermostat, "Service.GetConfig", {"id": 0})
        confirmed = mapping(confirmed)
        if confirmed.get("temp_unit") not in ("C", "F"):
            raise DeviceError("unsupported_device_unit")
        actual = number(confirmed.get("temp_offset")) / (1.8 if confirmed.get("temp_unit") == "F" else 1)
        if abs(actual - offset) > 0.051:
            raise DeviceError("offset_not_confirmed")


@dataclass
class Calibration:
    thermostat: str
    baseline: float
    pending_stamp: float | None = None
    previous_offset: float | None = None
    expected_offset: float | None = None
    last_write: float | None = None
    status: str = "initializing"
    last_settings: tuple[str, float] | None = None

    def export(self):
        # No measured temperatures, wall clock deadlines or raw samples saved.
        return {
            key: value
            for key, value in asdict(self).items()
            if key not in ("last_write", "status", "last_settings")
        }

    @classmethod
    def restore(cls, data):
        if not isinstance(data, dict) or set(data) - {
            "thermostat",
            "baseline",
            "pending_stamp",
            "previous_offset",
            "expected_offset",
        }:
            raise DeviceError("calibration_storage")
        if not isinstance(data.get("thermostat"), str):
            raise DeviceError("calibration_storage")
        result = cls(data["thermostat"], finite(data.get("baseline"), -10, 10, "calibration_baseline"))
        for key in ("pending_stamp", "previous_offset", "expected_offset"):
            value = data.get(key)
            if value is not None:
                setattr(
                    result,
                    key,
                    finite(
                        value,
                        0 if key == "pending_stamp" else -10,
                        1e12 if key == "pending_stamp" else 10,
                        "calibration_storage",
                    ),
                )
        if any(
            getattr(result, key) is None for key in ("pending_stamp", "previous_offset", "expected_offset")
        ) and any(
            getattr(result, key) is not None
            for key in ("pending_stamp", "previous_offset", "expected_offset")
        ):
            raise DeviceError("calibration_storage")
        return result

    def normalized_wall(self, reading):
        offset = reading["offset"]
        if self.pending_stamp is not None:
            if abs(offset - self.expected_offset) > 0.051:
                if abs(offset - self.previous_offset) <= 0.051:
                    self.pending_stamp = self.previous_offset = self.expected_offset = None
                    self.status = "offset_not_confirmed"
                    return reading["temperature"] - offset + self.baseline
                # A third offset means an external edit during confirmation.
                # Wait for a new report before using the device's actual correction.
                if reading["stamp"] <= self.pending_stamp:
                    self.status = "awaiting_temperature_report"
                    return reading["temperature"] - self.previous_offset + self.baseline
                self.pending_stamp = self.previous_offset = self.expected_offset = None
                self.status = "offset_not_confirmed"
                return reading["temperature"] - offset + self.baseline
            if reading["stamp"] <= self.pending_stamp:
                # Config acknowledgement can precede the next sensor report.
                # Do not subtract a NEW offset from an OLD corrected reading.
                self.status = "awaiting_temperature_report"
                return reading["temperature"] - self.previous_offset + self.baseline
            self.pending_stamp = self.previous_offset = self.expected_offset = None
        self.status = "synchronized"
        return reading["temperature"] - offset + self.baseline

    def desired_offset(self, config, reading, reference_mean, now):
        if self.pending_stamp is not None:
            return None
        settings = (
            config.temperature_mode,
            config.fallback_offset if config.temperature_mode == "references" else config.manual_offset,
        )
        # Deliberate user edits must not wait behind automatic reference drift.
        # Keep the previous settings until any pending sensor report is fresh,
        # so a rapid edit still takes effect once it can be applied safely.
        user_edit = self.last_settings is not None and settings != self.last_settings
        self.last_settings = settings
        raw = reading["temperature"] - reading["offset"]
        desired = (
            reference_mean - raw
            if reference_mean is not None
            else self.baseline
            + (config.fallback_offset if config.temperature_mode == "references" else config.manual_offset)
        )
        desired = round(desired, 1)
        if abs(desired) > 5:
            self.status = "device_offset_range"
            return None
        if abs(desired - reading["offset"]) < 0.099:
            return None
        if self.last_write is not None and now - self.last_write < 900 and not user_edit:
            self.status = "offset_rate_limited"
            return None
        return desired

    def begin_write(self, reading, desired, now):
        self.previous_offset, self.expected_offset = reading["offset"], desired
        self.pending_stamp, self.last_write = reading["stamp"], now
        self.status = "awaiting_temperature_report"
