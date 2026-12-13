"""Generic room sources use HA APIs and never ST1820 calibration RPC."""

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import test_contract as contract

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from device_emulator import CheckedTransport, DeviceEmulator

core = contract.engine_module
hardware = contract.importlib.import_module("custom_components.heatzone_pilot.hardware")
ActiveRunner = contract.importlib.import_module("custom_components.heatzone_pilot.active").ActiveRunner
binary = contract.importlib.import_module("custom_components.heatzone_pilot.binary_sensor")


class GenericSourceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await contract.HaContractTests.asyncSetUp(self)
        self.registry = SimpleNamespace(async_get=lambda _: None, entities={})
        self.registry_patch = patch.object(
            contract.adapter_module.er, "async_get", return_value=self.registry
        )
        self.registry_patch.start()
        self.adapter = contract.adapter_module.ShellyEntityAdapter(self.hass)
        self.hass.states.async_set("switch.actor", "off")

    async def asyncTearDown(self):
        self.registry_patch.stop()
        await contract.HaContractTests.asyncTearDown(self)

    def config(self, **values):
        return core.ZoneConfig.parse(
            {
                "id": "a",
                "name": "A",
                "source_kind": "sensor",
                "temperature_sensor": "sensor.temperature",
                "actuator": "switch.actor",
                "smoothing": 0,
                **values,
            },
            simulation=False,
        )

    async def test_contact_and_linked_batteries(self):
        self.readings()
        self.hass.states.async_set("binary_sensor.window", "on", {"device_class": "window"})
        self.hass.states.async_set("binary_sensor.second", "unavailable", {"device_class": "opening"})
        self.hass.states.async_set(
            "sensor.cell", "19", {"device_class": "battery", "unit_of_measurement": "%"}
        )

        def entry(eid):
            return SimpleNamespace(
                entity_id=eid,
                domain=eid.split(".")[0],
                device_id="contact",
                disabled_by=None,
                platform="test",
                name=None,
                original_name=None,
            )

        self.registry.entities = {
            eid: entry(eid) for eid in ["binary_sensor.window", "binary_sensor.second", "sensor.cell"]
        }
        self.registry.async_get = self.registry.entities.get
        c = self.config(contacts=["binary_sensor.window", "binary_sensor.second"])
        result = self.adapter.read(c)
        self.assertTrue(result["contact_open"])
        self.assertTrue(result["batteries"][0]["low"])
        self.hass.states.async_set("binary_sensor.window", "off", {"device_class": "window"})
        self.assertIsNone(self.adapter.read(c)["contact_open"])
        self.hass.states.async_set("binary_sensor.second", "off", {"device_class": "opening"})
        self.assertFalse(self.adapter.read(c)["contact_open"])
        self.assertEqual(len(self.adapter.catalog()["contacts"]), 2)

    def readings(self):
        self.hass.states.async_set(
            "sensor.temperature", "66.2", {"unit_of_measurement": "°F", "device_class": "temperature"}
        )
        self.hass.states.async_set(
            "sensor.humidity", "51", {"unit_of_measurement": "%", "device_class": "humidity"}
        )

    def runner(self, config):
        engine = core.Engine(simulation=False, control=True)
        engine.put_zone(config.to_dict())
        device = DeviceEmulator()
        runner = ActiveRunner(
            engine, self.adapter, CheckedTransport(device, hardware.DeviceError), AsyncMock()
        )
        return engine, device, runner

    async def test_sensor_without_thermostat_reads_temperature_humidity_and_report_identity(self):
        self.readings()
        cfg = self.config(humidity_sensor="sensor.humidity")
        a, b = self.adapter.read(cfg), self.adapter.read(cfg)
        self.assertAlmostEqual(a["wall"], 19)
        self.assertEqual(a["humidity"], 51)
        self.assertIsNone(a["target"])
        self.assertEqual(a["sample_id"], b["sample_id"])
        self.assertLess(a["sample_age"], 2)
        self.assertEqual(cfg.thermostat, "")

    async def test_sleeping_battery_sensor_uses_adjustable_report_age(self):
        self.readings()
        cfg = self.config()
        now = datetime.now(timezone.utc)
        with patch.object(contract.adapter_module, "datetime") as clock:
            clock.now.return_value = now + timedelta(hours=2)
            self.assertTrue(self.adapter.read(cfg)["wall_online"])
            clock.now.return_value = now + timedelta(hours=4)
            data = self.adapter.read(cfg)
            self.assertFalse(data["wall_online"])
            self.assertIsNone(data["wall"])

    async def test_kelvin_and_missing_humidity_are_valid_basic_sources(self):
        self.hass.states.async_set("sensor.temperature", "292.15", {"unit_of_measurement": "K"})
        data = self.adapter.read(self.config())
        self.assertAlmostEqual(data["wall"], 19)
        self.assertIsNone(data["humidity"])

    async def test_catalog_accepts_generic_climate_but_excludes_own_feedback(self):
        self.readings()
        self.hass.states.async_set(
            "climate.other", "heat", {"current_temperature": 19, "temperature": 21, "supported_features": 1}
        )
        self.hass.states.async_set("sensor.own", "20", {"unit_of_measurement": "°C"})
        entries = {}
        for entity_id, platform in [("climate.other", "other"), ("sensor.own", "heatzone_pilot")]:
            entries[entity_id] = SimpleNamespace(
                entity_id=entity_id,
                domain=entity_id.split(".")[0],
                platform=platform,
                disabled_by=None,
                device_id=None,
                name=None,
                original_name=entity_id,
            )
        self.registry.entities = entries
        self.registry.async_get = lambda entity_id: entries.get(entity_id)
        catalog = self.adapter.catalog()
        self.assertIn("climate.other", {x["entity_id"] for x in catalog["thermostats"]})
        self.assertNotIn("sensor.own", {x["entity_id"] for x in catalog["sensors"]})
        self.assertIn("sensor.humidity", {x["entity_id"] for x in catalog["humidity_sensors"]})
        self.adapter.validate(
            self.config(source_kind="climate", thermostat="climate.other", sync_target=True)
        )
        with self.assertRaises(core.ValidationError):
            self.adapter.validate(self.config(source_kind="st1820", thermostat="climate.other"))

    async def test_sensor_control_never_calls_wall_rpc_or_creates_calibration(self):
        self.readings()
        engine, device, runner = self.runner(self.config())
        engine.set_target("a", 23)
        await runner.cycle(0)
        self.assertTrue(device.relay)
        self.assertEqual(engine.controllers["a"].state.target, 23)
        self.assertEqual(engine.sync["a"].status, "local")
        self.assertEqual(engine.calibrations, {})
        self.assertTrue(all(call[0] == "switch.actor" for call in device.calls))

    async def test_generic_climate_local_target_does_not_write_to_thermostat(self):
        self.hass.states.async_set(
            "climate.other", "heat", {"current_temperature": 19, "temperature": 21, "supported_features": 1}
        )
        engine, device, runner = self.runner(
            self.config(source_kind="climate", thermostat="climate.other", sync_target=False)
        )
        engine.set_target("a", 23)
        await runner.cycle(0)
        self.assertEqual(engine.controllers["a"].state.target, 23)
        self.assertEqual(self.hass.states.get("climate.other").attributes["temperature"], 21)
        self.assertTrue(all(call[0] == "switch.actor" for call in device.calls))

    async def test_generic_climate_sync_uses_ha_service_in_device_units_and_feedback(self):
        attributes = {
            "current_temperature": 66.2,
            "temperature": 69.8,
            "temperature_unit": "°F",
            "min_temp": 41,
            "max_temp": 86,
            "supported_features": 1,
        }
        self.hass.states.async_set("climate.other", "heat", attributes)
        calls = []

        async def handler(call):
            calls.append(dict(call.data))
            self.hass.states.async_set(
                "climate.other", "heat", {**attributes, "temperature": call.data["temperature"]}
            )

        self.hass.services.async_register("climate", "set_temperature", handler)
        engine, device, runner = self.runner(
            self.config(source_kind="climate", thermostat="climate.other", sync_target=True)
        )
        await runner.cycle(0)
        self.assertAlmostEqual(engine.controllers["a"].state.target, 21)
        engine.set_target("a", 22)
        await runner.target("a")
        self.assertAlmostEqual(calls[0]["temperature"], 71.6)
        await runner.cycle(1)
        self.assertAlmostEqual(engine.controllers["a"].state.target, 22)
        self.assertEqual(engine.sync["a"].status, "synchronized")
        self.assertTrue(all(call[0] == "switch.actor" for call in device.calls))

    async def test_generic_target_respects_capability_and_device_range(self):
        self.hass.states.async_set(
            "climate.other",
            "heat",
            {
                "temperature": 20,
                "current_temperature": 19,
                "min_temp": 10,
                "max_temp": 25,
                "supported_features": 1,
            },
        )
        cfg = self.config(source_kind="climate", thermostat="climate.other")
        with self.assertRaises(core.ValidationError):
            await self.adapter.set_target(cfg, 28)
        self.hass.states.async_set("climate.other", "unavailable")
        with self.assertRaises(core.ValidationError):
            self.adapter.get_target(cfg)

    async def test_native_airing_sensor_is_unknown_without_evidence_and_never_a_physical_contact(self):
        e = core.Engine(simulation=True)
        e.put_zone({"id": "a", "name": "A", "ventilation": {"enabled": True, "confirm_seconds": 0}})
        entity = binary.ZoneBinarySensor(SimpleNamespace(engine=e), "a", "ventilation")
        self.assertIsNone(entity.is_on)
        e.inputs["a"].update(wall=21, humidity=55, sample_id=0)
        e.tick(0)
        e.inputs["a"].update(wall=20, humidity=45, sample_id=300)
        e.tick(300)
        self.assertTrue(entity.is_on)
        self.assertEqual(entity.extra_state_attributes["derived_from"], "temperature_humidity_inference")
        e.inputs["a"]["wall_online"] = False
        e.tick(301)
        self.assertIsNone(entity.is_on)

    async def test_legacy_zone_defaults_preserve_specialized_st1820_behavior(self):
        cfg = core.ZoneConfig.parse(
            {"id": "a", "name": "A", "thermostat": "climate.wall", "actuator": "switch.actor"},
            simulation=False,
        )
        self.assertEqual(cfg.source_kind, "st1820")
        self.assertTrue(cfg.target_linked)
        self.assertFalse(cfg.ventilation["enabled"])
        self.assertFalse(cfg.ventilation["auto_pause"])
