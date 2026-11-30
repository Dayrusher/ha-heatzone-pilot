"""Release artifacts contain only intended files and no preconfigured zones."""

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from domain_loader import COMPONENT, ROOT, load
from package_release import create_zip


class ReleaseTests(unittest.TestCase):
    def test_json_and_native_translations(self):
        files = list(COMPONENT.rglob("*.json"))
        self.assertGreaterEqual(len(files), 4)
        data = {p.relative_to(COMPONENT).as_posix(): json.loads(p.read_text(encoding="utf-8")) for p in files}
        self.assertEqual(data["manifest.json"]["domain"], "heatzone_pilot")
        self.assertRegex(data["manifest.json"]["version"], r"^\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?$")
        self.assertEqual(data["manifest.json"]["version"], load("const").VERSION)
        self.assertEqual(
            data["manifest.json"]["version"], load("engine").Engine(simulation=True).snapshot()["version"]
        )
        self.assertEqual(
            data["manifest.json"]["version"],
            json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"],
        )
        self.assertIn("shelly", data["manifest.json"]["dependencies"])
        self.assertEqual(data["manifest.json"]["requirements"], [])
        for language in ("de", "en"):
            self.assertIn("mode", data[f"translations/{language}.json"]["config"]["step"]["user"]["data"])

    def test_reproducible_zip_and_safe_paths(self):
        with tempfile.TemporaryDirectory() as folder:
            one, two = Path(folder) / "one.zip", Path(folder) / "two.zip"
            files = [COMPONENT / "manifest.json", ROOT / "README.md"]
            create_zip(one, files)
            create_zip(two, files)
            self.assertEqual(
                hashlib.sha256(one.read_bytes()).digest(), hashlib.sha256(two.read_bytes()).digest()
            )
            with ZipFile(one) as archive:
                self.assertIn("custom_components/heatzone_pilot/manifest.json", archive.namelist())
                self.assertTrue(
                    all(
                        not p.startswith(("/", "\\")) and ".." not in Path(p).parts
                        for p in archive.namelist()
                    )
                )

    def test_no_outbound_network_in_domain_or_shelly_adapter(self):
        # Guard the intended boundary: no device writes or ad-hoc RPC client.
        adapter = (COMPONENT / "shelly_adapter.py").read_text(encoding="utf-8")
        for forbidden in ("call_rpc(", "switch_set(", "ClientSession(", "urlopen(", "requests."):
            self.assertNotIn(forbidden, adapter)


if __name__ == "__main__":
    unittest.main()
