"""Isolated adapter tests against real HA classes; no HA server or devices.

Run separately with Python >=3.14.2 and HA Core 2026.11.3 or 2026.12.1 installed.
Registries / unrelated external integrations are mocked at the I/O boundary.
These tests do not constitute a full HA installation or hardware acceptance.
On Windows, the Bluetooth type imported by HA's unrelated OAuth helper is a
stand-in; no Bluetooth transport, scanner, or Home Assistant API is mocked by it.
"""

import asyncio
import importlib
import inspect
import sys
import tempfile
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

if sys.platform == "win32":
    bluetooth_types = types.ModuleType("habluetooth")
    bluetooth_types.BluetoothServiceInfoBleak = type("BluetoothServiceInfoBleak", (), {})
    sys.modules["habluetooth"] = bluetooth_types

from homeassistant.config_entries import ConfigEntries, ConfigEntryState  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402
from homeassistant.exceptions import Unauthorized  # noqa: E402
from homeassistant.util.unit_system import METRIC_SYSTEM  # noqa: E402

component = importlib.import_module("custom_components.heatzone_pilot")
flow_module = importlib.import_module("custom_components.heatzone_pilot.config_flow")
adapter_module = importlib.import_module("custom_components.heatzone_pilot.shelly_adapter")
climate_module = importlib.import_module("custom_components.heatzone_pilot.climate")
sensor_module = importlib.import_module("custom_components.heatzone_pilot.sensor")
ws_module = importlib.import_module("custom_components.heatzone_pilot.websocket")
engine_module = importlib.import_module("custom_components.heatzone_pilot.engine")
manager_module = importlib.import_module("custom_components.heatzone_pilot.coordinator")
transport_module = importlib.import_module("custom_components.heatzone_pilot.native_transport")


