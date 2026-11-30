"""Offline release preflight; validates identity, version, HACS and packaged assets."""

import argparse
import ast
import json
import re
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION_PATTERN = r"[0-9]+\.[0-9]+\.[0-9]+(?:(?:a|b|rc)[0-9]+)?"


def check(root=ROOT, *, repository=None, tag=None):
    component = root / "custom_components/heatzone_pilot"
    manifest = json.loads((component / "manifest.json").read_text(encoding="utf-8"))
    version = manifest["version"]
    if not re.fullmatch(VERSION_PATTERN, version):
        raise ValueError("Invalid release version")
    if tag is not None and tag != f"v{version}":
        raise ValueError("Tag does not match manifest version")
    constants = ast.parse((component / "const.py").read_text(encoding="utf-8"))
    declared = next(
        ast.literal_eval(node.value)
        for node in constants.body
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "VERSION" for t in node.targets)
    )
    if (
        declared != version
        or json.loads((root / "package.json").read_text(encoding="utf-8"))["version"] != version
    ):
        raise ValueError("Version metadata disagree")
    if f'constructor(version = "{version}")' not in (root / "browser/simulator.js").read_text(
        encoding="utf-8"
    ):
        raise ValueError("Browser simulator version disagrees")
    match = re.fullmatch(r"https://github.com/([A-Za-z0-9-]+)/([A-Za-z0-9_.-]+)", manifest["documentation"])
    if match is None:
        raise ValueError("Expected the actual GitHub repository URL")
    actual = "/".join(match.groups())
    if repository is not None and actual.lower() != repository.lower():
        raise ValueError("Repository does not match manifest documentation URL")
    if manifest["issue_tracker"] != f"https://github.com/{actual}/issues":
        raise ValueError("Issue tracker does not match repository")
    if not manifest["codeowners"] or any(
        not re.fullmatch(r"@[A-Za-z0-9-]+(?:/[A-Za-z0-9_-]+)?", o) for o in manifest["codeowners"]
    ):
        raise ValueError("Missing GitHub code owner")
    hacs = json.loads((root / "hacs.json").read_text(encoding="utf-8"))
    if (
        hacs["name"] != manifest["name"]
        or hacs["homeassistant"] != "2026.11.3"
        or hacs.get("zip_release", False)
    ):
        raise ValueError("Unexpected HACS packaging or compatibility target")
    integrations = [
        p.name
        for p in (root / "custom_components").iterdir()
        if p.is_dir() and (p / "manifest.json").exists()
    ]
    if integrations != ["heatzone_pilot"]:
        raise ValueError("One integration per repository is required")
    png = (component / "brand/icon.png").read_bytes()
    if png[:8] != b"\x89PNG\r\n\x1a\n" or struct.unpack(">II", png[16:24]) != (256, 256):
        raise ValueError("Expected a local 256px brand icon")
    if not (root / "LICENSE").read_text(encoding="utf-8").startswith("MIT License"):
        raise ValueError("Missing MIT license")
    if not (root / f"docs/releases/{version}.md").is_file():
        raise ValueError("Missing version-specific release notes")
    return {
        "version": version,
        "tag": f"v{version}",
        "prerelease": str(bool(re.search(r"(?:a|b|rc)[0-9]+$", version))).lower(),
        "repository": actual,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository")
    parser.add_argument("--tag")
    parser.add_argument("--github-output", type=Path)
    args = parser.parse_args()
    result = check(repository=args.repository, tag=args.tag)
    if args.github_output:
        with args.github_output.open("a", encoding="utf-8") as stream:
            stream.writelines(f"{key}={value}\n" for key, value in result.items())
    print(json.dumps(result, indent=2))
