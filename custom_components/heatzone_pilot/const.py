"""Shared constants for HeatZone Pilot."""

DOMAIN = "heatzone_pilot"
VERSION = "0.4.0b1"
PANEL_PATH = "heatzone-pilot"
SIGNAL_UPDATE = f"{DOMAIN}_update"
SIGNAL_ZONES = f"{DOMAIN}_zones"
STORE_VERSION = 1
TICK_SECONDS = 30
# Documented reference-setup evidence, not automatic acceptance of every installation.
PROJECT_HARDWARE_CHECKS = {
    "timer_24h": "user_confirmed",
    "timer_renewal": "bench_verified",
    "st1820_offset_display": "user_confirmed",
    "restart": "bench_verified",
}
# Writes require an explicitly chosen "control" entry. The default simulation
# and read-only monitoring never construct an enabled device transport.
