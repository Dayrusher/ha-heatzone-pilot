"""Reproducible integration/source ZIPs with SHA-256 checksums."""

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from domain_loader import COMPONENT, ROOT

IGNORED = {"__pycache__", ".git", ".venv", ".ruff_cache", ".pytest_cache", "node_modules", "dist"}
ROOT_FILES = {
    "README.md",
    "LICENSE",
    "CHANGELOG.md",
    "pyproject.toml",
    "package.json",
    ".gitignore",
    "hacs.json",
}
PRIVATE_FILES = {"docs/STATUS.md"}


def create_zip(target, files):
    with ZipFile(target, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(files):
            relative = path.relative_to(ROOT).as_posix()
            info = ZipInfo(relative, date_time=(2026, 11, 30, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes())


def package(output):
    output = Path(output).resolve()
    if output == ROOT or output.is_relative_to(COMPONENT):
        raise ValueError("Output must not overwrite the component directory")
    output.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
    version = manifest["version"]
    component_files = [
        p for p in COMPONENT.rglob("*") if p.is_file() and not set(p.parts) & IGNORED and p.suffix != ".pyc"
    ]
    source_files = [
        p
        for p in ROOT.rglob("*")
        if p.is_file()
        and not set(p.relative_to(ROOT).parts) & IGNORED
        and p.relative_to(ROOT).as_posix() not in PRIVATE_FILES
        and (
            p.relative_to(ROOT).parts[0]
            in (
                "custom_components",
                "browser",
                "tests",
                "tests_ha",
                "tests_system",
                "tools",
                "docs",
                ".github",
            )
            or p.relative_to(ROOT).as_posix() in ROOT_FILES
        )
        and p.suffix != ".pyc"
    ]
    integration = output / f"HeatZone-Pilot-{version}-Integration.zip"
    source = output / f"HeatZone-Pilot-{version}-Source.zip"
    create_zip(integration, component_files)
    create_zip(source, source_files)
    lines = []
    for path in (integration, source):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        lines.append(f"{digest}  {path.name}")
        print(f"{path.name}: {path.stat().st_size} bytes, SHA256 {digest}")
    (output / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    quickstart = f"""HeatZone Pilot {version} — Software release

Downloading these files does not install or configure Home Assistant.

Integration.zip: Files for your own manual Home Assistant installation.
Source.zip: Complete source, documentation, tests, and developer simulator.

Try the interface without installation:
Download HeatZone-Pilot-Browser-Test.html separately and open it in a browser.
Create your own first virtual zone. No Python, HA, hardware, server, or internet
connection is required. Test data stay in memory and disappear on reload.
The Python tools in the source archive are for developers only.

For manual HA installation, copy only custom_components/heatzone_pilot into
your HA configuration directory. Restart HA and add the integration.
Choose Simulation for the first test. Full instructions are in README.md
and docs/ENDKUNDENTEST.md. Tested adapter targets: HA Core 2026.11.3 and 2026.12.1.
HACS installation and updates are described in the README.

Modes: simulation, read-only monitoring, and explicitly selected active control.
Active control uses existing integrations for actuator commands, supported
device timers and optional thermostat setpoint synchronization. ST1820 mode
also supports device offset synchronization. Sensor-only zones store local
targets. Optional airing notices and heating pause are described in
docs/SOURCES-AND-AIRING.md; automatic pause is OFF by default.
Software tests include independent RPC emulation and isolated real HA Core.
Short firmware-specific bench tests are documented separately; a full 24-hour
run, power loss, physical valves, and complete display acceptance remain open.

Read docs/TESTREPORT.md and docs/HARDWARE-TESTPLAN.md for scope and limitations.
SHA256SUMS.txt contains the ZIP checksums.
"""
    (output / "START-HERE.txt").write_text(quickstart, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    package(parser.parse_args().output)
