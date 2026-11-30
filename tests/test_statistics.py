"""Observed counters exclude unconfirmed commands and unobserved downtime."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from domain_loader import load

ValveStatistics = load("statistics").ValveStatistics
Engine = load("engine").Engine
ValidationError = load("core").ValidationError


class StatisticsTests(unittest.TestCase):
    def test_cycles_and_duration_count_once_and_respect_known_expiry(self):
        stats = ValveStatistics()
        stats.observe(False, 0)
        stats.observe(True, 10, 70)
        stats.observe(True, 40, 70)
        stats.observe(False, 100)
        self.assertEqual(stats.export(), {"heating_seconds": 60, "cycles": 1})
        stats.observe(False, 100)
        self.assertEqual(stats.heating_seconds, 60)

    def test_unknown_reports_break_time_and_cycle_inference(self):
        stats = ValveStatistics()
        stats.observe(True, 0)
        stats.observe(True, 30)
        stats.observe(None, 60)
        stats.observe(True, 1000)
        stats.observe(True, 1030)
        self.assertEqual(stats.export(), {"heating_seconds": 60, "cycles": 0})

    def test_restore_keeps_totals_without_live_state_or_downtime(self):
        stats = ValveStatistics.restore({"heating_seconds": 3600, "cycles": 2})
        self.assertIsNone(stats.opened)
        stats.observe(True, 100000)
        self.assertEqual(stats.export(), {"heating_seconds": 3600, "cycles": 2})

    def test_invalid_totals_are_rejected(self):
        for data in (
            None,
            {"cycles": True},
            {"cycles": 1.5},
            {"cycles": -1},
            {"heating_seconds": float("nan")},
            {"opened": True},
        ):
            with self.subTest(data=data), self.assertRaises(ValidationError):
                ValveStatistics.restore(data)

    def test_engine_migrates_old_store_and_restores_totals_only(self):
        engine = Engine(simulation=False, control=True)
        engine.put_zone({"id": "a", "name": "A", "thermostat": "climate.wall", "actuator": "switch.actor"})
        old = engine.export()
        old.pop("statistics")
        engine.restore(old)
        engine.observe_valve("a", False, 0)
        engine.observe_valve("a", True, 10)
        engine.observe_valve("a", True, 3610)
        saved = engine.export()
        engine.restore(saved)
        self.assertEqual(engine.controllers["a"].state.heating_seconds, 3600)
        self.assertEqual(engine.controllers["a"].state.cycles, 1)
        self.assertIsNone(engine.controllers["a"].state.opened)
        engine.observe_valve("a", True, 50000)
        self.assertEqual(engine.controllers["a"].state.heating_seconds, 3600)
        self.assertEqual(engine.controllers["a"].state.cycles, 1)

    def test_monitor_counts_both_polarities_and_ignores_offline_period(self):
        for polarity in ("NC", "NO"):
            engine = Engine(simulation=False)
            engine.put_zone(
                {
                    "id": "a",
                    "name": "A",
                    "thermostat": "climate.wall",
                    "actuator": "switch.actor",
                    "polarity": polarity,
                }
            )
            inp = engine.inputs["a"]
            inp["relay"] = polarity == "NO"
            engine.tick(0)
            inp["relay"] = polarity == "NC"
            engine.tick(10)
            engine.tick(40)
            inp["actuator_online"] = False
            engine.tick(70)
            inp["actuator_online"] = True
            engine.tick(1000)
            self.assertEqual(engine.controllers["a"].state.heating_seconds, 30)
            self.assertEqual(engine.controllers["a"].state.cycles, 1)
