"""Release identity, version and public source boundary regression checks."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import package_release
from check_release import ROOT, check
from set_version import set_version


class PublicationTests(unittest.TestCase):
    def test_release_has_matching_repository_and_beta_metadata(self):
        result = check(repository="handyday9-dotcom/ha-heatzone-pilot")
        self.assertEqual(result["tag"], "v" + result["version"])
        self.assertIn(result["prerelease"], ("true", "false"))

    def test_mismatched_tag_and_foreign_repository_are_rejected(self):
        for kwargs in ({"tag": "v999.0.0"}, {"repository": "another-owner/another-project"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                check(**kwargs)

    def test_version_update_keeps_metadata_together_and_requires_notes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in (
                "custom_components/heatzone_pilot/manifest.json",
                "custom_components/heatzone_pilot/const.py",
                "custom_components/heatzone_pilot/brand/icon.png",
                "package.json",
                "hacs.json",
                "browser/simulator.js",
                "LICENSE",
            ):
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / name, target)
            set_version("0.4.0", root)
            with self.assertRaisesRegex(ValueError, "release notes"):
                check(root)
            notes = root / "docs/releases/0.4.0.md"
            notes.parent.mkdir(parents=True)
            notes.write_text("Test release", encoding="utf-8")
            self.assertEqual(check(root)["prerelease"], "false")
            before = (root / "package.json").read_bytes()
            with self.assertRaises(ValueError):
                set_version("../../invalid", root)
            self.assertEqual((root / "package.json").read_bytes(), before)

    def test_public_source_excludes_internal_notes_and_unlisted_nested_readmes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repository"
            files = {
                "custom_components/heatzone_pilot/manifest.json": json.dumps({"version": "1.0.0"}),
                "hacs.json": '{"name":"Test"}',
                "README.md": "Public instructions",
                "docs/STATUS.md": "Private working notes",
                "docs/public.md": "Public documentation",
                "work/README.md": "Unlisted private scratch",
                ".env": "PRIVATE_TOKEN=test-only",
            }
            for name, content in files.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
            output = Path(directory) / "release"
            with (
                patch.object(package_release, "ROOT", root),
                patch.object(package_release, "COMPONENT", root / "custom_components/heatzone_pilot"),
            ):
                package_release.package(output)
            with ZipFile(output / "HeatZone-Pilot-1.0.0-Quellcode.zip") as archive:
                self.assertIn("hacs.json", archive.namelist())
                self.assertIn("docs/public.md", archive.namelist())
                for forbidden in ("docs/STATUS.md", "work/README.md", ".env"):
                    self.assertNotIn(forbidden, archive.namelist())


if __name__ == "__main__":
    unittest.main()
