"""Generate native HA translation files from small, reviewable dictionaries."""

import json

from domain_loader import COMPONENT

LANGUAGES = {
    "en": {
        "description": "Start with an empty installation. Simulation uses virtual devices only. Monitoring reads existing ST1820 entities from the official Shelly integration and suitable Home Assistant switch actuators. Active control switches the assigned valves and synchronizes wall setpoints and offsets. Simulation never accesses devices.",
        "mode": "Operating mode",
        "mode_help": "No zones are created automatically. The selected mode applies to this installation.",
        "simulation": "Simulation — no hardware required",
        "monitor": "Monitoring — real devices, read only",
        "control": "Active control — valves and wall thermostats",
        "options": "Configure zones, sensor offsets, notifications and regulation parameters in the HeatZone Pilot sidebar panel. To change the installation mode, export your configuration, remove this integration entry and add it again. Configuration is not imported automatically.",
        "already": "HeatZone Pilot is already configured.",
    },
    "de": {
        "description": "Beginne mit einer leeren Installation. Die Simulation verwendet ausschließlich virtuelle Geräte. Die Überwachung liest vorhandene ST1820-Entitäten aus der offiziellen Shelly-Integration und geeignete HA-Schaltaktoren. Aktive Regelung steuert die zugeordneten Ventile und synchronisiert Wand-Sollwerte und Offsets. Die Simulation greift auf keine Geräte zu.",
        "mode": "Betriebsart",
        "mode_help": "Es werden keine Zonen automatisch angelegt. Die gewählte Betriebsart gilt für diese Installation.",
        "simulation": "Simulation — keine Hardware erforderlich",
        "monitor": "Überwachung — reale Geräte, nur lesend",
        "control": "Aktive Regelung — Ventile und Wandthermostate",
        "options": "Heizzonen, Sensor-Offsets, Benachrichtigungen und Regelparameter verwaltest du in der Seitenleiste unter HeatZone Pilot. Zum Wechsel der Betriebsart die Konfiguration exportieren, den Integrationseintrag entfernen und erneut hinzufügen. Die Konfiguration wird nicht automatisch importiert.",
        "already": "HeatZone Pilot ist bereits eingerichtet.",
    },
}


def generate():
    (COMPONENT / "translations").mkdir(exist_ok=True)
    for language, words in LANGUAGES.items():
        data = {
            "title": "HeatZone Pilot",
            "config": {
                "step": {
                    "user": {
                        "title": "HeatZone Pilot",
                        "description": words["description"],
                        "data": {"mode": words["mode"]},
                        "data_description": {"mode": words["mode_help"]},
                    }
                },
                "abort": {"already_configured": words["already"]},
            },
            "options": {"step": {"init": {"title": "HeatZone Pilot", "description": words["options"]}}},
            "selector": {
                "mode": {
                    "options": {
                        "simulation": words["simulation"],
                        "monitor": words["monitor"],
                        "control": words["control"],
                    }
                }
            },
        }
        encoded = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        (COMPONENT / "translations" / f"{language}.json").write_text(encoded, encoding="utf-8")
        if language == "en":
            (COMPONENT / "strings.json").write_text(encoded, encoding="utf-8")


if __name__ == "__main__":
    generate()
