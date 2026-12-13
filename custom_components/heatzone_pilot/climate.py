"""Native virtual climate entities for HeatZone Pilot zones."""

from homeassistant.components.climate import ClimateEntity, ClimateEntityFeature, HVACAction, HVACMode
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.exceptions import HomeAssistantError

from .core import ValidationError
from .entity import ZoneEntity, setup_dynamic


async def async_setup_entry(hass, entry, async_add_entities):
    setup_dynamic(hass, entry, async_add_entities, lambda manager, zid: [ZoneClimate(manager, zid)])


class ZoneClimate(ZoneEntity, ClimateEntity):
    _attr_name = None
    _attr_hvac_modes = [HVACMode.HEAT, HVACMode.OFF]
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS

    def __init__(self, manager, zone_id):
        super().__init__(manager, zone_id, "climate")
        self._attr_supported_features = (
            (
                ClimateEntityFeature.TARGET_TEMPERATURE
                | ClimateEntityFeature.TURN_ON
                | ClimateEntityFeature.TURN_OFF
            )
            if manager.engine.controls_allowed
            else ClimateEntityFeature(0)
        )

    @property
    def native_current_temperature(self):
        return self.state_data.temperature.value

    @property
    def native_target_temperature(self):
        return self.state_data.target

    @property
    def current_humidity(self):
        return self.manager.engine.inputs[self.zone_id].get("humidity")

    @property
    def min_temp(self):
        return self.config.min_target

    @property
    def max_temp(self):
        return self.config.max_target

    @property
    def target_temperature_step(self):
        return self.config.target_step

    @property
    def hvac_mode(self):
        return HVACMode.HEAT if self.state_data.enabled and not self.manager.engine.summer else HVACMode.OFF

    @property
    def hvac_action(self):
        if (
            self.manager.engine.control
            and self.manager.engine.executions.get(self.zone_id, {}).get("status") == "error"
        ):
            return None
        if self.state_data.opened is None:
            return None
        if self.hvac_mode == HVACMode.OFF:
            return HVACAction.OFF
        if self.state_data.exercise_until is not None:
            return HVACAction.IDLE
        return HVACAction.HEATING if self.state_data.opened else HVACAction.IDLE

    @property
    def extra_state_attributes(self):
        return {
            "simulation": self.manager.engine.simulation,
            "reason": self.state_data.reason,
            "effective_target_celsius": self.manager.engine.effective_target(self.zone_id),
            "temperature_source": self.state_data.temperature.source,
            "synchronization": self.manager.engine.sync[self.zone_id].status,
            "pending_target_temperature": self.manager.engine.sync[self.zone_id].pending,
            "failed_target_temperature": self.manager.engine.sync[self.zone_id].failed_target,
            "hardware_writes": self.manager.engine.control,
            "source_kind": self.config.source_kind,
            "ventilation": self.manager.engine.ventilation_snapshot(self.zone_id),
        }

    async def async_set_temperature(self, **kwargs):
        await self._command("target", kwargs[ATTR_TEMPERATURE])

    async def async_set_hvac_mode(self, hvac_mode):
        if hvac_mode not in self.hvac_modes:
            raise HomeAssistantError("Unsupported HVAC mode")
        await self._command("enable", hvac_mode == HVACMode.HEAT)

    async def _command(self, action, value):
        try:
            await self.manager.async_command(
                action, {"zone_id": self.zone_id, "value": value}, self.manager.engine.revision
            )
        except ValidationError as err:
            raise HomeAssistantError(str(err)) from err
