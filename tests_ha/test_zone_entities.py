"""New native entities share regulation values, lifecycle and durable totals."""

import importlib
import unittest
from types import SimpleNamespace

import test_contract as contract

binary = importlib.import_module("custom_components.heatzone_pilot.binary_sensor")


class ZoneEntityTests(unittest.TestCase):
    def make(self, **config):
        engine = contract.engine_module.Engine(simulation=True)
        engine.put_zone({"id": "a", "name": "A", **config})
        engine.inputs["a"]["wall"] = 19
        engine.tick(0)
        return engine, SimpleNamespace(engine=engine)

    def test_numeric_entities_use_filtered_temperature_and_delta_semantics(self):
        engine, manager = self.make(smoothing=600)
        engine.inputs["a"]["wall"] = 23
        engine.tick(30)
        state = engine.controllers["a"].state
        filtered = contract.sensor_module.ZoneSensor(manager, "a", "filtered")
        deviation = contract.sensor_module.ZoneSensor(manager, "a", "deviation")
        self.assertEqual(filtered.native_value, state.filtered)
        self.assertNotEqual(filtered.native_value, state.temperature.value)
        self.assertEqual(deviation.native_value, round(21 - state.filtered, 3))
        self.assertEqual(deviation.device_class, "temperature_delta")
        self.assertEqual(filtered.state_class, "measurement")

    def test_switching_lock_follows_actual_dwell_time(self):
        engine, manager = self.make(smoothing=0, min_on=3600)
        engine.inputs["a"]["wall"] = 25
        engine.tick(30)
        self.assertEqual(contract.sensor_module.ZoneSensor(manager, "a", "blocked").native_value, 3570)
        engine.summer = True
        engine.tick(31)
        self.assertEqual(contract.sensor_module.ZoneSensor(manager, "a", "blocked").native_value, 0)

    def test_problem_excludes_valid_reference_fallback_and_exposes_fault_causes(self):
        engine, manager = self.make(temperature_mode="references", references=["sensor.ref"])
        engine.inputs["a"]["references"]["sensor.ref"] = None
        engine.tick(1)
        problem = binary.ZoneBinarySensor(manager, "a", "problem")
        self.assertFalse(problem.is_on)
        self.assertEqual(problem.extra_state_attributes["issues"], [])
        engine.inputs["a"]["wall_online"] = False
        engine.tick(2)
        self.assertTrue(problem.is_on)
        self.assertIn("no_temperature", problem.extra_state_attributes["issues"])
        engine.inputs["a"]["wall_online"] = True
        engine.tick(3)
        self.assertFalse(problem.is_on)
        engine.executions["a"] = {"status": "error"}
        self.assertTrue(problem.is_on)
        self.assertEqual(problem.extra_state_attributes["issues"], ["actuator_unavailable"])

    def test_valve_binary_status_is_unknown_on_failed_or_missing_feedback(self):
        engine, manager = self.make()
        valve = binary.ZoneBinarySensor(manager, "a", "valve_open")
        self.assertTrue(valve.is_on)
        engine.inputs["a"]["actuator_online"] = False
        self.assertIsNone(valve.is_on)
        engine.inputs["a"]["actuator_online"] = True
        engine.executions["a"] = {"status": "error"}
        self.assertIsNone(valve.is_on)
        engine.executions["a"] = {"status": "confirmed"}
        engine.controllers["a"].state.opened = False
        self.assertFalse(valve.is_on)

    def test_real_totals_are_exposed_and_survive_engine_restore(self):
        engine = contract.engine_module.Engine(simulation=False, control=True)
        engine.put_zone({"id": "a", "name": "A", "thermostat": "climate.wall", "actuator": "switch.actor"})
        engine.observe_valve("a", False, 0)
        engine.observe_valve("a", True, 1)
        engine.observe_valve("a", True, 3601)
        engine.restore(engine.export())
        manager = SimpleNamespace(engine=engine)
        self.assertEqual(contract.sensor_module.ZoneSensor(manager, "a", "heating_hours").native_value, 1)
        self.assertEqual(contract.sensor_module.ZoneSensor(manager, "a", "cycles").native_value, 1)
