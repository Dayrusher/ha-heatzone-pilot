"""Actuator capabilities and HA switch control, independent of a product model."""

import asyncio
import re

from homeassistant.helpers import entity_registry as er

from .const import DOMAIN
from .core import relay_for_open
from .hardware import ActuatorReading, DeviceError


def shelly_channel(entity):
    """Only actual RPC relay outputs, never LED, script or configuration switches."""
    if entity is None or entity.platform != "shelly":
        return None
    match = re.search(r"-switch:(\d+)(?:-output)?$", getattr(entity, "unique_id", ""))
    return int(match[1]) if match else None


def actuator_capabilities(hass, entity_id):
    entity = er.async_get(hass).async_get(entity_id)
    result = {"backend": "ha_switch", "local_timeout": False}
    if shelly_channel(entity) is None:
        return result
    # During an unavailable/unloaded native binding, do not fall back to a
    # different control path and silently discard an existing device timer.
    # The registry's RPC switch identifier is stable across connection loss.
    return {"backend": "shelly_rpc", "local_timeout": True}


class ActuatorRouter:
    def __init__(self, hass, shelly_protocol, *, enabled=False, confirm_timeout=5):
        self.hass, self.protocol, self.enabled = hass, shelly_protocol, enabled
        self.confirm_timeout = confirm_timeout

    def capabilities(self, config):
        return actuator_capabilities(self.hass, config.actuator)

    def _validate(self, config):
        entity = er.async_get(self.hass).async_get(config.actuator)
        if not config.actuator.startswith("switch.") or (
            entity is not None
            and (entity.platform == DOMAIN or entity.disabled_by or getattr(entity, "entity_category", None))
        ):
            raise DeviceError("unsupported_actuator")

    async def prepare(self, config):
        if not self.enabled:
            raise DeviceError("hardware_writes_locked")
        self._validate(config)
        if self.capabilities(config)["backend"] == "shelly_rpc":
            await self.protocol.prepare(config)

    async def actor_status(self, config):
        self._validate(config)
        if self.capabilities(config)["backend"] == "shelly_rpc":
            return await self.protocol.actor_status(config)
        state = self.hass.states.get(config.actuator)
        if state is None or state.state not in ("on", "off"):
            raise DeviceError("actuator_unavailable")
        relay = state.state == "on"
        return ActuatorReading(relay, relay if config.polarity == "NC" else not relay, None, False)

    async def set_valve(self, config, opened, *, exercise=False):
        if not self.enabled:
            raise DeviceError("hardware_writes_locked")
        self._validate(config)
        if not isinstance(opened, bool):
            raise DeviceError("invalid_valve_command")
        if self.capabilities(config)["backend"] == "shelly_rpc":
            if exercise:
                return await self.protocol.set_valve(config, opened, exercise=True)
            return await self.protocol.set_valve(config, opened)
        # A successful service call is not yet an observed output state.
        # Only publish confirmation after the native HA entity reports it.
        try:
            async with asyncio.timeout(self.confirm_timeout):
                await self.hass.services.async_call(
                    "switch",
                    "turn_on" if relay_for_open(config.polarity, opened) else "turn_off",
                    {"entity_id": config.actuator},
                    blocking=True,
                )
                while True:
                    observed = await self.actor_status(config)
                    if observed.opened == opened:
                        return observed
                    await asyncio.sleep(0.05)
        except DeviceError:
            raise
        except TimeoutError as error:
            raise DeviceError("output_not_confirmed") from error
        except Exception as error:
            raise DeviceError("device_command_failed") from error
