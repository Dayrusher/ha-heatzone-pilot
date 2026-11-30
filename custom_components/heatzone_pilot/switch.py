"""Global summer mode; no manually created helpers are needed."""

from homeassistant.components.switch import SwitchEntity
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import SIGNAL_UPDATE
from .core import ValidationError


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([SummerSwitch(entry.runtime_data, entry.entry_id)])


class SummerSwitch(SwitchEntity):
    _attr_name = "HeatZone Pilot Sommerbetrieb"
    _attr_icon = "mdi:white-balance-sunny"
    _attr_should_poll = False

    def __init__(self, manager, entry_id):
        self.manager = manager
        self._attr_unique_id = f"{entry_id}_summer"

    @property
    def is_on(self):
        return self.manager.engine.summer

    @property
    def available(self):
        return self.manager.engine.controls_allowed

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_UPDATE, self.async_write_ha_state))

    async def async_turn_on(self, **kwargs):
        await self._set(True)

    async def async_turn_off(self, **kwargs):
        await self._set(False)

    async def _set(self, value):
        try:
            await self.manager.async_command("summer", {"value": value}, self.manager.engine.revision)
        except ValidationError as err:
            raise HomeAssistantError(str(err)) from err
