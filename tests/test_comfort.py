"""Regression coverage for manual modes, contact inputs and upgrades."""

import random
import unittest

from test_domain import Engine, NotificationConfig, NotificationPolicy, ValidationError, load, zone


class ComfortTests(unittest.TestCase):
    def setUp(self):
        self.engine = Engine(simulation=True)
        self.engine.put_zone(
            zone(group="West", contacts=["binary_sensor.window"], contact_pause=True).to_dict()
        )
        self.engine.simulated_input("test", {"wall": 17})
        self.engine.tick(0)
        self.state = self.engine.controllers["test"].state

    def test_reminder_once_per_opening(self):
        e = self.engine
        self.assertTrue(self.state.opened)
        e.simulated_input("test", {"contact_open": True})
        e.tick(1)
        self.assertFalse(self.state.opened)
        self.assertTrue(self.state.enabled)
        e.tick(600)
        self.assertFalse(e.outbox)
        e.tick(601)
        e.tick(700)
        self.assertEqual([n["issue"] for n in e.outbox], ["window_open"])
        e.simulated_input("test", {"contact_open": False})
        e.tick(2000)
        self.assertTrue(self.state.opened)
        e.simulated_input("test", {"contact_open": True})
        e.tick(2001)
        e.tick(2601)
        self.assertEqual(len(e.outbox), 2)

    def test_advisory_contact_keeps_heating(self):
        e = Engine(simulation=True)
        e.put_zone(zone(contacts=["binary_sensor.a"], contact_delay=0).to_dict())
        e.simulated_input("test", {"wall": 17, "contact_open": True})
        e.tick(1)
        self.assertTrue(e.controllers["test"].state.opened)
        self.assertEqual(e.outbox[0]["issue"], "window_open")

    def test_invalid_contact_settings(self):
        for args in (
            {"contacts": ["switch.one"]},
            {"contacts": ["binary_sensor.a"] * 2},
            {"contact_delay": -1},
            {"frost_target": 25},
            {"contact_pause": "off"},
        ):
            with self.assertRaises(ValidationError):
                zone(**args)

    def test_a_low_battery_warns_once_until_recovery(self):
        e = self.engine
        b = {"entity_id": "sensor.battery", "name": "Window", "low": True}
        e.inputs["test"]["batteries"] = [b]
        e.tick(1)
        e.tick(2)
        self.assertEqual([n["issue"] for n in e.outbox], ["battery_low"])
        b["low"] = False
        e.tick(3)
        b["low"] = True
        e.tick(4)
        self.assertEqual(len(e.outbox), 2)

    def test_modes_leave_wall_unchanged(self):
        e = self.engine
        e.set_vacation({"enabled": True, "group": "East", "target": 16})
        self.assertEqual(e.effective_target("test"), 21)
        e.set_vacation({"enabled": True, "group": "West", "target": 16})
        self.assertEqual(e.effective_target("test"), 16)
        e.set_frost({"enabled": True, "zone_id": "test", "target": 8})
        e.tick(3601)
        self.assertFalse(self.state.opened)
        self.assertEqual(e.effective_target("test"), 8)
        self.assertEqual(e.inputs["test"]["target"], 21)
        self.assertEqual(self.state.target, 21)
        e.simulated_input("test", {"wall": 6})
        e.tick(7300)
        self.assertTrue(self.state.opened)
        e.summer = True
        e.tick(7301)
        self.assertFalse(self.state.opened)

    def test_randomized_pause_precedence(self):
        rng = random.Random(479)
        e = self.engine
        for now in range(1, 501):
            contact = bool(rng.randrange(2))
            e.summer = bool(rng.randrange(2))
            e.set_enabled("test", bool(rng.randrange(2)))
            e.simulated_input("test", {"contact_open": contact, "wall": rng.uniform(5, 30)})
            e.tick(now * 60)
            if contact or e.summer or not self.state.enabled:
                self.assertFalse(self.state.opened)
            self.assertEqual(self.state.target, 21)

    def test_legacy_restore_and_wall_limit(self):
        e = self.engine
        e.restore(
            {
                "schema": 1,
                "zones": [{"id": "test", "name": "Room", "max_target": 23}],
                "preferences": {"test": {"target": 30}},
            }
        )
        self.assertFalse(e.zones["test"].frost)
        self.assertEqual(e.controllers["test"].state.target, 23)
        e.inputs["test"]["target"] = 34
        e.tick(1)
        self.assertEqual(e.controllers["test"].state.target, 23)
        self.assertEqual(e.sync["test"].status, "target_limited")
        self.assertEqual(e.inputs["test"]["target"], 34)

    def test_import_never_replaces_existing_or_enables(self):
        data = self.engine.export()
        with self.assertRaises(ValidationError):
            self.engine.imported(data)
        target = Engine(simulation=True)
        staged = target.imported(data)
        self.assertFalse(staged.controllers["test"].state.enabled)
        self.assertFalse(target.zones)
        data["zones"].append({"name": "bad", "contacts": ["not-a-contact"]})
        with self.assertRaises(ValidationError):
            target.imported(data)
        self.assertFalse(target.zones)

    def test_custom_lease_warning_and_expiry(self):
        policy = NotificationPolicy()

        def notices(now):
            return [
                n["rule"]
                for n in policy.evaluate(
                    "test",
                    {"no_temperature"},
                    now,
                    NotificationConfig(),
                    lease_started_at=0,
                    lease_seconds=3600,
                )
            ]

        self.assertNotIn("Heizfreigabe läuft bald ab", notices(3239))
        self.assertIn("Heizfreigabe läuft bald ab", notices(3240))
        self.assertIn("Heizfreigabe abgelaufen", notices(3600))
        self.assertFalse(notices(3601))

    def test_offset_conflict_waits_for_new_sample(self):
        cal = load("hardware").Calibration(
            "climate.a", 0, pending_stamp=10, previous_offset=-5, expected_offset=5
        )
        self.assertEqual(cal.normalized_wall({"temperature": 15, "offset": 2, "stamp": 10}), 20)
        self.assertIsNotNone(cal.pending_stamp)
        self.assertEqual(cal.normalized_wall({"temperature": 22, "offset": 2, "stamp": 11}), 20)
        self.assertIsNone(cal.pending_stamp)