class HaContractTests(unittest.IsolatedAsyncioTestCase):
    async def test_simulation_reads_selected_real_contact_without_actuation(self):
        manager = manager_module.HeatZoneManager(
            self.hass, SimpleNamespace(data={"mode": "simulation"}, entry_id="testcontact")
        )
        self.hass.states.async_set("binary_sensor.window", "off", {"device_class": "window"})
        try:
            self.assertIn(
                "binary_sensor.window", [x["entity_id"] for x in manager.snapshot()["catalog"]["contacts"]]
            )
            await manager.async_command(
                "save_zone",
                {"id": "a", "name": "A", "contacts": ["binary_sensor.window"], "contact_pause": True},
                manager.engine.revision,
            )
            self.assertIsNone(manager.runner)
            self.assertFalse(manager.engine.inputs["a"]["contact_open"])
            self.hass.states.async_set("binary_sensor.window", "on", {"device_class": "window"})
            await self.hass.async_block_till_done()
            self.assertTrue(manager.engine.inputs["a"]["contact_open"])
            self.assertEqual(manager.engine.controllers["a"].state.reason, "window_open")
            self.assertFalse(manager.engine.heat_demand)
        finally:
            await manager.async_stop()

    async def test_subscribe_and_unsubscribe(self):
        connection = Mock()
        connection.subscriptions = {}
        connection.user.is_admin = True
        ws_module.async_subscribe(self.hass, connection, {"id": 42, "type": "heatzone_pilot/subscribe"})
        manager_module.async_dispatcher_send(self.hass, manager_module.SIGNAL_UPDATE)
        await self.hass.async_block_till_done()
        connection.send_message.assert_called_once()
        connection.subscriptions[42]()
        manager_module.async_dispatcher_send(self.hass, manager_module.SIGNAL_UPDATE)
        await self.hass.async_block_till_done()
        connection.send_message.assert_called_once()
        connection.user.is_admin = False
        with self.assertRaises(Unauthorized):
            ws_module.async_subscribe(self.hass, connection, {"id": 43})

    async def test_notification_test_uses_saved_destinations_only_outside_simulation(self):
        for mode in ("simulation", "monitor"):
            manager = manager_module.HeatZoneManager(
                self.hass, SimpleNamespace(data={"mode": mode}, entry_id="test")
            )
            manager.engine.notifications.targets = ["notify.test"]
            with (
                patch.object(manager_module.persistent_notification, "async_create") as local,
                patch.object(manager, "snapshot", return_value={}),
                patch.object(manager, "_deliver", new=AsyncMock(return_value=True)) as deliver,
            ):
                await manager.async_command("test_notification", {}, manager.engine.revision)
                self.assertEqual(deliver.await_count, int(mode == "monitor"))
                self.assertEqual(local.call_count, int(mode == "monitor"))
                if mode == "monitor":
                    deliver.return_value = False
                    with self.assertRaisesRegex(ValueError, "notification_delivery_failed"):
                        await manager.async_command("test_notification", {}, manager.engine.revision)

    async def test_delete_requires_fresh_closed_readback(self):
        manager = manager_module.HeatZoneManager(
            self.hass, SimpleNamespace(data={"mode": "control"}, entry_id="test")
        )
        e = manager.engine
        e.put_zone({"id": "a", "name": "A", "thermostat": "climate.wall", "actuator": "switch.test"})
        e.controllers["a"].state.opened = False
        e.executions["a"] = {"status": "observed"}
        for opened, remaining in ((True, 0), (None, 0), (False, 20)):
            with patch.object(
                manager.runner.actuator,
                "actor_status",
                new=AsyncMock(return_value=SimpleNamespace(opened=opened, remaining=remaining)),
            ):
                with self.assertRaisesRegex(ValueError, "disable_zone_before_delete"):
                    await manager.async_command("delete_zone", {"zone_id": "a"}, e.revision)
                self.assertIn("a", e.zones)

    async def test_native_climate_off_heat_releases_only_manual_closed_dwell(self):
        entry = SimpleNamespace(data={"mode": "simulation"}, entry_id="hzp-manual-reopen")
        manager = manager_module.HeatZoneManager(self.hass, entry)
        engine = manager.engine
        engine.put_zone(
            {"id": "a", "name": "A", "source_kind": "sensor", "smoothing": 0, "min_on": 0, "min_off": 1800}
        )
        engine.simulated_input("a", {"wall": 19})
        engine.tick(0)
        entity = climate_module.ZoneClimate(manager, "a")
        try:
            await entity.async_set_hvac_mode("off")
            self.assertFalse(engine.controllers["a"].state.opened)
            await entity.async_set_hvac_mode("heat")
            self.assertTrue(engine.controllers["a"].state.opened)
            self.assertEqual(engine.controllers["a"].state.blocked_seconds, 0)
            self.assertFalse(engine.controllers["a"].state.manual_reopen_pending)
        finally:
            await manager.async_stop()

    async def test_history_resolves_renamed_valve_binary_entity_without_numeric_unit(self):
        entry = SimpleNamespace(data={"mode": "simulation"}, entry_id="hzp-history-valve")
        manager = manager_module.HeatZoneManager(self.hass, entry)
        manager.engine.put_zone({"id": "a", "name": "A"})
        registry = SimpleNamespace(
            async_get_entity_id=lambda domain, platform, unique: (
                "binary_sensor.renamed_valve"
                if domain == "binary_sensor" and unique == "a_valve_open"
                else None
            )
        )
        with patch.object(manager_module.er, "async_get", return_value=registry):
            self.assertEqual(
                manager.snapshot()["zones"][0]["history_entities"]["opened"],
                {"entity_id": "binary_sensor.renamed_valve", "unit": None},
            )

    async def test_history_resolves_renamed_humidity_entity_and_percent_unit(self):
        entry = SimpleNamespace(data={"mode": "simulation"}, entry_id="hzp-history")
        manager = manager_module.HeatZoneManager(self.hass, entry)
        manager.engine.put_zone({"id": "a", "name": "A"})
        registry = SimpleNamespace(
            async_get_entity_id=lambda domain, platform, unique: (
                "sensor.renamed_rh" if unique == "a_humidity" else None
            )
        )
        with patch.object(manager_module.er, "async_get", return_value=registry):
            self.assertEqual(
                manager.snapshot()["zones"][0]["history_entities"]["humidity"],
                {"entity_id": "sensor.renamed_rh", "unit": "%"},
            )
            self.hass.states.async_set("sensor.renamed_rh", "57.5", {"unit_of_measurement": "%"})
            self.assertEqual(manager.snapshot()["zones"][0]["history_entities"]["humidity"]["unit"], "%")

    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.hass = HomeAssistant(self.temp.name)
        self.hass.config_entries = ConfigEntries(self.hass, {})
        self.hass.config.units = METRIC_SYSTEM
        await self.hass.config_entries.async_initialize()
        manager_module.dr.async_setup(self.hass)
        await manager_module.dr.async_load(self.hass, load_empty=True)
        await manager_module.er.async_load(self.hass, load_empty=True)

    async def asyncTearDown(self):
        await self.hass.async_stop(force=True)
        await asyncio.sleep(0)
        self.temp.cleanup()

    async def test_config_flow_shows_modes_without_creating_zones(self):
        flow = flow_module.HeatZonePilotFlow()
        flow.hass = self.hass
        flow.context = {"source": "user"}
        flow.flow_id = "test-flow"
        result = await flow.async_step_user()
        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "user")
        result = await flow.async_step_user({"mode": "simulation"})
        self.assertEqual(result["type"], "create_entry")
        self.assertEqual(result["data"], {"mode": "simulation"})

    async def test_setup_registers_assets_once_without_creating_zones(self):
        self.hass.http = SimpleNamespace(async_register_static_paths=AsyncMock())
        with patch.object(component, "async_register") as register:
            await component.async_setup(self.hass, {})
            await component.async_setup(self.hass, {})
        self.hass.http.async_register_static_paths.assert_awaited_once()
        register.assert_called_once()
        self.assertNotIn("manager", self.hass.data["heatzone_pilot"])

    async def test_entry_lifecycle_and_cleanup(self):
        manager = SimpleNamespace(async_load=AsyncMock(), async_start=AsyncMock(), async_stop=AsyncMock())
        entry = SimpleNamespace(data={"mode": "simulation"}, entry_id="hzp-entry", runtime_data=None)
        self.hass.data["heatzone_pilot"] = {"registered": True}
        with (
            patch.object(component, "HeatZoneManager", return_value=manager),
            patch.object(self.hass.config_entries, "async_forward_entry_setups", new=AsyncMock()) as forward,
            patch.object(
                self.hass.config_entries, "async_unload_platforms", new=AsyncMock(return_value=True)
            ),
            patch.object(component.panel_custom, "async_register_panel", new=AsyncMock()) as panel,
            patch.object(component.frontend, "async_remove_panel") as remove,
        ):
            self.assertTrue(await component.async_setup_entry(self.hass, entry))
            forward.assert_awaited_once()
            panel.assert_awaited_once()
            self.assertIs(entry.runtime_data, manager)
            manager.async_start.assert_awaited_once()
            self.assertTrue(await component.async_unload_entry(self.hass, entry))
            manager.async_stop.assert_awaited_once()
            remove.assert_called_once()
        self.assertNotIn("manager", self.hass.data["heatzone_pilot"])

    async def test_failed_panel_setup_cleans_up_manager(self):
        manager = SimpleNamespace(async_load=AsyncMock(), async_start=AsyncMock(), async_stop=AsyncMock())
        entry = SimpleNamespace(data={"mode": "simulation"}, entry_id="hzp-entry", runtime_data=None)
        self.hass.data["heatzone_pilot"] = {"registered": True}
        with (
            patch.object(component, "HeatZoneManager", return_value=manager),
            patch.object(self.hass.config_entries, "async_forward_entry_setups", new=AsyncMock()),
            patch.object(
                self.hass.config_entries, "async_unload_platforms", new=AsyncMock(return_value=True)
            ),
            patch.object(
                component.panel_custom,
                "async_register_panel",
                new=AsyncMock(side_effect=RuntimeError("test")),
            ),
            patch.object(component.frontend, "async_remove_panel"),
        ):
            with self.assertRaises(RuntimeError):
                await component.async_setup_entry(self.hass, entry)
        manager.async_stop.assert_awaited_once()
        self.assertNotIn("manager", self.hass.data["heatzone_pilot"])

    async def test_state_reading_converts_units_and_does_not_use_last_changed(self):
        self.hass.states.async_set(
            "climate.wall",
            "heat",
            {
                "temperature": 71.6,
                "current_temperature": 73.4,
                "current_humidity": 48,
                "temperature_unit": "°F",
            },
        )
        self.hass.states.async_set("switch.actor", "on")
        self.hass.states.async_set("sensor.ref", "20.5", {"unit_of_measurement": "°C"})
        config = engine_module.ZoneConfig.parse(
            {
                "id": "a",
                "name": "A",
                "thermostat": "climate.wall",
                "actuator": "switch.actor",
                "references": ["sensor.ref"],
            },
            simulation=False,
        )
        adapter = adapter_module.ShellyEntityAdapter(self.hass)
        registry = SimpleNamespace(async_get=lambda entity_id: None)
        with patch.object(adapter_module.er, "async_get", return_value=registry):
            result = adapter.read(config)
        self.assertAlmostEqual(result["wall"], 23)
        self.assertAlmostEqual(result["target"], 22)
        self.assertTrue(result["relay"])
        self.assertEqual(result["references"]["sensor.ref"], 20.5)
        self.assertLess(result["ages"]["sensor.ref"], 2)
        self.hass.states.async_set("climate.wall", "unavailable")
        with patch.object(adapter_module.er, "async_get", return_value=registry):
            self.assertIsNone(adapter.read(config)["wall"])

    async def test_native_entity_properties(self):
        engine = engine_module.Engine(simulation=True)
        engine.put_zone({"id": "a", "name": "A", "smoothing": 0})
        engine.inputs["a"]["wall"] = 20
        engine.tick(0)
        manager = SimpleNamespace(engine=engine, async_command=AsyncMock())
        climate = climate_module.ZoneClimate(manager, "a")
        climate.hass = self.hass
        self.assertEqual(climate.native_current_temperature, 20)
        self.assertEqual(climate.hvac_action, "heating")
        self.assertEqual(climate.target_temperature_step, 0.5)
        info = climate.device_info
        self.assertEqual(
            info.identifiers if hasattr(info, "identifiers") else info["identifiers"],
            {("heatzone_pilot", "a")},
        )
        sensor = sensor_module.ZoneSensor(manager, "a", "temperature")
        self.assertEqual(sensor.native_value, 20)
        self.assertEqual(sensor.state_class, "measurement")

    async def test_actor_power_is_read_from_assigned_shelly_device(self):
        self.hass.states.async_set(
            "climate.wall", "heat", {"current_temperature": 23, "temperature": 22, "temperature_unit": "°C"}
        )
        self.hass.states.async_set("switch.actor", "on")
        self.hass.states.async_set(
            "sensor.actor_power", "0.004", {"unit_of_measurement": "kW", "device_class": "power"}
        )
        config = engine_module.ZoneConfig.parse(
            {"id": "a", "name": "A", "thermostat": "climate.wall", "actuator": "switch.actor"},
            simulation=False,
        )
        actor = SimpleNamespace(device_id="device-a")
        power = SimpleNamespace(domain="sensor", device_id="device-a", entity_id="sensor.actor_power")
        registry = SimpleNamespace(
            async_get=lambda eid: actor if eid == "switch.actor" else None,
            entities={"sensor.actor_power": power},
        )
        with patch.object(adapter_module.er, "async_get", return_value=registry):
            result = adapter_module.ShellyEntityAdapter(self.hass).read(config)
        self.assertEqual(result["power"], 4)
        self.assertEqual(result["wall"], 23)
        self.assertEqual(result["target"], 22)

    async def test_websocket_requires_admin_before_read_or_write(self):
        handler = inspect.unwrap(ws_module.async_request)
        connection = Mock()
        connection.user = SimpleNamespace(is_admin=False)
        manager = SimpleNamespace(async_command=AsyncMock())
        self.hass.data["heatzone_pilot"] = {"manager": manager}
        with self.assertRaises(Unauthorized):
            await handler(self.hass, connection, {"id": 1, "action": "get", "payload": {}})
        manager.async_command.assert_not_awaited()

    async def test_stale_gui_command_does_not_overwrite_newer_settings(self):
        entry = SimpleNamespace(data={"mode": "simulation"}, entry_id="hzp-stale")
        manager = manager_module.HeatZoneManager(self.hass, entry)
        manager.engine.put_zone({"id": "a", "name": "A"})
        old_revision = manager.engine.revision
        manager.engine.put_zone({"id": "a", "name": "New name"})
        before = manager.engine.export()
        with self.assertRaisesRegex(engine_module.ValidationError, "configuration_changed_reload"):
            await manager.async_command("target", {"zone_id": "a", "value": 24}, old_revision)
        self.assertEqual(manager.engine.export(), before)

    async def test_unloaded_manager_rejects_commands_and_ticks(self):
        entry = SimpleNamespace(data={"mode": "simulation"}, entry_id="hzp-stopped")
        manager = manager_module.HeatZoneManager(self.hass, entry)
        manager.engine.put_zone({"id": "a", "name": "A"})
        await manager.async_stop()
        before = manager.engine.snapshot()
        with self.assertRaisesRegex(engine_module.ValidationError, "integration_unloaded"):
            await manager.async_command("target", {"zone_id": "a", "value": 24}, manager.engine.revision)
        await manager.async_tick()
        self.assertEqual(manager.engine.snapshot(), before)

    async def test_temperature_survives_power_units_and_unavailable_power(self):
        config = engine_module.ZoneConfig.parse(
            {"id": "a", "name": "A", "thermostat": "climate.wall", "actuator": "switch.actor"},
            simulation=False,
        )
        actor = SimpleNamespace(device_id="device-a")
        power = SimpleNamespace(domain="sensor", device_id="device-a", entity_id="sensor.actor_power")
        registry = SimpleNamespace(
            async_get=lambda eid: actor if eid == "switch.actor" else None,
            entities={"sensor.actor_power": power},
        )
        for temp_unit, current, target in (("°C", 23, 22), ("°F", 73.4, 71.6)):
            for power_unit, measured, expected in (
                ("W", "4", 4),
                ("kW", "0.004", 4),
                ("W", "unavailable", None),
                ("VA", "4", None),
            ):
                with self.subTest(temperature=temp_unit, power=power_unit, value=measured):
                    self.hass.states.async_set(
                        "climate.wall",
                        "heat",
                        {
                            "current_temperature": current,
                            "temperature": target,
                            "temperature_unit": temp_unit,
                        },
                    )
                    self.hass.states.async_set("switch.actor", "on")
                    self.hass.states.async_set(
                        "sensor.actor_power",
                        measured,
                        {"unit_of_measurement": power_unit, "device_class": "power"},
                    )
                    with patch.object(adapter_module.er, "async_get", return_value=registry):
                        result = adapter_module.ShellyEntityAdapter(self.hass).read(config)
                    self.assertAlmostEqual(result["wall"], 23)
                    self.assertAlmostEqual(result["target"], 22)
                    self.assertEqual(result["power"], expected)

    async def test_websocket_returns_validation_error(self):
        handler = inspect.unwrap(ws_module.async_request)
        connection = Mock()
        connection.user = SimpleNamespace(is_admin=True)
        manager = SimpleNamespace(async_command=AsyncMock(side_effect=engine_module.ValidationError("bad")))
        self.hass.data["heatzone_pilot"] = {"manager": manager}
        await handler(self.hass, connection, {"id": 1, "action": "save_zone", "payload": {}, "revision": 0})
        connection.send_error.assert_called_once_with(1, "invalid_request", "bad")

    async def test_monitor_rejects_target_and_global_summer_commands(self):
        entry = SimpleNamespace(data={"mode": "monitor"}, entry_id="hzp-test")
        manager = manager_module.HeatZoneManager(self.hass, entry)
        manager.engine.put_zone(
            {"id": "a", "name": "A", "thermostat": "climate.wall", "actuator": "switch.actor"}
        )
        for action, payload in (("target", {"zone_id": "a", "value": 22}), ("summer", {"value": True})):
            with self.subTest(action=action), self.assertRaises(engine_module.ValidationError):
                await manager.async_command(action, payload, manager.engine.revision)

    async def test_simulation_notifications_never_call_real_notifiers(self):
        entry = SimpleNamespace(data={"mode": "simulation"}, entry_id="hzp-sim")
        manager = manager_module.HeatZoneManager(self.hass, entry)
        manager.engine.outbox.append({"zone_id": "a", "issue": "no_temperature", "rule": "Fault"})
        with patch.object(manager_module.persistent_notification, "async_create") as notify:
            await manager._flush_notifications()
            notify.assert_not_called()
        self.assertEqual(manager.engine.outbox, [])

    async def test_real_ha_store_roundtrip_does_not_restore_an_open_output(self):
        entry = SimpleNamespace(data={"mode": "simulation"}, entry_id="hzp-store")
        manager = manager_module.HeatZoneManager(self.hass, entry)
        manager.engine.put_zone({"id": "a", "name": "A", "smoothing": 0})
        manager.engine.inputs["a"]["wall"] = 19
        await manager.async_start()
        self.assertTrue(manager.engine.controllers["a"].state.opened)
        await manager.async_stop()
        restored = manager_module.HeatZoneManager(self.hass, entry)
        await restored.async_load()
        self.assertEqual(restored.engine.zones["a"].name, "A")
        self.assertFalse(restored.engine.controllers["a"].state.opened)
        self.assertIsNone(restored.engine.controllers["a"].state.lease_deadline)
        await restored.async_stop()

    async def test_stop_drains_inflight_work_before_cancelling_notifications(self):
        entry = SimpleNamespace(data={"mode": "simulation"}, entry_id="hzp-stop-race")
        manager = manager_module.HeatZoneManager(self.hass, entry)
        entered, resume, delivery_cancelled = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def delayed_delivery():
            try:
                await asyncio.Event().wait()
            finally:
                delivery_cancelled.set()

        async def inflight_work():
            async with manager.lock:
                entered.set()
                await resume.wait()
                task = asyncio.create_task(delayed_delivery())
                manager._notification_tasks.add(task)
                task.add_done_callback(manager._notification_tasks.discard)
                await asyncio.sleep(0)

        work = asyncio.create_task(inflight_work())
        await entered.wait()
        stop = asyncio.create_task(manager.async_stop())
        await asyncio.sleep(0)
        self.assertTrue(manager._stopped)
        self.assertFalse(stop.done())
        resume.set()
        await asyncio.wait_for(asyncio.gather(work, stop), 2)
        self.assertTrue(delivery_cancelled.is_set())
        self.assertFalse(manager._notification_tasks)
        with self.assertRaisesRegex(ValueError, "integration_unloaded"):
            await manager.async_command("summer", {"value": True}, manager.engine.revision)

    async def test_real_ha_store_keeps_custom_target_range_after_restart(self):
        entry = SimpleNamespace(data={"mode": "simulation"}, entry_id="hzp-range-store")
        manager = manager_module.HeatZoneManager(self.hass, entry)
        manager.engine.put_zone({"id": "a", "name": "A", "min_target": 25, "max_target": 30})
        manager.engine.set_enabled("a", False)
        await manager.async_start()
        await manager.async_stop()
        restored = manager_module.HeatZoneManager(self.hass, entry)
        await restored.async_load()
        await restored.async_start()
        self.assertEqual(restored.engine.controllers["a"].state.target, 25)
        self.assertFalse(restored.engine.controllers["a"].state.enabled)
        self.assertFalse(restored.engine.controllers["a"].state.opened)
        self.assertIsNone(restored.engine.controllers["a"].state.lease_deadline)
        await restored.async_stop()

    async def test_control_mode_starts_empty_without_touching_a_device(self):
        entry = SimpleNamespace(data={"mode": "control"}, entry_id="hzp-empty-control")
        manager = manager_module.HeatZoneManager(self.hass, entry)
        with patch.object(transport_module.NativeShellyTransport, "call", new=AsyncMock()) as rpc:
            await manager.async_start()
            self.assertEqual(manager.engine.snapshot()["zones"], [])
            self.assertEqual(manager.engine.snapshot()["mode"], "control")
            rpc.assert_not_awaited()
            await manager.async_stop()

    async def test_native_transport_reuses_loaded_shelly_device_connection(self):
        self.hass.states.async_set("switch.actor", "off")
        device = SimpleNamespace(call_rpc=AsyncMock(return_value={"was_on": False}))
        entry = SimpleNamespace(
            domain="shelly",
            state=ConfigEntryState.LOADED,
            runtime_data=SimpleNamespace(rpc=SimpleNamespace(device=device, last_update_success=True)),
        )
        entity = SimpleNamespace(
            platform="shelly", config_entry_id="shelly-entry", unique_id="mac-switch:0-output"
        )
        registry = SimpleNamespace(async_get=lambda _: entity)
        transport = transport_module.NativeShellyTransport(self.hass, enabled=True)
        params = {"id": 0, "on": True, "toggle_after": 86400}
        with (
            patch.object(transport_module.er, "async_get", return_value=registry),
            patch.object(self.hass.config_entries, "async_get_entry", return_value=entry),
        ):
            await transport.call("switch.actor", "Switch.Set", params)
        device.call_rpc.assert_awaited_once_with("Switch.Set", params)

    async def test_native_transport_blocks_writes_and_unrelated_rpc_before_device_lookup(self):
        for enabled, method in ((False, "Switch.Set"), (True, "Shelly.Reboot"), (True, "HTTP.GET")):
            transport = transport_module.NativeShellyTransport(self.hass, enabled=enabled)
            with patch.object(transport_module.er, "async_get") as registry:
                with self.assertRaises(transport_module.DeviceError):
                    await transport.call("switch.actor", method, {})
                registry.assert_not_called()

    async def test_native_transport_restricts_kvs_to_owned_keys_and_read_only_legacy(self):
        transport = transport_module.NativeShellyTransport(self.hass, enabled=True)
        for method, params in (
            ("KVS.Set", {"key": transport_module.LEGACY_OFFSET_BASE_KEY, "value": 0}),
            ("KVS.Get", {"key": "unrelated"}),
            ("KVS.List", {"match": "*"}),
            ("KVS.Set", {"key": "unrelated", "value": 0}),
        ):
            with self.subTest(method=method, params=params):
                with patch.object(transport_module.er, "async_get") as registry:
                    with self.assertRaises(transport_module.DeviceError):
                        await transport.call("climate.wall", method, params)
                    registry.assert_not_called()

        self.hass.states.async_set("climate.wall", "heat")
        device = SimpleNamespace(call_rpc=AsyncMock(return_value={"value": {"schema": 1, "baseline": 0}}))
        entry = SimpleNamespace(
            domain="shelly",
            state=ConfigEntryState.LOADED,
            runtime_data=SimpleNamespace(rpc=SimpleNamespace(device=device)),
        )
        entity = SimpleNamespace(platform="shelly", config_entry_id="shelly-entry")
        with (
            patch.object(
                transport_module.er, "async_get", return_value=SimpleNamespace(async_get=lambda _: entity)
            ),
            patch.object(self.hass.config_entries, "async_get_entry", return_value=entry),
        ):
            for key in (transport_module.OFFSET_BASE_KEY, transport_module.LEGACY_OFFSET_BASE_KEY):
                await transport.call("climate.wall", "KVS.List", {"match": key})
                await transport.call("climate.wall", "KVS.Get", {"key": key})
            await transport.call(
                "climate.wall",
                "KVS.Set",
                {"key": transport_module.OFFSET_BASE_KEY, "value": {"schema": 1, "baseline": 0}},
            )
        self.assertEqual(device.call_rpc.await_count, 5)

    async def test_native_transport_rejects_unavailable_entities(self):
        device = SimpleNamespace(call_rpc=AsyncMock())
        entry = SimpleNamespace(
            domain="shelly",
            state=ConfigEntryState.LOADED,
            runtime_data=SimpleNamespace(rpc=SimpleNamespace(device=device)),
        )
        entity = SimpleNamespace(platform="shelly", config_entry_id="shelly-entry")
        registry = SimpleNamespace(async_get=lambda _: entity)
        self.hass.states.async_set("switch.actor", "unavailable")
        with (
            patch.object(transport_module.er, "async_get", return_value=registry),
            patch.object(self.hass.config_entries, "async_get_entry", return_value=entry),
        ):
            with self.assertRaises(transport_module.DeviceError):
                await transport_module.NativeShellyTransport(self.hass, enabled=True).call(
                    "switch.actor", "Switch.Set", {"id": 0, "on": True}
                )
        device.call_rpc.assert_not_awaited()

    async def test_control_manager_uses_same_runner_for_native_commands(self):
        sys.path.insert(0, str(ROOT / "tests"))
        from device_emulator import CheckedTransport, DeviceEmulator

        entry = SimpleNamespace(data={"mode": "control"}, entry_id="hzp-active-fake")
        manager = manager_module.HeatZoneManager(self.hass, entry)
        manager.engine.put_zone(
            {"id": "a", "name": "A", "thermostat": "climate.wall", "actuator": "switch.actor", "smoothing": 0}
        )
        fake = DeviceEmulator()
        manager.adapter.read = fake.read
        manager.adapter.catalog = lambda: {
            "thermostats": [],
            "actuators": [],
            "sensors": [],
            "notify_targets": [],
        }
        manager.runner.protocol.transport = CheckedTransport(fake, transport_module.DeviceError)
        manager.runner.actuator = manager.runner.protocol
        await manager.async_start()
        self.assertTrue(fake.relay)
        await manager.async_command("target", {"zone_id": "a", "value": 23}, manager.engine.revision)
        self.assertEqual(manager.engine.controllers["a"].state.target, 23)
        await manager.async_command("summer", {"value": True}, manager.engine.revision)
        self.assertFalse(fake.relay)
        self.assertIsNone(fake.deadline)
        await manager.async_stop()


if __name__ == "__main__":
    unittest.main()
