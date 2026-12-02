"""HTTP boundary and application tests for the isolated local simulator."""

import json
import re
import sys
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from simulator import Simulator, ValidationError, create_server


class SimulatorCommandTests(unittest.TestCase):
    def setUp(self):
        self.sim = Simulator()

    def command(self, action, payload=None):
        return self.sim.command(
            {"action": action, "payload": payload or {}, "revision": self.sim.engine.revision}
        )

    def test_customer_starts_with_no_zones(self):
        self.assertEqual(self.sim.snapshot()["zones"], [])

    def test_humidity_history_preserves_zero_and_marks_wall_outages_as_gaps(self):
        self.command("save_zone", {"id": "a", "name": "A"})
        self.command("simulation_input", {"zone_id": "a", "values": {"humidity": 0}})
        self.command("advance", {"seconds": 60})
        self.assertEqual(self.sim.snapshot()["zones"][0]["history"][-1]["humidity"], 0)
        self.command("simulation_input", {"zone_id": "a", "values": {"wall_online": False}})
        self.command("advance", {"seconds": 60})
        self.assertIsNone(self.sim.snapshot()["zones"][0]["history"][-1]["humidity"])

    def test_stale_editor_is_rejected(self):
        self.command("save_zone", {"id": "a", "name": "A"})
        with self.assertRaises(ValidationError):
            self.sim.command({"action": "delete_zone", "payload": {"zone_id": "a"}, "revision": 0})

    def test_no_notification_destinations_exist(self):
        with self.assertRaises(ValidationError):
            self.command("notifications", {"targets": ["notify.fake"]})

    def test_pause_does_not_allow_fake_ha_control(self):
        self.command("save_zone", {"id": "a", "name": "A"})
        self.command("pause", {"value": True})
        with self.assertRaises(ValidationError):
            self.command("summer", {"value": True})
        with self.assertRaises(ValidationError):
            self.command("enable", {"zone_id": "a", "value": False})

    def test_unknown_command_rejected(self):
        with self.assertRaises(ValidationError):
            self.command("restart_homeassistant")


class SimulatorHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = create_server(0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        with urlopen(cls.base) as response:
            cls.page = response.read().decode()
        cls.token = re.search(r"'X-HZP-Simulator':\s*(\"[^\"]+\")", cls.page)
        cls.token = json.loads(cls.token[1])

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def request(self, data, *, token=None, origin=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["X-HZP-Simulator"] = token
        if origin:
            headers["Origin"] = origin
        return urlopen(Request(self.base + "/api/request", data=json.dumps(data).encode(), headers=headers))

    def test_same_origin_get_works(self):
        with self.request({"action": "get"}, token=self.token, origin=self.base) as response:
            data = json.load(response)
        self.assertTrue(data["simulation"])
        self.assertFalse(data["hardware_writes"])

    def test_cross_origin_and_missing_token_rejected(self):
        for token, origin in ((None, self.base), (self.token, "https://example.com")):
            with self.subTest(origin=origin), self.assertRaises(HTTPError) as context:
                self.request({"action": "get"}, token=token, origin=origin)
            self.assertEqual(context.exception.code, 403)

    def test_static_assets_are_served_locally(self):
        for name in ("panel.js", "model.js", "panel.css"):
            with urlopen(self.base + "/" + name) as response:
                self.assertEqual(response.status, 200)
                self.assertGreater(len(response.read()), 100)

    def test_paths_outside_assets_are_not_served(self):
        with self.assertRaises(HTTPError) as context:
            urlopen(self.base + "/../core.py")
        self.assertEqual(context.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
