"""Automation-friendly zone status without additional helpers."""

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import SIGNAL_UPDATE
from .entity import ZoneEntity, setup_dynamic

PROBLEMS = {"no_temperature", "actuator_unavailable", "sync_error"}


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([HeatDemand(entry.runtime_data, entry.entry_id)])
    setup_dynamic(
        hass,
        entry,
        async_add_entities,
        lambda manager, zid: [
            ZoneBinarySensor(manager, zid, key) for key in ("problem", "valve_open", "ventilation")
        ],
    )


class HeatDemand(BinarySensorEntity):
    """Shared signal only. Never drive a boiler or pump from this entity."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_translation_key = "heat_demand"
    _attr_icon = "mdi:radiator"
    _attr_suggested_object_id = "heatzone_pilot_heat_demand"

    def __init__(self, manager, entry_id):
        self.manager = manager
        self._attr_unique_id = f"{entry_id}_heat_demand"

    @property
    def is_on(self):
        return self.manager.engine.heat_demand

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_UPDATE, self.async_write_ha_state))


class ZoneBinarySensor(ZoneEntity, BinarySensorEntity):
    def __init__(self, manager, zone_id, key):
        super().__init__(manager, zone_id, key)
        self.key = key
        self._attr_translation_key = key
        if key == "problem":
            self._attr_device_class = BinarySensorDeviceClass.PROBLEM
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        elif key == "ventilation":
            self._attr_device_class = BinarySensorDeviceClass.WINDOW
        else:
            self._attr_device_class = BinarySensorDeviceClass.OPENING

    @property
    def is_on(self):
        if self.key == "ventilation":
            status = self.manager.engine.ventilation_snapshot(self.zone_id)
            return status["active"] if status["status"] in ("airing", "idle") else None
        if self.state_data.reason == "initializing":
            return None
        if self.key == "problem":
            return bool(self.manager.engine.zone_issues(self.zone_id) & PROBLEMS)
        engine = self.manager.engine
        if (
            not engine.inputs[self.zone_id].get("actuator_online")
            or engine.executions.get(self.zone_id, {}).get("status") == "error"
        ):
            return None
        return self.state_data.opened

    @property
    def extra_state_attributes(self):
        if self.key == "ventilation":
            return {
                "derived_from": "temperature_humidity_inference",
                **self.manager.engine.ventilation_snapshot(self.zone_id),
            }
        if self.key == "problem":
            return {"issues": sorted(self.manager.engine.zone_issues(self.zone_id) & PROBLEMS)}
        return {
            "derived_from": "relay_and_polarity",
            "valve_exercise": self.state_data.exercise_until is not None,
        }
