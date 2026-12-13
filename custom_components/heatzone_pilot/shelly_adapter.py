"""Read native ST1820, reference and model-independent HA actuator entities."""

from __future__ import annotations

import math
from datetime import datetime, timezone

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .actuator import actuator_capabilities, shelly_channel
from .core import ValidationError, finite


def numeric(value):
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def celsius(value, unit):
    value = numeric(value)
    if value is None:
        return None
    if unit in ("°F", "F"):
        return (value - 32) * 5 / 9
    if unit == "K":
        return value - 273.15
    return value if unit in ("°C", "C") else None


class ShellyEntityAdapter:
    def __init__(self, hass):
        self.hass = hass

    def contact_state(self, ids):
        states = [self.hass.states.get(eid) for eid in ids]
        if any(s and s.state == "on" for s in states):
            return True
        if states and all(s and s.state == "off" for s in states):
            return False
        return None

    def contact_catalog(self):
        registry = er.async_get(self.hass)
        result = []
        for state in self.hass.states.async_all("binary_sensor"):
            entry = registry.async_get(state.entity_id)
            if entry and (entry.disabled_by or entry.platform == "heatzone_pilot"):
                continue
            if state.attributes.get("device_class") in ("door", "window", "opening", "garage_door"):
                result.append(
                    {
                        "entity_id": state.entity_id,
                        "name": state.name,
                        "available": state.state in ("on", "off"),
                    }
                )
        return sorted(result, key=lambda x: x["name"].casefold())

    def catalog(self):
        registry, devices = er.async_get(self.hass), dr.async_get(self.hass)
        result = {
            "thermostats": [],
            "actuators": [],
            "sensors": [],
            "humidity_sensors": [],
            "contacts": self.contact_catalog(),
            "notify_targets": [],
        }
        for entity in registry.entities.values():
            if entity.disabled_by:
                continue
            state = self.hass.states.get(entity.entity_id)
            device = devices.async_get(entity.device_id) if entity.device_id else None
            label = entity.name or entity.original_name or (state.name if state else entity.entity_id)
            item = {
                "entity_id": entity.entity_id,
                "name": label,
                "model": device.model if device else None,
                "available": state is not None and state.state not in ("unavailable", "unknown"),
            }
            model = ((device.model or "") + " " + (getattr(device, "model_id", None) or "")) if device else ""
            if entity.domain == "climate" and entity.platform != "heatzone_pilot":
                result["thermostats"].append(
                    {
                        **item,
                        "st1820": entity.platform == "shelly" and "ST1820" in model.upper(),
                        "supports_target": bool(state and state.attributes.get("supported_features", 0) & 1),
                    }
                )
            elif (
                entity.domain == "switch"
                and entity.platform != "heatzone_pilot"
                and not getattr(entity, "entity_category", None)
            ):
                result["actuators"].append({**item, **actuator_capabilities(self.hass, entity.entity_id)})
            elif (
                entity.domain == "sensor"
                and state
                and state.attributes.get("unit_of_measurement") in ("°C", "°F", "K")
            ):
                # Prevent circular feedback through our own derived sensors.
                if entity.platform != "heatzone_pilot":
                    result["sensors"].append(item)
            elif (
                entity.domain == "sensor"
                and state
                and state.attributes.get("device_class") == "humidity"
                and state.attributes.get("unit_of_measurement") == "%"
                and entity.platform != "heatzone_pilot"
            ):
                result["humidity_sensors"].append(item)
            elif entity.domain == "notify":
                result["notify_targets"].append(item)
        known = {item["entity_id"] for item in result["sensors"]}
        for state in self.hass.states.async_all("sensor"):
            if (
                state.entity_id not in known
                and state.attributes.get("unit_of_measurement") in ("°C", "°F", "K")
                and not state.entity_id.startswith("sensor.heatzone_pilot_")
                and registry.async_get(state.entity_id) is None
            ):
                result["sensors"].append(
                    {
                        "entity_id": state.entity_id,
                        "name": state.name,
                        "model": None,
                        "available": state.state not in ("unavailable", "unknown"),
                    }
                )
            if (
                registry.async_get(state.entity_id) is None
                and state.attributes.get("device_class") == "humidity"
                and state.attributes.get("unit_of_measurement") == "%"
                and not state.entity_id.startswith("sensor.heatzone_pilot_")
            ):
                result["humidity_sensors"].append(
                    {
                        "entity_id": state.entity_id,
                        "name": state.name,
                        "model": None,
                        "available": state.state not in ("unavailable", "unknown"),
                    }
                )
        for name in self.hass.services.async_services().get("notify", {}):
            if name != "send_message":
                result["notify_targets"].append(
                    {"entity_id": f"notify.{name}", "name": f"notify.{name}", "kind": "service"}
                )
        for state in self.hass.states.async_all("switch"):
            if registry.async_get(state.entity_id) is None and not state.entity_id.startswith(
                "switch.heatzone_pilot_"
            ):
                result["actuators"].append(
                    {
                        "entity_id": state.entity_id,
                        "name": state.name,
                        "model": None,
                        "available": state.state in ("on", "off"),
                        "backend": "ha_switch",
                        "local_timeout": False,
                    }
                )
        return result

    def validate(self, config):
        catalog = self.catalog()
        primary = (
            ("temperature_sensor", "sensors")
            if config.source_kind == "sensor"
            else ("thermostat", "thermostats")
        )
        for field, key in (primary, ("actuator", "actuators")):
            if getattr(config, field) not in {i["entity_id"] for i in catalog[key]}:
                raise ValidationError(f"unsupported_{field}")
        if config.source_kind == "st1820" and not any(
            i["entity_id"] == config.thermostat and i.get("st1820", True) for i in catalog["thermostats"]
        ):
            raise ValidationError("unsupported_thermostat")
        if (
            config.source_kind == "climate"
            and config.sync_target
            and not any(
                i["entity_id"] == config.thermostat and i.get("supports_target", False)
                for i in catalog["thermostats"]
            )
        ):
            raise ValidationError("unsupported_target")
        if set(config.contacts) - {item["entity_id"] for item in catalog.get("contacts", [])}:
            raise ValidationError("contacts")
        if config.humidity_sensor and config.humidity_sensor not in {
            i["entity_id"] for i in catalog.get("humidity_sensors", [])
        }:
            raise ValidationError("unsupported_humidity_sensor")
        if set(config.references) - {i["entity_id"] for i in catalog["sensors"]}:
            raise ValidationError("unsupported_reference")

    def read(self, config):
        wall, relay = (
            self.hass.states.get(
                config.temperature_sensor if config.source_kind == "sensor" else config.thermostat
            ),
            self.hass.states.get(config.actuator),
        )
        online = wall is not None and wall.state not in ("unavailable", "unknown")
        unit = (
            wall.attributes.get("unit_of_measurement")
            if wall and config.source_kind == "sensor"
            else wall.attributes.get("temperature_unit", self.hass.config.units.temperature_unit)
            if wall
            else None
        )
        refs, ages = {}, {}
        now = datetime.now(timezone.utc)

        def report_age(state):
            return (
                max(0, (now - getattr(state, "last_reported", state.last_updated)).total_seconds())
                if state
                else config.source_max_age + 1
            )

        wall_age = report_age(wall)
        humidity_state = self.hass.states.get(config.humidity_sensor) if config.humidity_sensor else None
        humidity_age = report_age(humidity_state) if config.humidity_sensor else wall_age
        humidity = (
            numeric(humidity_state.state)
            if humidity_state
            and humidity_state.state not in ("unknown", "unavailable")
            and humidity_state.attributes.get("unit_of_measurement") == "%"
            and humidity_age <= config.source_max_age
            else None
        )
        if not config.humidity_sensor and online and config.source_kind != "sensor":
            humidity = numeric(wall.attributes.get("current_humidity"))
        if humidity is not None and not 0 <= humidity <= 100:
            humidity = None
        if config.source_kind == "sensor":
            online = online and wall_age <= config.source_max_age
        for ref in config.references:
            state = self.hass.states.get(ref)
            refs[ref] = (
                celsius(state.state, state.attributes.get("unit_of_measurement"))
                if state and state.state not in ("unavailable", "unknown")
                else None
            )
            if state:
                reported = getattr(state, "last_reported", state.last_updated)
                ages[ref] = max(0, (now - reported).total_seconds())
        # A stable wall reading is valid while its native climate entity stays
        # online. Device disconnect detection belongs to the Shelly integration.
        ages["wall"] = wall_age if config.source_kind == "sensor" else 0
        power = None
        registry = er.async_get(self.hass)
        contact_open = self.contact_state(config.contacts)
        devices = {
            entry.device_id
            for eid in (
                config.temperature_sensor,
                config.humidity_sensor,
                config.thermostat,
                *config.contacts,
                *config.references,
            )
            if eid and (entry := registry.async_get(eid)) and getattr(entry, "device_id", None)
        }
        batteries = []
        if devices:
            for entry in registry.entities.values():
                if (
                    entry.device_id not in devices
                    or entry.domain not in ("sensor", "binary_sensor")
                    or entry.disabled_by
                ):
                    continue
                state = self.hass.states.get(entry.entity_id)
                if state is None or state.attributes.get("device_class") != "battery":
                    continue
                level = numeric(state.state) if state.attributes.get("unit_of_measurement") == "%" else None
                if (
                    level is not None
                    and 0 <= level <= 100
                    or entry.domain == "binary_sensor"
                    and state.state in ("on", "off")
                ):
                    batteries.append(
                        {
                            "entity_id": entry.entity_id,
                            "name": state.name,
                            "level": level,
                            "low": level <= 20 if level is not None else state.state == "on",
                        }
                    )
        actor = registry.async_get(config.actuator)
        if actor and actor.device_id:
            candidates = []
            channel = shelly_channel(actor) if getattr(actor, "platform", None) == "shelly" else None
            for entity in registry.entities.values():
                if entity.domain != "sensor" or entity.device_id != actor.device_id:
                    continue
                state = self.hass.states.get(entity.entity_id)
                if not state or state.attributes.get("device_class") != "power":
                    continue
                measured = numeric(state.state)
                power_unit = state.attributes.get("unit_of_measurement")
                if measured is not None and power_unit in ("W", "kW"):
                    if channel is not None and f"-switch:{channel}-" not in getattr(entity, "unique_id", ""):
                        continue
                    candidates.append(measured * (1000 if power_unit == "kW" else 1))
            if len(candidates) == 1:
                power = candidates[0]
        return {
            "wall": celsius(
                wall.state if config.source_kind == "sensor" else wall.attributes.get("current_temperature"),
                unit,
            )
            if online
            else None,
            "target": celsius(wall.attributes.get("temperature"), unit)
            if online and config.target_linked
            else None,
            "humidity": humidity,
            "sample_id": f"{getattr(wall, 'last_reported', getattr(wall, 'last_updated', None))}:{getattr(humidity_state, 'last_reported', getattr(humidity_state, 'last_updated', None))}",
            "sample_age": wall_age,
            "contact_open": contact_open,
            "batteries": batteries,
            "humidity_age": humidity_age,
            "power": power,
            "wall_online": online,
            "references": refs,
            "ages": ages,
            "actuator_online": relay is not None and relay.state in ("on", "off"),
            "relay": relay.state == "on" if relay and relay.state in ("on", "off") else None,
        }

    def get_target(self, config):
        state = self.hass.states.get(config.thermostat)
        if not state or state.state in ("unavailable", "unknown"):
            raise ValidationError("thermostat_offline")
        unit = state.attributes.get("temperature_unit", self.hass.config.units.temperature_unit)
        return finite(celsius(state.attributes.get("temperature"), unit), 5, 35, "invalid_wall_target")

    async def set_target(self, config, value):
        state = self.hass.states.get(config.thermostat)
        if not state or state.state in ("unavailable", "unknown"):
            raise ValidationError("thermostat_offline")
        if not state.attributes.get("supported_features", 0) & 1:
            raise ValidationError("unsupported_target")
        value = finite(value, config.min_target, config.max_target, "target")
        unit = state.attributes.get("temperature_unit", self.hass.config.units.temperature_unit)
        if unit in ("°F", "F"):
            value = value * 1.8 + 32
        elif unit not in ("°C", "C"):
            raise ValidationError("unsupported_device_unit")
        low, high = numeric(state.attributes.get("min_temp")), numeric(state.attributes.get("max_temp"))
        if low is not None and value < low or high is not None and value > high:
            raise ValidationError("target_range")
        try:
            await self.hass.services.async_call(
                "climate",
                "set_temperature",
                {"entity_id": config.thermostat, "temperature": value},
                blocking=True,
            )
        except HomeAssistantError as error:
            raise ValidationError("setpoint_not_confirmed") from error
