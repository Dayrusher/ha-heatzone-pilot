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
    source = output / f"HeatZone-Pilot-{version}-Quellcode.zip"
    create_zip(integration, component_files)
    create_zip(source, source_files)
    lines = []
    for path in (integration, source):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        lines.append(f"{digest}  {path.name}")
        print(f"{path.name}: {path.stat().st_size} bytes, SHA256 {digest}")
    (output / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    quickstart = f"""HeatZone Pilot {version} — Software-Testversion

Es wurde nichts in deinem Home Assistant installiert oder eingerichtet.

Integration.zip: Zur eigenen manuellen Installation in Home Assistant.
Quellcode.zip: Vollständiger Quellcode, Dokumentation, Tests und lokaler Simulator.

Ohne Installation testen:
Die separat ausgelieferte Datei HeatZone-Pilot-Browsertest.html herunterladen
und per Doppelklick im Browser öffnen. Dort selbst die erste virtuelle Zone
anlegen. Dafür werden weder Python noch Home Assistant oder Hardware benötigt.
Alle Testdaten bleiben im Arbeitsspeicher und werden beim Neuladen verworfen.
Der Quellcode und dessen Python-Werkzeuge sind nur für die Entwicklung gedacht.

In Home Assistant wird ausschließlich der Ordner
custom_components/heatzone_pilot unter den eigenen config-Ordner kopiert.
Danach Neustart und Integration hinzufügen. Betriebsart Simulation auswählen.
Die ausführlichen Schritte stehen im README.md und docs/ENDKUNDENTEST.md
des Quellcodepakets. Zielstand des Adapters: HA Core 2026.11.3.

Diese Version enthält Simulation, passive Überwachung und aktive Regelung.
Aktive Regelung steuert Ausgänge, zeitbegrenzte Freigaben, Sollwerte und
ST1820-Geräteoffsets über die bestehende offizielle Shelly-Verbindung.
Der vollständige Gerätepfad wurde mit unabhängigen RPC-Gerätesimulatoren geprüft.
Es wurden keine Hardwaretests durchgeführt; reale Firmware-, Timer- und
Displayabnahme stehen aus. Der erste eigene Test beginnt in Simulation.

Der tatsächliche Prüfstand steht in docs/TESTREPORT.md.
SHA256SUMS.txt enthält die Prüfsummen der ZIP-Dateien.
"""
    (output / "START-HIER.txt").write_text(quickstart, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    package(parser.parse_args().output)
