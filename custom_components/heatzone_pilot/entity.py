"""Shared virtual device lifecycle, including dynamic add and remove."""

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, SIGNAL_UPDATE, SIGNAL_ZONES, VERSION


class ZoneEntity(Entity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, manager, zone_id, key):
        self.manager, self.zone_id = manager, zone_id
        self._attr_unique_id = f"{zone_id}_{key}"

    @property
    def config(self):
        return self.manager.engine.zones[self.zone_id]

    @property
    def state_data(self):
        return self.manager.engine.controllers[self.zone_id].state

    @property
    def device_info(self):
        return DeviceInfo(
            identifiers={(DOMAIN, self.zone_id)},
            name=self.config.name,
            manufacturer="HeatZone Pilot",
            model="Simulated zone" if self.manager.engine.simulation else "Monitored zone",
            sw_version=VERSION,
        )

    @property
    def available(self):
        return self.zone_id in self.manager.engine.zones

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_UPDATE, self._updated))

    @callback
    def _updated(self):
        if self.zone_id in self.manager.engine.zones:
            self.async_write_ha_state()


def setup_dynamic(hass, entry, async_add_entities, factory):
    manager = entry.runtime_data
    entities = {}

    @callback
    def sync_zones():
        for zid in list(entities):
            if zid not in manager.engine.zones:
                for entity in entities.pop(zid):
                    hass.async_create_task(entity.async_remove())
        additions = []
        for zid in manager.engine.zones:
            if zid not in entities:
                entities[zid] = list(factory(manager, zid))
                additions.extend(entities[zid])
        if additions:
            async_add_entities(additions)

    sync_zones()
    entry.async_on_unload(async_dispatcher_connect(hass, SIGNAL_ZONES, sync_zones))
