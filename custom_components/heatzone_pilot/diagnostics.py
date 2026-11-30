"""Diagnostics without zone names, entity IDs, measurements or credentials."""

from .const import VERSION


async def async_get_config_entry_diagnostics(hass, entry):
    engine = entry.runtime_data.engine
    return {
        "version": VERSION,
        "mode": "simulation" if engine.simulation else "control" if engine.control else "monitor",
        "hardware_writes": engine.control,
        "zone_count": len(engine.zones),
        "zones": [
            {
                "zone": i,
                "polarity": z.polarity,
                "temperature_mode": z.temperature_mode,
                "reference_count": len(z.references),
                "min_on_seconds": z.min_on,
                "min_off_seconds": z.min_off,
                "reason": engine.controllers[zid].state.reason,
                "sync_status": engine.sync[zid].status,
            }
            for i, (zid, z) in enumerate(engine.zones.items(), 1)
        ],
    }
