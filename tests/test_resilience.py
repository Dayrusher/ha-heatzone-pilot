"""Regression checks for configuration changes, outages and restart boundaries."""

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from domain_loader import load

core = load("core")
Engine = load("engine").Engine


class ConfigurationBoundaryTests(unittest.TestCase):
    def test_actuator_without_local_timer_never_invents_an_expiry(self):
        controller = core.Controller(core.ZoneConfig.parse({"id": "a", "name": "A"}, simulation=True))
        controller.evaluate(0, core.Reading(19), [], local_timeout=False)
        self.assertTrue(controller.state.opened)
        self.assertIsNone(controller.state.lease_deadline)
        controller.evaluate(100000, core.Reading(None), [], running=False, local_timeout=False)
        self.assertTrue(controller.state.opened)
        self.assertIsNone(controller.state.last_renewed)
        self.assertNotEqual(controller.state.reason, "lease_expired")

    def test_initial_target_obeys_custom_range_after_first_tick(self):
        engine = Engine(simulation=True)
        engine.put_zone({"id": "a", "name": "A", "min_target": 25, "max_target": 30})
        engine.tick(0)
        self.assertEqual(engine.controllers["a"].state.target, 25)
        self.assertEqual(engine.inputs["a"]["target"], 25)
        self.assertEqual(engine.sync["a"].target, 25)

    def test_reduced_range_is_not_undone_by_old_simulated_wall_target(self):
        engine = Engine(simulation=True)
        engine.put_zone({"id": "a", "name": "A"})
        engine.inputs["a"]["wall"] = 28
        engine.set_target("a", 23)
        engine.tick(0)
        engine.put_zone({"id": "a", "name": "A", "max_target": 20})
        engine.tick(30)
        self.assertEqual(engine.controllers["a"].state.target, 20)
        self.assertEqual(engine.inputs["a"]["target"], 20)

    def test_simulated_wall_rejects_out_of_range_setpoint_without_mutation(self):
        engine = Engine(simulation=True)
        engine.put_zone({"id": "a", "name": "A", "min_target": 18, "max_target": 24})
        before = copy.deepcopy(engine.inputs)
        for value in (17, 25, -10, 80):
            with self.subTest(value=value), self.assertRaises(core.ValidationError):
                engine.simulated_input("a", {"target": value, "wall": 19})
            self.assertEqual(engine.inputs, before)

    def test_restore_without_preferences_uses_zone_default_within_range(self):
        engine = Engine(simulation=True)
        engine.restore({"schema": 1, "zones": [{"id": "a", "name": "A", "min_target": 25}]})
        engine.tick(0)
        self.assertEqual(engine.controllers["a"].state.target, 25)

    def test_failed_restore_does_not_partially_replace_existing_configuration(self):
        engine = Engine(simulation=True)
        engine.put_zone({"id": "original", "name": "Original"})
        before = engine.export()
        with self.assertRaises(core.ValidationError):
            engine.restore(
                {
                    "schema": 1,
                    "zones": [{"id": "new", "name": "New"}],
                    "preferences": {"new": {"target": 90}},
                }
            )
        self.assertEqual(engine.export(), before)

    def test_invalid_storage_shape_is_reported_as_validation_error(self):
        for field, value in (("zones", None), ("preferences", []), ("preferences", {"a": []})):
            data = {"schema": 1, "zones": [{"id": "a", "name": "A"}], field: value}
            with self.subTest(field=field, value=value), self.assertRaises(core.ValidationError):
                Engine(simulation=True).restore(data)

    def test_valid_restore_replaces_old_zones_and_clears_runtime_outputs(self):
        engine = Engine(simulation=True)
        engine.put_zone({"id": "old", "name": "Old", "smoothing": 0})
        engine.inputs["old"]["wall"] = 19
        engine.tick(0)
        self.assertTrue(engine.controllers["old"].state.opened)
        engine.restore({"schema": 1, "zones": [{"id": "new", "name": "New"}]})
        self.assertEqual(set(engine.zones), {"new"})
        self.assertFalse(engine.controllers["new"].state.opened)
        self.assertIsNone(engine.controllers["new"].state.lease_deadline)
        self.assertEqual(engine.inputs["new"]["wall"], 21)

    def test_range_edit_cancels_pending_old_setpoint(self):
        engine = Engine(simulation=True)
        engine.put_zone({"id": "a", "name": "A"})
        engine.set_target("a", 24)
        self.assertEqual(engine.sync["a"].pending, 24)
        engine.put_zone({"id": "a", "name": "A", "max_target": 20})
        engine.tick(0)
        self.assertIsNone(engine.sync["a"].pending)
        self.assertEqual(engine.controllers["a"].state.target, 20)


class RecoveryBoundaryTests(unittest.TestCase):
    def controller(self):
        config = core.ZoneConfig.parse(
            {"id": "a", "name": "A", "smoothing": 600, "min_on": 0, "min_off": 0}, simulation=True
        )
        controller = core.Controller(config)
        controller.evaluate(0, core.Reading(20), [])
        return controller

    def test_pause_recovery_starts_with_current_temperature(self):
        controller = self.controller()
        for now in (30, 60, 90):
            controller.evaluate(now, core.Reading(24), [], running=False)
        controller.evaluate(120, core.Reading(24), [])
        self.assertEqual(controller.state.filtered, 24)
        self.assertFalse(controller.state.opened)

    def test_summer_and_disabled_recovery_discard_old_filter(self):
        for mode in ("summer", "disabled"):
            with self.subTest(mode=mode):
                controller = self.controller()
                controller.state.enabled = mode != "disabled"
                for now in (30, 60, 90):
                    controller.evaluate(now, core.Reading(19), [], summer=mode == "summer")
                controller.state.enabled = True
                controller.evaluate(120, core.Reading(19), [])
                self.assertEqual(controller.state.filtered, 19)
                self.assertTrue(controller.state.opened)

    def test_actuator_outage_preserves_expiry_reason_until_recovery(self):
        controller = self.controller()
        for now in (86400, 86500):
            controller.evaluate(now, core.Reading(20), [], actuator_available=False)
            self.assertFalse(controller.state.opened)
            self.assertEqual(controller.state.reason, "lease_expired")

    def test_late_resume_uses_actual_expiry_time_for_minimum_closed_time(self):
        config = core.ZoneConfig.parse({"id": "a", "name": "A", "smoothing": 0}, simulation=True)
        controller = core.Controller(config)
        controller.evaluate(0, core.Reading(19), [])
        # No central tick occurred for two days. The model's local lease closed
        # the valve after day one, so the minimum closed time has already elapsed.
        controller.evaluate(172800, core.Reading(19), [])
        self.assertTrue(controller.state.opened)
        self.assertEqual(controller.state.lease_deadline, 259200)
        self.assertEqual(controller.state.heating_seconds, 86400)


if __name__ == "__main__":
    unittest.main()
