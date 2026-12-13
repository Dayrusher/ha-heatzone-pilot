"""Real Core/HTTP/WS/ConfigFlow/entity lifecycle test with no real device I/O.

Run in a separate Python >=3.14.2 process with HA Core 2026.11.3 or 2026.12.1 and its
matching frontend installed. On Windows an unrelated Bluetooth import type is
replaced. Shelly is explicitly marked loaded without starting discovery; this
test exercises OUR simulation integration, not the real Shelly device stack.
Unrelated default integrations are omitted from this minimal Core fixture.
"""

import argparse
import asyncio
import faulthandler
import json
import logging
import sys
import types
from datetime import datetime, timedelta, timezone
from importlib.metadata import version
from pathlib import Path
from unittest.mock import AsyncMock, patch
from zipfile import ZipFile

if sys.platform == "win32":
    bluetooth = types.ModuleType("habluetooth")
    bluetooth.BluetoothServiceInfoBleak = type("BluetoothServiceInfoBleak", (), {})
    sys.modules["habluetooth"] = bluetooth

from aiohttp import ClientSession, TCPConnector
from aiohttp.resolver import ThreadedResolver
from homeassistant import bootstrap, loader
from homeassistant.components import network
from homeassistant.core import HomeAssistant

DOMAIN = "heatzone_pilot"


class UnexpectedErrors(logging.Handler):
    """Fail on background errors too; the deliberately rejected user is expected."""

    def __init__(self):
        super().__init__(logging.ERROR)
        self.errors = []

    def emit(self, record):
        message = record.getMessage()
        if (
            record.name == "homeassistant.components.websocket_api.http.connection"
            and "Error handling message: Unauthorized (unauthorized)" in message
            and "Isolated system-test reader" in message
        ):
            return
        self.errors.append(f"{record.name}: {message}")


def install_package(package, directory):
    directory = directory.resolve()
    directory.mkdir(parents=True, exist_ok=True)
    with ZipFile(package) as archive:
        assert all(
            p.startswith("custom_components/heatzone_pilot/") and ".." not in Path(p).parts
            for p in archive.namelist()
        )
        for member in archive.infolist():
            destination = (directory / member.filename).resolve()
            assert destination.is_relative_to(directory)
        archive.extractall(directory)


async def wait_for(hass, condition, label):
    async with asyncio.timeout(8):
        while not condition():
            await asyncio.sleep(0.02)
    await hass.async_block_till_done()
    print("PASS", label, flush=True)


async def access_token(hass, *, admin=True):
    name = "Isolated system-test admin" if admin else "Isolated system-test reader"
    users = await hass.auth.async_get_users()
    user = next((u for u in users if u.name == name), None)
    if user is None:
        user = await hass.auth.async_create_user(
            name, group_ids=["system-admin" if admin else "system-users"], local_only=True
        )
    refresh = await hass.auth.async_create_refresh_token(user, client_id="http://127.0.0.1/")
    return hass.auth.async_create_access_token(refresh)


class WsClient:
    def __init__(self, connection):
        self.ws, self.serial = connection, 0

    async def request(self, kind, **values):
        self.serial += 1
        await self.ws.send_json({"id": self.serial, "type": kind, **values})
        response = await self.ws.receive_json(timeout=10)
        assert response["id"] == self.serial, response
        return response

    async def command(self, action, payload=None, revision=None):
        values = {"action": action, "payload": payload or {}}
        if action != "get":
            values["revision"] = revision
        response = await self.request(DOMAIN + "/request", **values)
        assert response["success"], response
        return response["result"]


async def connect(session, base, token):
    socket = await session.ws_connect(base + "/api/websocket")
    assert (await socket.receive_json(timeout=5))["type"] == "auth_required"
    await socket.send_json({"type": "auth", "access_token": token})
    assert (await socket.receive_json(timeout=5))["type"] == "auth_ok"
    return WsClient(socket)


