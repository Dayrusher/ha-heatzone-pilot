"""Generate command traces from the original Python simulator for port parity."""

import argparse
import json
import random
from pathlib import Path

from simulator import Simulator


def fixtures():
    cases = []

    def run(name, commands):
        simulator = Simulator()
        trace = []
        for action, payload in commands:
            message = {"action": action, "payload": payload, "revision": simulator.engine.revision}
            try:
                # Snapshots include references to mutable input/config dictionaries.
                # Freeze each checkpoint before the next command changes them.
                expected = {"state": json.loads(json.dumps(simulator.command(message)))}
            except (ValueError, TypeError, KeyError) as error:
                expected = {"error": str(error)}
            trace.append({"message": message, **expected})
        cases.append({"name": name, "trace": trace})

    for polarity in ("NC", "NO"):
        for smoothing in (0, 600):
            run(
                f"{polarity} filter {smoothing}",
                [
                    (
                        "save_zone",
                        {
                            "id": "a",
                            "name": "Test",
                            "polarity": polarity,
                            "smoothing": smoothing,
                            "temperature_mode": "references",
                            "references": ["sensor.a", "sensor.b"],
                            "fallback_offset": -1.5,
                        },
                    ),
                    (
                        "simulation_input",
                        {
                            "zone_id": "a",
                            "values": {"wall": 23, "references": {"sensor.a": 19, "sensor.b": 19.4}},
                        },
                    ),
                    ("advance", {"seconds": 3600}),
                    ("simulation_input", {"zone_id": "a", "values": {"references": {"sensor.a": None}}}),
                    ("advance", {"seconds": 900}),
                    ("simulation_input", {"zone_id": "a", "values": {"references": {"sensor.b": None}}}),
                    ("advance", {"seconds": 900}),
                    ("simulation_input", {"zone_id": "a", "values": {"wall_online": False}}),
                    ("target", {"zone_id": "a", "value": 23}),
                    ("advance", {"seconds": 86460}),
                    (
                        "simulation_input",
                        {
                            "zone_id": "a",
                            "values": {"wall_online": True, "references": {"sensor.a": 19, "sensor.b": 19}},
                        },
                    ),
                    ("advance", {"seconds": 1800}),
                    ("pause", {"value": True}),
                    ("target", {"zone_id": "a", "value": 25}),
                    ("summer", {"value": True}),
                    ("advance", {"seconds": 86400}),
                    ("pause", {"value": False}),
                    ("summer", {"value": True}),
                    ("summer", {"value": False}),
                    ("advance", {"seconds": 1800}),
                    ("enable", {"zone_id": "a", "value": False}),
                    ("save_zone", {"id": "a", "name": "Umbenannt", "min_target": 25, "max_target": 30}),
                    ("target", {"zone_id": "a", "value": 27.25}),
                    ("delete_zone", {"zone_id": "a"}),
                ],
            )

    run(
        "validation",
        [("save_zone", {"id": "a", "name": "A"})]
        + [
            ("save_zone", {"id": "invalid", "name": "B", **change})
            for change in (
                {"polarity": "invalid"},
                {"min_on": -1},
                {"name": ""},
                {"target_step": 0.2},
                {"references": ["sensor.a", "sensor.a"]},
                {"temperature_mode": "references"},
                {"min_target": 30, "max_target": 25},
                {"lease_seconds": 600, "renew_seconds": 300},
                {"min_on": True},
                {"manual_offset": None},
                {"name": "<script>" * 20},
            )
        ]
        + [("target", {"zone_id": "a", "value": value}) for value in (35, None, True, "", 22.75)]
        + [
            ("simulation_input", {"zone_id": "a", "values": {"wall": 10, "humidity": 101}}),
            ("simulation_input", {"zone_id": "a", "values": {"wall": None}}),
            ("advance", {"seconds": -1}),
            ("summer", {"value": "true"}),
        ],
    )
    rules = [
        {
            "id": "r",
            "name": "Meldung",
            "after": 0,
            "issues": ["reference_fallback", "no_temperature"],
            "enabled": True,
            "zones": ["a"],
        }
    ]
    run(
        "notification scope and recovery",
        [
            (
                "save_zone",
                {"id": "a", "name": "A", "temperature_mode": "references", "references": ["sensor.a"]},
            ),
            (
                "save_zone",
                {"id": "b", "name": "B", "temperature_mode": "references", "references": ["sensor.b"]},
            ),
            ("notifications", {"rules": rules}),
            ("simulation_input", {"zone_id": "a", "values": {"references": {"sensor.a": None}}}),
            ("simulation_input", {"zone_id": "b", "values": {"references": {"sensor.b": None}}}),
            ("simulation_input", {"zone_id": "a", "values": {"references": {"sensor.a": 20}}}),
            ("notifications", {"enabled": False, "rules": rules}),
            (
                "simulation_input",
                {"zone_id": "a", "values": {"wall_online": False, "references": {"sensor.a": None}}},
            ),
            ("notifications", {"rules": []}),
            ("notifications", {"targets": ["notify.phone"]}),
            ("test_notification", {}),
            ("delete_zone", {"zone_id": "a"}),
        ],
    )
    rng = random.Random(29112026)
    commands = [
        ("save_zone", {"id": "a", "name": "A", "smoothing": 600}),
        (
            "save_zone",
            {"id": "b", "name": "B", "polarity": "NO", "manual_offset": -1.5, "min_on": 0, "min_off": 0},
        ),
    ]
    for _ in range(100):
        zid = rng.choice(["a", "b"])
        commands.extend(
            [
                (
                    "simulation_input",
                    {
                        "zone_id": zid,
                        "values": {
                            "wall": rng.choice([18, 19.5, 21, 23, None]),
                            "wall_online": rng.random() > 0.1,
                            "actuator_online": rng.random() > 0.15,
                        },
                    },
                ),
                ("advance", {"seconds": rng.choice([0, 60, 300, 1800, 3600])}),
            ]
        )
    run("deterministic mixed two-zone trace", commands)
    for polarity in ("NC", "NO"):
        run(
            f"sensor airing {polarity}",
            [
                (
                    "save_zone",
                    {
                        "id": "a",
                        "name": "Sensor",
                        "source_kind": "sensor",
                        "polarity": polarity,
                        "smoothing": 0,
                        "min_on": 0,
                        "min_off": 0,
                        "ventilation": {"enabled": True},
                    },
                ),
                ("target", {"zone_id": "a", "value": 24}),
                ("simulation_input", {"zone_id": "a", "values": {"wall": 21, "humidity": 55}}),
                ("advance", {"seconds": 300}),
                ("simulation_input", {"zone_id": "a", "values": {"wall": 20, "humidity": 45}}),
                ("advance", {"seconds": 60}),
                ("advance", {"seconds": 540}),
                ("advance", {"seconds": 600}),
                (
                    "ventilation",
                    {"zone_id": "a", "settings": {"enabled": True, "auto_pause": True, "confirm_seconds": 0}},
                ),
                ("advance", {"seconds": 300}),
                ("simulation_input", {"zone_id": "a", "values": {"wall": 18, "humidity": 40}}),
                ("enable", {"zone_id": "a", "value": False}),
                ("advance", {"seconds": 60}),
                ("simulation_input", {"zone_id": "a", "values": {"wall": 19, "humidity": 40}}),
                ("advance", {"seconds": 300}),
                ("ventilation", {"zone_id": "a", "settings": {"temperature_only_drop": 0.1}}),
                ("ventilation", {"zone_id": "a", "settings": {"notify_after": 1200, "remind_after": 600}}),
            ],
        )
    run(
        "local climate target",
        [
            ("save_zone", {"id": "a", "name": "Local", "source_kind": "climate", "sync_target": False}),
            ("target", {"zone_id": "a", "value": 23}),
            ("simulation_input", {"zone_id": "a", "values": {"wall": 19, "target": 18}}),
            ("advance", {"seconds": 300}),
        ],
    )
    for polarity in ("NC", "NO"):
        run(
            f"manual reopen {polarity}",
            [
                (
                    "save_zone",
                    {
                        "id": "a",
                        "name": "Manual",
                        "source_kind": "sensor",
                        "polarity": polarity,
                        "smoothing": 0,
                        "min_on": 0,
                        "min_off": 1800,
                    },
                ),
                ("simulation_input", {"zone_id": "a", "values": {"wall": 19}}),
                ("advance", {"seconds": 60}),
                ("enable", {"zone_id": "a", "value": False}),
                ("advance", {"seconds": 1}),
                ("enable", {"zone_id": "a", "value": True}),
                ("advance", {"seconds": 1}),
                ("simulation_input", {"zone_id": "a", "values": {"wall": 25}}),
                ("advance", {"seconds": 1}),
                ("simulation_input", {"zone_id": "a", "values": {"wall": 19}}),
                ("enable", {"zone_id": "a", "value": True}),
                ("enable", {"zone_id": "a", "value": False}),
                ("enable", {"zone_id": "a", "value": True}),
                ("summer", {"value": True}),
                ("enable", {"zone_id": "a", "value": False}),
                ("enable", {"zone_id": "a", "value": True}),
                ("summer", {"value": False}),
                ("advance", {"seconds": 1800}),
            ],
        )
    run(
        "Contact and local modes",
        [
            (
                "save_zone",
                {
                    "id": "a",
                    "name": "Bedroom",
                    "group": "West",
                    "contacts": ["binary_sensor.window"],
                    "contact_pause": True,
                    "smoothing": 0,
                },
            ),
            ("simulation_input", {"zone_id": "a", "values": {"wall": 18, "contact_open": True}}),
            ("advance", {"seconds": 600}),
            ("simulation_input", {"zone_id": "a", "values": {"contact_open": False}}),
            ("vacation", {"enabled": True, "target": 16, "group": "West"}),
            ("frost", {"zone_id": "a", "enabled": True, "target": 8}),
            ("advance", {"seconds": 60}),
            ("frost", {"zone_id": "a", "enabled": False, "target": 8}),
            ("vacation", {"enabled": False, "target": 16, "group": ""}),
        ],
    )
    run(
        "Import backup",
        [
            (
                "import_config",
                {
                    "schema": 1,
                    "zones": [{"id": "a", "name": "Room"}],
                    "preferences": {"a": {"target": 19, "enabled": True}},
                },
            )
        ],
    )
    run(
        "Winter exercise, summer exercise and demand",
        [
            (
                "save_zone",
                {
                    "id": "a",
                    "name": "Exercise",
                    "valve_protection": True,
                    "smoothing": 0,
                    "min_on": 0,
                    "min_off": 0,
                },
            ),
            ("advance", {"seconds": 604800}),
            ("advance", {"seconds": 604800}),
            ("advance", {"seconds": 60}),
            ("simulation_input", {"zone_id": "a", "values": {"wall": 18}}),
            ("summer", {"value": True}),
            ("advance", {"seconds": 604800}),
            ("advance", {"seconds": 604800}),
            ("advance", {"seconds": 300}),
        ],
    )
    return cases


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    data = fixtures()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    print(f"Generated {len(data)} traces, {sum(len(c['trace']) for c in data)} command checkpoints")
