"""Authenticated administration API; all mutations are checked server-side."""

try:
    import probatio as vol
except ImportError:
    import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import DOMAIN, SIGNAL_UPDATE
from .core import ValidationError

ACTIONS = (
    "get",
    "save_zone",
    "import_config",
    "vacation",
    "frost",
    "delete_zone",
    "target",
    "enable",
    "summer",
    "notifications",
    "ventilation",
    "simulation_input",
    "pause",
    "advance",
    "test_notification",
)


def async_register(hass):
    websocket_api.async_register_command(hass, async_request)
    websocket_api.async_register_command(hass, async_subscribe)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/subscribe"})
@callback
def async_subscribe(hass, connection, msg):
    if connection.user is None or not connection.user.is_admin:
        raise Unauthorized

    @callback
    def changed():
        connection.send_message(websocket_api.event_message(msg["id"], {}))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_UPDATE, changed)
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/request",
        vol.Required("action"): vol.In(ACTIONS),
        vol.Optional("payload", default=dict): dict,
        vol.Optional("revision"): int,
    }
)
@websocket_api.async_response
async def async_request(hass, connection, msg):
    if connection.user is None or not connection.user.is_admin:
        raise Unauthorized
    manager = hass.data.get(DOMAIN, {}).get("manager")
    if manager is None:
        connection.send_error(msg["id"], "not_loaded", "HeatZone Pilot is not loaded")
        return
    try:
        result = await manager.async_command(msg["action"], msg["payload"], msg.get("revision"))
    except (ValidationError, HomeAssistantError) as err:
        connection.send_error(msg["id"], "invalid_request", str(err))
    else:
        connection.send_result(msg["id"], result)