async def scenario(args):
    errors = UnexpectedErrors()
    logging.getLogger().addHandler(errors)
    directory = args.config.resolve()
    assert directory.name.startswith("hzp-system-"), "Use a dedicated hzp-system-* config directory"
    if args.phase == "initial":
        assert not (directory / ".storage/core.config_entries").exists(), (
            "Initial phase requires an unused test config"
        )
        install_package(args.package, directory)
    hass = HomeAssistant(str(directory))
    hass.config.skip_pip = True
    loader.async_setup(hass)
    # External hardware dependency is represented ONLY at this test boundary.
    hass.config.components.update({"shelly", "bluetooth", "usb", "zeroconf", "ssdp", "dhcp"})
    config = {
        "homeassistant": {
            "name": "HZP isolated system test",
            "latitude": 0,
            "longitude": 0,
            "elevation": 0,
            "unit_system": "metric",
            "time_zone": "Europe/Berlin",
            "country": "DE",
        },
        "http": {"server_host": ["127.0.0.1"], "server_port": args.port},
        "frontend": {},
        "config": {},
        "system_log": {},
        "recorder": {"db_url": f"sqlite:///{(directory / 'history.db').as_posix()}", "commit_interval": 1},
        "history": {},
    }
    base = f"http://127.0.0.1:{args.port}"
    report = {
        "kind": "real_core_loopback_system_test",
        "platform": sys.platform,
        "ha_core": version("homeassistant"),
        "ha_frontend": version("home-assistant-frontend"),
        "phase": args.phase,
        "external_shelly_stack": "not started; no discovery",
        "checks": [],
    }

    def passed(name):
        report["checks"].append(name)
        print("PASS", name, flush=True)

    try:
        with (
            patch.object(network, "async_get_source_ip", new=AsyncMock(return_value="127.0.0.1")),
            patch.object(bootstrap, "DEFAULT_INTEGRATIONS", {"frontend", "config", "system_log"}),
        ):
            assert await bootstrap.async_from_config_dict(config, hass) is hass
            await hass.async_start()
            passed("real Core startup")
            token = await access_token(hass)
            async with ClientSession(connector=TCPConnector(resolver=ThreadedResolver())) as session:
                async with session.get(base + "/") as response:
                    assert response.status == 200 and "Home Assistant" in await response.text()
                async with session.get(base + "/api/") as response:
                    assert response.status == 401
                passed("frontend served and unauthenticated API rejected")
                headers = {"Authorization": "Bearer " + token}
                if args.phase == "initial":
                    async with session.post(
                        base + "/api/config/config_entries/flow", json={"handler": DOMAIN}, headers=headers
                    ) as response:
                        data = await response.json()
                        assert response.status == 200 and data["type"] == "form", data
                    passed("actual HTTP config flow starts")
                    async with session.post(
                        base + "/api/config/config_entries/flow/" + data["flow_id"],
                        json={"mode": "simulation"},
                        headers=headers,
                    ) as response:
                        created = await response.json()
                        assert response.status == 200 and created["type"] == "create_entry", created
                    await wait_for(
                        hass,
                        lambda: DOMAIN in hass.data and hass.data[DOMAIN].get("manager") is not None,
                        "entry setup",
                    )
                else:
                    assert hass.data[DOMAIN].get("manager") is not None
                    passed("entry automatically reloaded from stored configuration")
                manager = hass.data[DOMAIN]["manager"]
                report["version"] = manager.engine.snapshot()["version"]
                loaded = sys.modules["custom_components." + DOMAIN].__file__
                assert Path(loaded).resolve().is_relative_to(directory)
                passed("integration loaded from installed ZIP, not source checkout")
                admin = await connect(session, base, token)
                state = await admin.command("get")
                if args.phase == "initial":
                    assert state["zones"] == [] and not state["hardware_writes"]
                    passed("first installation has no personal presets")
                    observer = await connect(session, base, token)
                    subscription = await observer.request(DOMAIN + "/subscribe")
                    assert subscription["success"], subscription
                    state = await admin.command(
                        "save_zone",
                        {
                            "id": "system_a",
                            "name": "Systemtest A",
                            "source_kind": "sensor",
                            "smoothing": 0,
                            "min_on": 0,
                            "min_off": 0,
                        },
                        state["revision"],
                    )
                    await wait_for(
                        hass,
                        lambda: (
                            len([s for s in hass.states.async_all() if s.attributes.get("simulation")]) >= 1
                        ),
                        "native climate entity added",
                    )
                    event = await observer.ws.receive_json(timeout=5)
                    assert event["type"] == "event" and event["id"] == subscription["id"], event
                    await observer.ws.close()
                    passed("admin subscription signals real zone updates")
                    climate_entity = next(
                        s.entity_id
                        for s in hass.states.async_all("climate")
                        if s.attributes.get("simulation")
                    )
                    state = await admin.command(
                        "simulation_input",
                        {"zone_id": "system_a", "values": {"wall": 19, "humidity": 57.5}},
                        state["revision"],
                    )
                    await wait_for(
                        hass,
                        lambda: hass.states.get(climate_entity).attributes.get("hvac_action") == "heating",
                        "native climate state reflects regulation",
                    )
                    async with session.post(
                        base + "/api/services/climate/set_temperature",
                        json={"entity_id": climate_entity, "temperature": 23},
                        headers=headers,
                    ) as response:
                        assert response.status == 200, await response.text()
                    await wait_for(
                        hass,
                        lambda: hass.states.get(climate_entity).attributes.get("temperature") == 23,
                        "native climate service changes setpoint",
                    )
                    state = await admin.command("get")
                    from homeassistant.components.recorder import get_instance

                    await wait_for(
                        hass,
                        lambda: len(hass.states.async_all("binary_sensor")) == 4,
                        "native problem, valve and airing binary sensors added",
                    )
                    valve = next(
                        s
                        for s in hass.states.async_all("binary_sensor")
                        if s.attributes.get("device_class") == "opening"
                    )
                    assert valve.state == "on", valve
                    demand_id = next(
                        x.entity_id
                        for x in hass.states.async_all("binary_sensor")
                        if x.attributes.get("icon") == "mdi:radiator"
                    )
                    assert hass.states.get(demand_id).state == "on"
                    passed("global heat demand includes a heating zone")
                    assert state["zones"][0]["sync"]["status"] == "local"
                    state = await admin.command(
                        "ventilation",
                        {
                            "zone_id": "system_a",
                            "settings": {
                                "enabled": True,
                                "auto_pause": True,
                                "confirm_seconds": 0,
                                "notify_after": 0,
                            },
                        },
                        state["revision"],
                    )
                    state = await admin.command("advance", {"seconds": 300}, state["revision"])
                    state = await admin.command(
                        "simulation_input",
                        {"zone_id": "system_a", "values": {"wall": 18, "humidity": 40}},
                        state["revision"],
                    )
                    await wait_for(
                        hass,
                        lambda: any(
                            s.state == "on" and s.attributes.get("device_class") == "window"
                            for s in hass.states.async_all("binary_sensor")
                        ),
                        "native airing entity reflects inferred ventilation",
                    )
                    assert state["zones"][0]["ventilation"]["heating_paused"]
                    assert state["zones"][0]["state"]["enabled"]
                    assert state["zones"][0]["state"]["target"] == 23
                    assert not state["zones"][0]["state"]["opened"]
                    await wait_for(
                        hass,
                        lambda: hass.states.get(demand_id).state == "off",
                        "global demand stops on an airing hold",
                    )
                    assert any(e.get("message") == "ventilation_open" for e in state["events"]), state[
                        "events"
                    ]
                    state = await admin.command(
                        "ventilation",
                        {
                            "zone_id": "system_a",
                            "settings": {"enabled": True, "auto_pause": False, "notify_after": 300},
                        },
                        state["revision"],
                    )
                    assert state["zones"][0]["state"]["opened"]
                    passed(
                        "live airing settings pause and resume without changing local target or enabled preference"
                    )
                    assert state["history_available"]
                    entities = state["zones"][0]["history_entities"]
                    assert set(entities) == {
                        "temperature",
                        "target",
                        "wall",
                        "humidity",
                        "opened",
                        "airing",
                        "blocked",
                        "filtered",
                        "effective",
                        "fault",
                    }
                    from homeassistant.helpers import entity_registry as er

                    registry = er.async_get(hass)
                    registry.async_update_entity(
                        entities["humidity"]["entity_id"], new_entity_id="sensor.hzp_system_humidity_renamed"
                    )
                    registry.async_update_entity(
                        entities["opened"]["entity_id"],
                        new_entity_id="binary_sensor.hzp_system_valve_renamed",
                    )
                    await wait_for(
                        hass,
                        lambda: hass.states.get("sensor.hzp_system_humidity_renamed") is not None,
                        "renamed humidity entity available",
                    )
                    state = await admin.command("get")
                    entities = state["zones"][0]["history_entities"]
                    assert entities["humidity"] == {
                        "entity_id": "sensor.hzp_system_humidity_renamed",
                        "unit": "%",
                    }
                    assert entities["opened"] == {
                        "entity_id": "binary_sensor.hzp_system_valve_renamed",
                        "unit": None,
                    }
                    for key in ("filtered", "deviation", "blocked"):
                        entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"system_a_{key}")
                        native = hass.states.get(entity_id)
                        assert native is not None and native.state not in ("unknown", "unavailable"), (
                            key,
                            native,
                        )
                        assert native.attributes["friendly_name"] != "Systemtest A", native
                    passed("new numeric entities have translated names and usable native values")
                    await get_instance(hass).async_block_till_done()
                    history = await admin.request(
                        "history/history_during_period",
                        start_time=(datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
                        end_time=(datetime.now(timezone.utc) + timedelta(seconds=1)).isoformat(),
                        entity_ids=[value["entity_id"] for value in entities.values()],
                        include_start_time_state=True,
                        significant_changes_only=False,
                        minimal_response=False,
                        no_attributes=False,
                    )
                    assert history["success"] and any(history["result"].values()), history
                    point = next(points[0] for points in history["result"].values() if points)
                    assert "s" in point and "lu" in point and "a" in point, point
                    assert any(
                        float(row["s"]) == 57.5 and row["a"].get("unit_of_measurement") == "%"
                        for row in history["result"][entities["humidity"]["entity_id"]]
                    ), history
                    passed(
                        "real Recorder returns temperature and renamed humidity history with percent units through authenticated WebSocket"
                    )
                    assert {row["s"] for row in history["result"][entities["opened"]["entity_id"]]} >= {
                        "on",
                        "off",
                    }, history
                    passed("real Recorder returns renamed valve binary history with open and closed states")
                    stale = await admin.request(
                        DOMAIN + "/request",
                        action="target",
                        payload={"zone_id": "system_a", "value": 24},
                        revision=state["revision"] - 1,
                    )
                    assert not stale["success"] and stale["error"]["code"] == "invalid_request"
                    passed("stale WebSocket editor rejected")
                    reader = await connect(session, base, await access_token(hass, admin=False))
                    denied = await reader.request(DOMAIN + "/request", action="get", payload={})
                    assert not denied["success"], denied
                    await reader.ws.close()
                    passed("real WebSocket non-admin access rejected")
                    async with session.get(
                        base + f"/heatzone_pilot_static/{state['version']}/panel.js"
                    ) as response:
                        assert response.status == 200 and "HeatZonePilotPanel" in await response.text()
                    async with session.get(
                        base + f"/heatzone_pilot_static/{state['version']}/insights.js"
                    ) as response:
                        assert response.status == 200 and "periodStats" in await response.text()
                    passed("packaged panel and statistics module served by real HTTP registration")
                    async with session.post(
                        base + "/api/services/climate/set_hvac_mode",
                        json={"entity_id": climate_entity, "hvac_mode": "off"},
                        headers=headers,
                    ) as response:
                        assert response.status == 200, await response.text()
                    await wait_for(
                        hass, lambda: hass.states.get(climate_entity).state == "off", "native climate OFF"
                    )
                    state = await admin.command("get")
                    assert state["zones"][0]["state"]["target"] == 23
                    assert not state["zones"][0]["state"]["enabled"]
                    state = await admin.command(
                        "save_zone", {**state["zones"][0]["config"], "min_off": 1800}, state["revision"]
                    )
                    async with session.post(
                        base + "/api/services/climate/set_hvac_mode",
                        json={"entity_id": climate_entity, "hvac_mode": "heat"},
                        headers=headers,
                    ) as response:
                        assert response.status == 200, await response.text()
                    await wait_for(
                        hass,
                        lambda: hass.states.get(climate_entity).attributes.get("hvac_action") == "heating",
                        "native manual HEAT immediately bypasses the 30-minute closed dwell",
                    )
                    state = await admin.command("get")
                    assert state["zones"][0]["state"]["blocked_seconds"] == 0
                    assert not state["zones"][0]["state"]["manual_reopen_pending"]
                    async with session.post(
                        base + "/api/services/climate/set_hvac_mode",
                        json={"entity_id": climate_entity, "hvac_mode": "off"},
                        headers=headers,
                    ) as response:
                        assert response.status == 200, await response.text()
                    await wait_for(
                        hass,
                        lambda: hass.states.get(climate_entity).state == "off",
                        "native OFF restored for restart test",
                    )
                    report["climate_entity"] = climate_entity
                else:
                    assert len(state["zones"]) == 1
                    zone = state["zones"][0]
                    assert zone["state"]["target"] == 23 and not zone["state"]["enabled"]
                    assert not zone["state"]["opened"] and zone["state"]["lease_deadline"] is None
                    assert zone["config"]["source_kind"] == "sensor"
                    assert zone["config"]["ventilation"]["notify_after"] == 300
                    assert not zone["config"]["ventilation"]["auto_pause"]
                    assert not zone["ventilation"]["active"]
                    passed(
                        "sensor source and airing settings survive restart; inference relearns without replay"
                    )
                    passed("setpoint and OFF survive a fresh process; no lease restored")
                    changed = {**zone["config"], "name": "Systemtest A renamed"}
                    state = await admin.command("save_zone", changed, state["revision"])
                    climate_entity = next(
                        s.entity_id
                        for s in hass.states.async_all("climate")
                        if s.attributes.get("simulation")
                    )
                    await wait_for(
                        hass,
                        lambda: (
                            "renamed" in hass.states.get(climate_entity).attributes.get("friendly_name", "")
                        ),
                        "native device name updates",
                    )
                    old_manager = manager
                    entry = hass.config_entries.async_entries(DOMAIN)[0]
                    async with session.post(
                        base + f"/api/config/config_entries/entry/{entry.entry_id}/reload",
                        json={},
                        headers=headers,
                    ) as response:
                        assert response.status == 200, await response.text()
                    manager = hass.data[DOMAIN]["manager"]
                    assert manager is not old_manager and old_manager._stopped
                    assert len(hass.states.async_all("climate")) == 1
                    state = await admin.command("get")
                    assert state["zones"][0]["state"]["target"] == 23
                    assert not state["zones"][0]["state"]["enabled"]
                    passed("actual entry reload preserves preferences without duplicate climates")
                    await admin.command("delete_zone", {"zone_id": "system_a"}, state["revision"])
                    await wait_for(
                        hass, lambda: not hass.states.async_all("climate"), "native zone entities removed"
                    )
                    assert manager.engine.snapshot()["zones"] == []
                    passed("zone deletion removes native climate")
                    await wait_for(
                        hass,
                        lambda: (
                            len(hass.states.async_all("binary_sensor")) == 1
                            and hass.states.async_all("binary_sensor")[0].state == "off"
                        ),
                        "zone deletion leaves only the inactive central heat demand",
                    )
                await admin.ws.close()
            await hass.async_block_till_done()
    finally:
        await hass.async_stop(force=True)
    assert manager._stopped
    assert manager._unsub_tick is None and manager._unsub_states is None
    try:
        await manager.async_command("summer", {"value": True}, manager.engine.revision)
    except ValueError as error:
        assert str(error) == "integration_unloaded"
    else:
        raise AssertionError("A stopped manager accepted a command")
    passed("Core stopped cleanly")
    logging.getLogger().removeHandler(errors)
    assert not errors.errors, errors.errors
    passed("no unexpected background errors")
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--phase", choices=("initial", "restart"), default="initial")
    parser.add_argument("--port", type=int, default=7183)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)
    faulthandler.dump_traceback_later(60, exit=True)
    asyncio.run(scenario(args))
    faulthandler.cancel_dump_traceback_later()
