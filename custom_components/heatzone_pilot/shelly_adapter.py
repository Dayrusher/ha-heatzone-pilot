"""Read native ST1820, reference and model-independent HA actuator entities."""

from __future__ import annotations

import math
from datetime import datetime, timezone

from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .actuator import actuator_capabilities, shelly_channel
from .core import ValidationError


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
    return value if unit in ("°C", "C") else None


class ShellyEntityAdapter:
    def __init__(self, hass):
        self.hass = hass

    def catalog(self):
        registry, devices = er.async_get(self.hass), dr.async_get(self.hass)
        result = {"thermostats": [], "actuators": [], "sensors": [], "notify_targets": []}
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
            if entity.platform == "shelly" and entity.domain == "climate" and "ST1820" in model.upper():
                result["thermostats"].append(item)
            elif (
                entity.domain == "switch"
                and entity.platform != "heatzone_pilot"
                and not getattr(entity, "entity_category", None)
            ):
                result["actuators"].append({**item, **actuator_capabilities(self.hass, entity.entity_id)})
            elif (
                entity.domain == "sensor"
                and state
                and state.attributes.get("unit_of_measurement") in ("°C", "°F")
            ):
                # Prevent circular feedback through our own derived sensors.
                if entity.platform != "heatzone_pilot":
                    result["sensors"].append(item)
            elif entity.domain == "notify":
                result["notify_targets"].append(item)
        known = {item["entity_id"] for item in result["sensors"]}
        for state in self.hass.states.async_all("sensor"):
            if (
                state.entity_id not in known
                and state.attributes.get("unit_of_measurement") in ("°C", "°F")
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
        for field, key in (("thermostat", "thermostats"), ("actuator", "actuators")):
            if getattr(config, field) not in {i["entity_id"] for i in catalog[key]}:
                raise ValidationError(f"unsupported_{field}")
        if set(config.references) - {i["entity_id"] for i in catalog["sensors"]}:
            raise ValidationError("unsupported_reference")

    def read(self, config):
        wall, relay = self.hass.states.get(config.thermostat), self.hass.states.get(config.actuator)
        online = wall is not None and wall.state not in ("unavailable", "unknown")
        unit = (
            wall.attributes.get("temperature_unit", self.hass.config.units.temperature_unit) if wall else None
        )
        refs, ages = {}, {}
        now = datetime.now(timezone.utc)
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
        ages["wall"] = 0
        power = None
        registry = er.async_get(self.hass)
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
            "wall": celsius(wall.attributes.get("current_temperature"), unit) if online else None,
            "target": celsius(wall.attributes.get("temperature"), unit) if online else None,
            "humidity": numeric(wall.attributes.get("current_humidity")) if online else None,
            "power": power,
            "wall_online": online,
            "references": refs,
            "ages": ages,
            "actuator_online": relay is not None and relay.state in ("on", "off"),
            "relay": relay.state == "on" if relay and relay.state in ("on", "off") else None,
        }
