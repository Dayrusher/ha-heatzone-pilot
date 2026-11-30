"""Long mixed-mode traces, independent of physical heating dynamics."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from run_scenarios import run_scenario


class LongRunTests(unittest.TestCase):
    def test_seven_days_with_seven_zones_faults_and_restart(self):
        report = run_scenario()
        self.assertEqual(report["zone_evaluations"], 70567)
        self.assertEqual(report["restarts"], 1)
        self.assertEqual(report["assertions"], "passed")
        for zone in report["zones"].values():
            self.assertGreater(zone["lease_expiries"], 0)
            self.assertGreater(zone["no_temperature_evaluations"], 0)
            self.assertGreater(zone["opening_cycles"], 1)
            self.assertGreater(zone["open_seconds"], 86400)
            self.assertLessEqual(zone["open_seconds"], 7 * 86400)
            if zone["temperature_mode"] == "references":
                self.assertGreater(zone["fallback_evaluations"], 0)

    def test_scenario_is_reproducible(self):
        self.assertEqual(run_scenario(days=1), run_scenario(days=1))


if __name__ == "__main__":
    unittest.main()