class ValveExerciseTests(unittest.TestCase):
    interval = 14 * 86400

    def idle(self, **kwargs):
        engine = Engine(simulation=True)
        engine.put_zone(zone(valve_protection=True, **kwargs).to_dict())
        engine.simulated_input("test", {"wall": 22})
        engine.tick(0)
        return engine, engine.controllers["test"].state

    def test_idle_for_two_weeks_in_either_season(self):
        for summer in (False, True):
            for polarity in ("NC", "NO"):
                e, s = self.idle(polarity=polarity)
                e.summer = summer
                e.tick(self.interval - 1)
                self.assertFalse(s.opened)
                e.tick(self.interval)
                self.assertEqual(s.reason, "valve_exercise")
                self.assertTrue(s.opened)
                self.assertEqual(s.relay, polarity == "NC")
                self.assertFalse(e.heat_demand)
                self.assertFalse(e.history["test"][-1]["opened"])
                e.tick(self.interval + 299)
                self.assertTrue(s.opened)
                e.tick(self.interval + 300)
                self.assertFalse(s.opened)
                self.assertEqual(e.exercise_due["test"], 2 * self.interval + 300)

    def test_regular_heating_resets_inactivity_and_is_never_interrupted(self):
        e, s = self.idle(min_on=0)
        e.simulated_input("test", {"wall": 18})
        e.tick(self.interval - 20)
        self.assertTrue(e.heat_demand)
        e.tick(self.interval)
        self.assertEqual(s.reason, "heating")
        e.simulated_input("test", {"wall": 23})
        e.tick(self.interval + 60)
        self.assertEqual(e.exercise_due["test"], 2 * self.interval + 60)
        e.summer = True
        e.tick(2 * self.interval)
        self.assertFalse(s.opened)
        e.tick(2 * self.interval + 60)
        self.assertTrue(s.opened)

    def test_open_or_unknown_window_defers_and_off_aborts(self):
        e, s = self.idle(contacts=["binary_sensor.window"])
        e.inputs["test"]["contact_open"] = None
        e.tick(self.interval)
        self.assertFalse(s.opened)
        e.simulated_input("test", {"contact_open": True})
        e.tick(self.interval + 30)
        self.assertFalse(s.opened)
        e.simulated_input("test", {"contact_open": False})
        e.tick(self.interval + 60)
        self.assertTrue(s.opened)
        e.set_enabled("test", False)
        e.tick(self.interval + 61)
        self.assertFalse(s.opened)
        self.assertIsNone(s.exercise_until)
        self.assertNotIn("test", e.exercise_due)

    def test_exercise_never_opens_without_feedback_or_temperature(self):
        for key in ("actuator_online", "wall_online"):
            e, s = self.idle()
            e.simulated_input("test", {key: False})
            e.tick(self.interval)
            self.assertFalse(s.opened)
            self.assertFalse(e.heat_demand)

    def test_exercise_is_serial_and_ignores_heating_minimum_on_time(self):
        e, s = self.idle()
        e.put_zone(zone(id="b", name="B", valve_protection=True).to_dict())
        e.tick(0)
        e.tick(self.interval)
        self.assertTrue(s.opened)
        self.assertFalse(e.controllers["b"].state.opened)
        e.tick(self.interval + 300)
        e.tick(self.interval + 301)
        self.assertFalse(s.opened)
        self.assertTrue(e.controllers["b"].state.opened)
        self.assertFalse(e.heat_demand)

    def test_demand_aggregates_confirmed_zones_and_respects_dwell(self):
        e, s = self.idle()
        e.put_zone(zone(id="b", name="B", min_on=0, min_off=120).to_dict())
        e.simulated_input("b", {"wall": 18})
        e.tick(1)
        self.assertTrue(e.heat_demand)
        e.simulated_input("b", {"wall": 22})
        e.tick(2)
        e.simulated_input("b", {"wall": 18})
        e.tick(3)
        self.assertFalse(e.heat_demand)
        e.tick(123)
        self.assertTrue(e.heat_demand)
        e.summer = True
        e.tick(124)
        self.assertFalse(e.heat_demand)
        self.assertIsNone(Engine(simulation=False).heat_demand)

    def test_countdown_survives_storage_but_never_config_import(self):
        e = Engine(simulation=False, control=True)
        e.put_zone(
            {
                "id": "a",
                "name": "A",
                "thermostat": "climate.wall",
                "actuator": "switch.a",
                "valve_protection": True,
            }
        )
        e.controllers["a"].state.opened = False
        e.tick(0)
        e.tick(900)
        data = e.export()
        e.restore(data)
        self.assertEqual(e.exercise_due["a"], self.interval - 900)
        target = Engine(simulation=False, control=True).imported(data)
        self.assertFalse(target.exercise_due)
        self.assertFalse(target.controllers["a"].state.enabled)
