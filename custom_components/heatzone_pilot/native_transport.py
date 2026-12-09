"""Version-contained bridge to the OFFICIAL Shelly integration's connection.

HA has no public service for an atomic state + toggle_after command. Therefore
this small compatibility boundary uses ShellyEntryData.rpc.device.call_rpc from
HA Core 2026.11.3 and 2026.12.1. No private hosts, credentials or additional sessions exist.
"""

import asyncio

from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er

from .hardware import LEGACY_OFFSET_BASE_KEY, OFFSET_BASE_KEY, DeviceError

READS = {"Shelly.GetStatus", "Switch.GetConfig", "Service.GetConfig", "Number.GetStatus"}
WRITES = {"Switch.Set", "Switch.SetConfig", "Service.SetConfig", "Number.Set"}
READS |= {"KVS.List", "KVS.Get"}
WRITES |= {"KVS.Set"}


class NativeShellyTransport:
    def __init__(self, hass, *, enabled=False):
        self.hass, self.enabled = hass, enabled

    def switch_id(self, entity_id):
        from .actuator import shelly_channel

        channel = shelly_channel(er.async_get(self.hass).async_get(entity_id))
        if channel is None:
            raise DeviceError("unsupported_shelly_binding")
        return channel

    async def call(self, entity_id, method, params):
        if method not in READS | WRITES or method in WRITES and not self.enabled:
            raise DeviceError("hardware_writes_locked")
        if method.startswith("KVS."):
            allowed = {OFFSET_BASE_KEY}
            if method in READS:
                allowed.add(LEGACY_OFFSET_BASE_KEY)
            if params.get("match" if method == "KVS.List" else "key") not in allowed:
                raise DeviceError("unsupported_shelly_binding")
        entity = er.async_get(self.hass).async_get(entity_id)
        if entity is None or entity.platform != "shelly" or not entity.config_entry_id:
            raise DeviceError("unsupported_shelly_binding")
        entry = self.hass.config_entries.async_get_entry(entity.config_entry_id)
        if entry is None or entry.domain != "shelly" or entry.state is not ConfigEntryState.LOADED:
            raise DeviceError("shelly_not_loaded")
        coordinator = getattr(getattr(entry, "runtime_data", None), "rpc", None)
        device = getattr(coordinator, "device", None)
        if device is None or getattr(coordinator, "last_update_success", True) is False:
            raise DeviceError("shelly_connection_unavailable")
        state = self.hass.states.get(entity_id)
        if state is None or state.state in ("unknown", "unavailable"):
            raise DeviceError("shelly_connection_unavailable")
        if method.startswith("Switch.") and params.get("id") != self.switch_id(entity_id):
            raise DeviceError("unsupported_shelly_binding")
        try:
            async with asyncio.timeout(5):
                result = await device.call_rpc(method, params)
                if method in READS and not isinstance(result, dict):
                    raise DeviceError("invalid_device_response")
                return result
        except DeviceError:
            raise
        except Exception as error:
            raise DeviceError("device_command_failed") from error
