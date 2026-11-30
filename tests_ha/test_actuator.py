"""Model-independent actuator routing against real HA state/services, no devices."""

import asyncio
import importlib
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import ConfigEntries, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.util.unit_system import METRIC_SYSTEM
from test_contract import adapter_module, engine_module, manager_module, transport_module

actors = importlib.import_module("custom_components.heatzone_pilot.actuator")
hardware = importlib.import_module("custom_components.heatzone_pilot.hardware")


class ActuatorTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.hass = HomeAssistant(self.temp.name)
        self.hass.config_entries = ConfigEntries(self.hass, {})
        self.hass.config.units = METRIC_SYSTEM
        self.registry = SimpleNamespace(async_get=lambda _: None, entities={})
        self.config = engine_module.ZoneConfig.parse(
            {
                "id": "a",
                "name": "A",
                "thermostat": "climate.wall",
                "actuator": "switch.actor",
                "smoothing": 0,
            },
            simulation=False,
        )

    async def asyncTearDown(self):
        await self.hass.async_stop(force=True)
        self.temp.cleanup()

    def switch_services(self, calls, *, feedback=True, delay=0):
        async def service(call):
            calls.append(call.service)
            if feedback:

                async def update():
                    if delay:
                        await asyncio.sleep(delay)
                    self.hass.states.async_set("switch.actor", "on" if call.service == "turn_on" else "off")

                if delay:
                    self.hass.async_create_task(update())
                else:
                    await update()

        for name in ("turn_on", "turn_off"):
            self.hass.services.async_register("switch", name, service)

    async def test_generic_switch_confirms_nc_and_no_without_a_device_lease(self):
        calls = []
        self.switch_services(calls, delay=0.02)
        router = actors.ActuatorRouter(self.hass, None, enabled=True, confirm_timeout=0.3)
        with patch.object(actors.er, "async_get", return_value=self.registry):
            for polarity in ("NC", "NO"):
                config = engine_module.ZoneConfig.parse(
                    {**self.config.to_dict(), "polarity": polarity}, simulation=False
                )
                self.hass.states.async_set("switch.actor", "off" if polarity == "NC" else "on")
                await router.prepare(config)
                opened = await router.set_valve(config, True)
                self.assertTrue(opened.opened)
                self.assertIsNone(opened.remaining)
                self.assertFalse(opened.local_timeout)
                self.assertFalse((await router.set_valve(config, False)).opened)
        self.assertEqual(calls, ["turn_on", "turn_off", "turn_off", "turn_on"])

    async def test_service_ack_without_state_feedback_does_not_confirm_opening(self):
        self.switch_services([], feedback=False)
        self.hass.states.async_set("switch.actor", "off")
        router = actors.ActuatorRouter(self.hass, None, enabled=True, confirm_timeout=0.02)
        with patch.object(actors.er, "async_get", return_value=self.registry):
            with self.assertRaisesRegex(hardware.DeviceError, "output_not_confirmed"):
                await router.set_valve(self.config, True)

    async def test_passive_router_never_calls_a_service(self):
        calls = []
        self.switch_services(calls)
        router = actors.ActuatorRouter(self.hass, None)
        with self.assertRaisesRegex(hardware.DeviceError, "hardware_writes_locked"):
            await router.set_valve(self.config, True)
        self.assertEqual(calls, [])

    async def test_missing_switch_is_unavailable(self):
        router = actors.ActuatorRouter(self.hass, None, enabled=True)
        with patch.object(actors.er, "async_get", return_value=self.registry):
            with self.assertRaisesRegex(hardware.DeviceError, "actuator_unavailable"):
                await router.actor_status(self.config)

    async def test_catalog_includes_gen4_and_other_integrations_but_not_config_switches(self):
        def entity(eid, platform, **extra):
            return SimpleNamespace(
                entity_id=eid,
                domain="switch",
                platform=platform,
                disabled_by=None,
                entity_category=None,
                device_id=None,
                name=eid,
                original_name=eid,
                unique_id="",
                config_entry_id=None,
                **extra,
            )

        gen4 = entity("switch.gen4", "shelly")
        gen4.unique_id, gen4.config_entry_id = "mac-switch:0-output", "shelly4"
        config = entity("switch.child_lock", "zha")
        config.entity_category = "config"
        entries = [gen4, entity("switch.zigbee", "zha"), entity("switch.summer", "heatzone_pilot"), config]
        registry = SimpleNamespace(
            entities={e.entity_id: e for e in entries},
            async_get=lambda eid: next((e for e in entries if e.entity_id == eid), None),
        )
        for e in entries:
            self.hass.states.async_set(e.entity_id, "off")
        self.hass.states.async_set("switch.unregistered", "off")
        entry = SimpleNamespace(
            domain="shelly", runtime_data=SimpleNamespace(rpc=SimpleNamespace(device=object()))
        )
        with (
            patch.object(adapter_module.er, "async_get", return_value=registry),
            patch.object(adapter_module.dr, "async_get"),
            patch.object(self.hass.config_entries, "async_get_entry", return_value=entry),
        ):
            catalog = adapter_module.ShellyEntityAdapter(self.hass).catalog()["actuators"]
        self.assertEqual(
            {e["entity_id"] for e in catalog}, {"switch.gen4", "switch.zigbee", "switch.unregistered"}
        )
        self.assertTrue(next(e for e in catalog if e["entity_id"] == "switch.gen4")["local_timeout"])
        self.assertFalse(next(e for e in catalog if e["entity_id"] == "switch.zigbee")["local_timeout"])

    async def test_shelly_rpc_uses_the_assigned_channel_and_preserves_timer(self):
        self.hass.states.async_set("switch.actor", "off")
        current = {"initial_state": "off", "in_mode": "detached", "auto_on": False, "auto_off": False}

        async def rpc(method, params):
            if method == "Switch.GetConfig":
                self.assertEqual(params["id"], 1)
                return current
            if method == "Switch.SetConfig":
                self.assertEqual(params["id"], 1)
                self.assertTrue(params["config"]["auto_off"])
                self.assertFalse(params["config"]["auto_on"])
                self.assertEqual(params["config"]["auto_off_delay"], 86400)
                current.update(params["config"])
                return {"restart_required": False}
            if method == "Switch.Set":
                self.assertEqual(params, {"id": 1, "on": True, "toggle_after": 86400})
                return {}
            if method == "Shelly.GetStatus":
                return {
                    "sys": {"unixtime": 1000},
                    "switch:0": {"output": False},
                    "switch:1": {"output": True, "timer_duration": 86400, "timer_started_at": 1000},
                }
            raise AssertionError(method)

        device = SimpleNamespace(call_rpc=AsyncMock(side_effect=rpc))
        entry = SimpleNamespace(
            domain="shelly",
            state=ConfigEntryState.LOADED,
            runtime_data=SimpleNamespace(rpc=SimpleNamespace(device=device)),
        )
        entity = SimpleNamespace(
            platform="shelly",
            config_entry_id="entry",
            unique_id="mac-switch:1-output",
            disabled_by=None,
            entity_category=None,
        )
        registry = SimpleNamespace(async_get=lambda _: entity)
        protocol = hardware.ShellyProtocol(transport_module.NativeShellyTransport(self.hass, enabled=True))
        router = actors.ActuatorRouter(self.hass, protocol, enabled=True)
        with (
            patch.object(actors.er, "async_get", return_value=registry),
            patch.object(self.hass.config_entries, "async_get_entry", return_value=entry),
        ):
            self.assertTrue(router.capabilities(self.config)["local_timeout"])
            await router.prepare(self.config)
            reading = await router.set_valve(self.config, True)
            self.assertTrue(reading.local_timeout)
            self.assertEqual(reading.remaining, 86400)
            with self.assertRaisesRegex(hardware.DeviceError, "unsupported_shelly_binding"):
                await protocol.transport.call("switch.actor", "Switch.Set", {"id": 0, "on": True})

    async def test_generic_manager_does_not_renew_or_invent_an_expired_local_timer(self):
        calls = []
        self.switch_services(calls)
        self.hass.states.async_set("switch.actor", "off")
        manager = manager_module.HeatZoneManager(
            self.hass, SimpleNamespace(data={"mode": "control"}, entry_id="generic")
        )
        manager.engine.put_zone(self.config.to_dict())
        values = {
            "wall": 19,
            "target": 21,
            "wall_online": True,
            "actuator_online": True,
            "references": {},
            "ages": {},
        }
        manager.adapter.read = lambda _: dict(values)
        manager.runner.protocol.wall = AsyncMock(side_effect=hardware.DeviceError("metadata_unavailable"))
        with patch.object(actors.er, "async_get", return_value=self.registry):
            await manager.runner.cycle(0)
            await manager.runner.cycle(300)
            self.assertEqual(calls, ["turn_on"])
            self.assertIsNone(manager.engine.controllers["a"].state.lease_deadline)
            values["wall"] = None
            await manager.runner.cycle(90000)
            self.assertTrue(manager.engine.controllers["a"].state.opened)
            self.assertNotEqual(manager.engine.controllers["a"].state.reason, "lease_expired")
            manager.engine.set_enabled("a", False)
            await manager.runner.cycle(90001)
            self.assertFalse(manager.engine.controllers["a"].state.opened)
        await manager.async_stop()

    async def test_delayed_native_feedback_recovers_a_generic_command_timeout(self):
        self.switch_services([], feedback=False)
        self.hass.states.async_set("switch.actor", "off")
        manager = manager_module.HeatZoneManager(
            self.hass, SimpleNamespace(data={"mode": "control"}, entry_id="late-generic")
        )
        manager.engine.put_zone(self.config.to_dict())
        manager.adapter.read = lambda _: {
            "wall": 19,
            "target": 21,
            "wall_online": True,
            "actuator_online": True,
            "references": {},
            "ages": {},
        }
        manager.runner.protocol.wall = AsyncMock(side_effect=hardware.DeviceError("metadata_unavailable"))
        manager.runner.actuator.confirm_timeout = 0.01
        with patch.object(actors.er, "async_get", return_value=self.registry):
            await manager.runner.cycle(0)
            self.assertEqual(manager.engine.executions["a"]["status"], "error")
            self.assertFalse(manager.engine.controllers["a"].state.opened)
            self.hass.states.async_set("switch.actor", "on")
            await manager.runner.cycle(1)
            self.assertTrue(manager.engine.controllers["a"].state.opened)
            self.assertNotEqual(manager.engine.executions["a"]["status"], "error")
            self.assertNotIn("a", manager.runner.faults)
        await manager.async_stop()
