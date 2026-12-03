"""Airing inference and independent sensor control, without hardware writes."""

import sys
import unittest
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from domain_loader import load

core = load("core")
Engine = load("engine").Engine
vent = load("ventilation")


def settings(**values):
    return asdict(vent.VentilationConfig.parse({"enabled": True, **values}))


def report(identifier, temperature, humidity=50, age=0, **extra):
    return {
        "wall": temperature,
        "humidity": humidity,
        "wall_online": True,
        "sample_id": identifier,
        "sample_age": age,
        "humidity_age": age,
        **extra,
    }


class VentilationTests(unittest.TestCase):
    def detect(self, **config):
        d, c = vent.VentilationDetector(), settings(**config)
        d.update(0, report(0, 21, 55), c)
        d.update(300, report(300, 20, 45), c)
        d.update(360, report(300, 20, 45, age=60), c)
        self.assertTrue(d.active)
        return d, c

    def test_defaults_are_disabled_and_notification_only(self):
        c = vent.VentilationConfig()
        self.assertFalse(c.enabled)
        self.assertFalse(c.auto_pause)
        self.assertEqual((c.notify_after, c.remind_after), (600, 1200))

    def test_settings_validate_boundaries_and_relationships(self):
        for values in (
            {"enabled": 1},
            {"temperature_drop": float("nan")},
            {"temperature_only_drop": 0.1},
            {"notify_after": 1200, "remind_after": 600},
            {"bogus": 1},
        ):
            with self.subTest(values=values), self.assertRaises(core.ValidationError):
                settings(**values)

    def test_absolute_humidity_and_invalid_inputs(self):
        self.assertAlmostEqual(vent.absolute_humidity(20, 50), 8.621, places=2)
        self.assertEqual(vent.absolute_humidity(20, 0), 0)
        for temperature, humidity in ((True, 50), (20, None), (20, 101), (float("nan"), 50)):
            self.assertIsNone(vent.absolute_humidity(temperature, humidity))

    def test_combined_drop_and_time_confirmation(self):
        d, c = self.detect()
        self.assertEqual(d.mode, "combined")
        self.assertEqual(d.snapshot(360, c)["elapsed"], 60)
        self.assertFalse(d.snapshot(360, c)["heating_paused"])

    def test_repeated_polling_does_not_create_new_measurements(self):
        d, c = vent.VentilationDetector(), settings()
        for t in range(0, 600, 30):
            d.update(t, report("same", 21, 55, age=t), c)
        self.assertFalse(d.active)
        self.assertEqual(len(d.samples), 1)

    def test_relative_humidity_change_from_cooling_is_not_drying(self):
        d, c = vent.VentilationDetector(), settings()
        d.update(0, report(0, 21, 50), c)
        conserved = vent.absolute_humidity(21, 50) / vent.absolute_humidity(20, 100) * 100
        d.update(300, report(300, 20, conserved), c)
        d.update(360, report(300, 20, conserved, age=60), c)
        self.assertFalse(d.active)

    def test_without_humidity_a_stronger_temperature_drop_is_required(self):
        d, c = vent.VentilationDetector(), settings(confirm_seconds=0)
        d.update(0, report(0, 21, None), c)
        d.update(300, report(300, 20, None), c)
        self.assertFalse(d.active)
        d.update(600, report(600, 19.5, None), c)
        self.assertTrue(d.active)
        self.assertEqual(d.mode, "temperature_only")

    def test_unsynchronized_humidity_does_not_corroborate_a_small_drop(self):
        d, c = vent.VentilationDetector(), settings(confirm_seconds=0)
        d.update(0, report(0, 21, 55, humidity_age=500), c)
        d.update(300, report(300, 20, 45, humidity_age=500), c)
        self.assertFalse(d.active)
        self.assertIsNone(d.absolute)

    def test_outage_and_large_gaps_do_not_bridge_a_trend(self):
        d, c = vent.VentilationDetector(), settings()
        d.update(0, report(0, 21, 55), c)
        d.update(4000, report(4000, 19, 40), c)
        self.assertFalse(d.active)
        self.assertEqual(len(d.samples), 1)
        d.update(5000, report(5000, 17, 30, wall_online=False), c)
        self.assertFalse(d.active)
        self.assertEqual(d.status, "stale")

    def test_old_or_out_of_order_reports_are_not_new_evidence(self):
        d, c = vent.VentilationDetector(), settings(confirm_seconds=0)
        d.update(100, report(100, 21, 55), c)
        d.update(200, report(1, 19, 40, age=200), c)
        self.assertFalse(d.active)
        self.assertEqual(d.status, "stale")

    def test_two_notice_times_and_opt_in_repeat(self):
        d, c = self.detect()
        self.assertEqual(d.notices(899, c), [])
        self.assertEqual([x["issue"] for x in d.notices(900, c)], ["ventilation_open"])
        self.assertEqual(d.notices(901, c), [])
        self.assertEqual([x["issue"] for x in d.notices(1500, c)], ["ventilation_reminder"])
        self.assertEqual(d.notices(1800, c), [])
        c["repeat_seconds"] = 300
        self.assertEqual([x["issue"] for x in d.notices(1800, c)], ["ventilation_reminder"])

    def test_stale_data_suppresses_notices_and_bounds_optional_pause(self):
        d, c = self.detect(auto_pause=True, max_pause=600)
        self.assertTrue(d.snapshot(360, c)["heating_paused"])
        self.assertFalse(d.snapshot(900, c)["heating_paused"])
        d.update(2200, report(300, 20, 45, age=1900), c)
        self.assertEqual(d.status, "stale")
        self.assertEqual(d.notices(2200, c), [])

    def test_temperature_recovery_ends_inference_after_confirmation(self):
        d, c = self.detect()
        self.assertIsNone(d.update(600, report(600, 20.5, 46), c))
        self.assertTrue(d.active)
        self.assertEqual(d.update(900, report(600, 20.5, 46, age=300), c), 600)
        self.assertFalse(d.active)
        self.assertEqual(d.status, "learning")

    def make_engine(self, **settings_values):
        e = Engine(simulation=True)
        e.put_zone(
            {
                "id": "a",
                "name": "A",
                "source_kind": "sensor",
                "smoothing": 0,
                "min_on": 3600,
                "min_off": 0,
                "ventilation": settings(**settings_values),
            }
        )
        e.inputs["a"].update(report(0, 21, 55))
        e.set_target("a", 23)
        e.tick(0)
        e.inputs["a"].update(report(300, 20, 45))
        e.tick(300)
        e.tick(360)
        return e

    def test_default_notice_only_does_not_change_heating_or_target(self):
        e = self.make_engine()
        self.assertTrue(e.ventilation["a"].active)
        self.assertTrue(e.controllers["a"].state.opened)
        self.assertEqual(e.controllers["a"].state.target, 23)

    def test_optional_pause_bypasses_minimum_on_and_preserves_enabled_preference(self):
        for polarity in ("NC", "NO"):
            e = Engine(simulation=True)
            e.put_zone(
                {
                    "id": "a",
                    "name": "A",
                    "source_kind": "sensor",
                    "polarity": polarity,
                    "smoothing": 0,
                    "min_on": 3600,
                    "min_off": 0,
                    "ventilation": settings(auto_pause=True),
                }
            )
            e.set_target("a", 23)
            e.inputs["a"].update(report(0, 21, 55))
            e.tick(0)
            e.inputs["a"].update(report(300, 20, 45))
            e.tick(300)
            e.tick(360)
            self.assertFalse(e.controllers["a"].state.opened)
            self.assertTrue(e.controllers["a"].state.enabled)
            self.assertEqual(e.controllers["a"].state.relay, polarity == "NO")
            self.assertEqual(e.controllers["a"].state.reason, "ventilation")

    def test_recovery_never_reenables_an_explicitly_disabled_zone(self):
        e = self.make_engine(auto_pause=True)
        e.set_enabled("a", False)
        e.inputs["a"].update(report(600, 20.5, 46))
        e.tick(600)
        e.tick(900)
        self.assertFalse(e.controllers["a"].state.enabled)
        self.assertFalse(e.controllers["a"].state.opened)

    def test_settings_are_saved_but_old_inference_is_not_replayed_after_restart(self):
        e = self.make_engine(auto_pause=True)
        saved = e.export()
        restored = Engine(simulation=True)
        restored.restore(saved)
        self.assertEqual(restored.zones["a"].ventilation, e.zones["a"].ventilation)
        self.assertFalse(restored.ventilation["a"].active)
        self.assertEqual(restored.ventilation["a"].status, "disabled")

    def test_sensor_local_setpoint_survives_without_wall_target_and_without_sync_fault(self):
        e = Engine(simulation=True)
        e.put_zone({"id": "a", "name": "A", "source_kind": "sensor"})
        e.set_target("a", 22.5)
        e.inputs["a"]["target"] = None
        e.tick(60)
        self.assertEqual(e.controllers["a"].state.target, 22.5)
        self.assertEqual(e.sync["a"].status, "local")
        self.assertNotIn("sync_error", e.zone_issues("a"))

    def test_global_notification_mute_also_silences_airing(self):
        e = self.make_engine()
        e.notifications.enabled = False
        e.tick(900)
        self.assertFalse(any(n["issue"].startswith("ventilation_") for n in e.outbox))

    def test_ventilation_settings_can_change_without_editing_open_actuator_assignment(self):
        e = self.make_engine()
        self.assertTrue(e.controllers["a"].state.opened)
        e.set_ventilation("a", settings(auto_pause=True))
        self.assertTrue(e.zones["a"].ventilation["auto_pause"])
        with self.assertRaises(core.ValidationError):
            e.put_zone({**e.zones["a"].to_dict(), "actuator": "switch.other"})
