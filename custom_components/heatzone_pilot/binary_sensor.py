"""Automation-friendly zone status without additional helpers."""

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory

from .entity import ZoneEntity, setup_dynamic

PROBLEMS = {"no_temperature", "actuator_unavailable", "sync_error"}


async def async_setup_entry(hass, entry, async_add_entities):
    setup_dynamic(
        hass,
        entry,
        async_add_entities,
        lambda manager, zid: [
            ZoneBinarySensor(manager, zid, key) for key in ("problem", "valve_open", "ventilation")
        ],
    )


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
        return {"derived_from": "relay_and_polarity"}
