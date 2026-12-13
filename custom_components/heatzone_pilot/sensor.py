"""Recorder-friendly zone measurements and transparent regulation status."""

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory, UnitOfPower, UnitOfTemperature, UnitOfTime

from .entity import ZoneEntity, setup_dynamic

SENSORS = {
    "effective_target": (
        "Effective target",
        SensorDeviceClass.TEMPERATURE,
        UnitOfTemperature.CELSIUS,
        SensorStateClass.MEASUREMENT,
    ),
    "filtered": (
        None,
        SensorDeviceClass.TEMPERATURE,
        UnitOfTemperature.CELSIUS,
        SensorStateClass.MEASUREMENT,
    ),
    "deviation": (
        None,
        SensorDeviceClass.TEMPERATURE_DELTA,
        UnitOfTemperature.CELSIUS,
        SensorStateClass.MEASUREMENT,
    ),
    "blocked": (None, SensorDeviceClass.DURATION, UnitOfTime.SECONDS, SensorStateClass.MEASUREMENT),
    "power": (
        "Leistungsaufnahme der Antriebe",
        SensorDeviceClass.POWER,
        UnitOfPower.WATT,
        SensorStateClass.MEASUREMENT,
    ),
    "temperature": (
        "Regeltemperatur",
        SensorDeviceClass.TEMPERATURE,
        UnitOfTemperature.CELSIUS,
        SensorStateClass.MEASUREMENT,
    ),
    "wall": (
        "ST1820-Messwert",
        SensorDeviceClass.TEMPERATURE,
        UnitOfTemperature.CELSIUS,
        SensorStateClass.MEASUREMENT,
    ),
    "target": (
        "Solltemperatur",
        SensorDeviceClass.TEMPERATURE,
        UnitOfTemperature.CELSIUS,
        SensorStateClass.MEASUREMENT,
    ),
    "reference_mean": (
        "Referenzmittelwert",
        SensorDeviceClass.TEMPERATURE,
        UnitOfTemperature.CELSIUS,
        SensorStateClass.MEASUREMENT,
    ),
    "humidity": ("Luftfeuchtigkeit", SensorDeviceClass.HUMIDITY, "%", SensorStateClass.MEASUREMENT),
    "heating_hours": (
        "Öffnungsdauer",
        SensorDeviceClass.DURATION,
        UnitOfTime.HOURS,
        SensorStateClass.TOTAL_INCREASING,
    ),
    "cycles": ("Öffnungszyklen", None, None, SensorStateClass.TOTAL_INCREASING),
    "lease": (
        "Heizfreigabe verbleibend",
        SensorDeviceClass.DURATION,
        UnitOfTime.SECONDS,
        SensorStateClass.MEASUREMENT,
    ),
    "source": ("Temperaturquelle", None, None, None),
    "reason": ("Regelungsstatus", None, None, None),
    "sync": ("Sollwert-Synchronisation", None, None, None),
    "valve": ("Ventil", None, None, None),
}


async def async_setup_entry(hass, entry, async_add_entities):
    setup_dynamic(
        hass,
        entry,
        async_add_entities,
        lambda manager, zid: [ZoneSensor(manager, zid, key) for key in SENSORS],
    )


class ZoneSensor(ZoneEntity, SensorEntity):
    def __init__(self, manager, zone_id, key):
        super().__init__(manager, zone_id, key)
        self.key = key
        (
            self._attr_name,
            self._attr_device_class,
            self._attr_native_unit_of_measurement,
            self._attr_state_class,
        ) = SENSORS[key]
        if key in ("effective_target", "filtered", "deviation", "blocked", "wall"):
            del self._attr_name
            self._attr_translation_key = key
        if key in ("reason", "sync", "lease"):
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self):
        s = self.state_data
        inp = self.manager.engine.inputs[self.zone_id]
        if self.key == "temperature":
            return s.temperature.value
        if self.key in ("wall", "humidity", "power"):
            return inp.get("wall_reported", inp.get("wall")) if self.key == "wall" else inp.get(self.key)
        if self.key == "reference_mean":
            return s.temperature.reference_mean
        if self.key == "effective_target":
            return self.manager.engine.effective_target(self.zone_id)
        if self.key == "target":
            return s.target
        if self.key == "filtered":
            return s.filtered
        if self.key == "deviation":
            return (
                round(self.manager.engine.effective_target(self.zone_id) - s.filtered, 3)
                if s.filtered is not None
                else None
            )
        if self.key == "blocked":
            return round(s.blocked_seconds) if s.last_evaluated is not None else None
        if self.key == "heating_hours":
            return round(s.heating_seconds / 3600, 5)
        if self.key == "cycles":
            return s.cycles
        if self.key == "lease":
            return (
                round(max(0, s.lease_deadline - self.manager.engine.now))
                if s.lease_deadline is not None
                else None
            )
        if self.key == "source":
            return s.temperature.source
        if self.key == "reason":
            return s.reason
        if self.key == "sync":
            return self.manager.engine.sync[self.zone_id].status
        if self.key == "valve":
            engine = self.manager.engine
            if (
                not inp.get("actuator_online")
                or engine.executions.get(self.zone_id, {}).get("status") == "error"
            ):
                return None
            return None if s.opened is None else "open" if s.opened else "closed"
        return None
