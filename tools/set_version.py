"""Update version metadata together; release notes remain an explicit editorial step."""

import argparse
import json
import re

from check_release import ROOT, VERSION_PATTERN


def set_version(version, root=ROOT):
    if not re.fullmatch(VERSION_PATTERN, version):
        raise ValueError("Invalid version")
    component = root / "custom_components/heatzone_pilot"
    for path in (component / "manifest.json", root / "package.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        data["version"] = version
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for path, pattern, replacement in (
        (component / "const.py", r'^VERSION = "[^"]+"$', f'VERSION = "{version}"'),
        (
            root / "browser/simulator.js",
            r'constructor\(version = "[^"]+"\)',
            f'constructor(version = "{version}")',
        ),
    ):
        content, count = re.subn(pattern, replacement, path.read_text(encoding="utf-8"), count=1, flags=re.M)
        if count != 1:
            raise ValueError(f"Version declaration not found in {path.name}")
        path.write_text(content, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version")
    set_version(parser.parse_args().version)
