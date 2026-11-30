"""Shared constants for HeatZone Pilot."""

DOMAIN = "heatzone_pilot"
VERSION = "0.3.0b1"
PANEL_PATH = "heatzone-pilot"
SIGNAL_UPDATE = f"{DOMAIN}_update"
SIGNAL_ZONES = f"{DOMAIN}_zones"
STORE_VERSION = 1
TICK_SECONDS = 30
# Writes require an explicitly chosen "control" entry. The default simulation
# and read-only monitoring never construct an enabled device transport.
