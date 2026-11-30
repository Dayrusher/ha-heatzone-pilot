"""HeatZone Pilot lifecycle with explicit simulation, monitor and control modes."""

from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN, PANEL_PATH, VERSION
from .coordinator import HeatZoneManager
from .websocket import async_register

PLATFORMS = [Platform.CLIMATE, Platform.SENSOR, Platform.BINARY_SENSOR, Platform.SWITCH]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass, config):
    data = hass.data.setdefault(DOMAIN, {})
    if not data.get("registered"):
        await hass.http.async_register_static_paths(
            [
                StaticPathConfig(
                    f"/heatzone_pilot_static/{VERSION}", str(Path(__file__).parent / "frontend"), True
                )
            ]
        )
        async_register(hass)
        data["registered"] = True
    return True


async def async_setup_entry(hass, entry):
    data = hass.data.setdefault(DOMAIN, {})
    if data.get("manager") is not None:
        raise ConfigEntryError("Only one HeatZone Pilot entry is supported")
    manager = HeatZoneManager(hass, entry)
    try:
        await manager.async_load()
    except (ValueError, TypeError, KeyError) as err:
        raise ConfigEntryError("HeatZone Pilot configuration could not be loaded; restore a backup") from err
    entry.runtime_data = manager
    data["manager"] = manager
    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        await panel_custom.async_register_panel(
            hass,
            frontend_url_path=PANEL_PATH,
            webcomponent_name="heatzone-pilot-panel",
            sidebar_title="HeatZone Pilot",
            sidebar_icon="mdi:home-thermometer-outline",
            module_url=f"/heatzone_pilot_static/{VERSION}/panel.js",
            require_admin=True,
            config_panel_domain=DOMAIN,
        )
        await manager.async_start()
    except Exception:
        await manager.async_stop()
        await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
        frontend.async_remove_panel(hass, PANEL_PATH)
        data.pop("manager", None)
        raise
    return True


async def async_unload_entry(hass, entry):
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.async_stop()
    frontend.async_remove_panel(hass, PANEL_PATH)
    hass.data[DOMAIN].pop("manager", None)
    return True


async def async_remove_entry(hass, entry):
    from homeassistant.helpers.storage import Store

    from .const import STORE_VERSION

    await Store(hass, STORE_VERSION, f"{DOMAIN}.{entry.entry_id}").async_remove()
