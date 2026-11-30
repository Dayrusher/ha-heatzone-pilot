"""Deterministic seven-day software soak test; no hardware or thermal model.

Temperatures are synthetic input traces, not predictions of a real building.
The report validates state transitions and failure behavior, not heating quality.
"""

import argparse
import json
import math
from pathlib import Path

from domain_loader import load

Engine = load("engine").Engine
VERSION = load("const").VERSION


def run_scenario(*, days=7):
    if not isinstance(days, int) or isinstance(days, bool) or not 1 <= days <= 30:
        raise ValueError("days must be an integer from 1 to 30")
    engine = Engine(simulation=True)
    metrics = {}
    for index in range(7):
        zid = f"test{index + 1}"
        references = index % 2 == 0
        engine.put_zone(
            {
                "id": zid,
                "name": f"Virtuelle Testzone {index + 1}",
                "polarity": "NC" if index % 2 == 0 else "NO",
                "temperature_mode": "references" if references else "manual",
                "references": [f"sensor.test{index}_a", f"sensor.test{index}_b"] if references else [],
                "fallback_offset": -1.5,
                "smoothing": 600 if index % 3 else 0,
            }
        )
        metrics[zid] = {
            "polarity": engine.zones[zid].polarity,
            "temperature_mode": engine.zones[zid].temperature_mode,
            "evaluations": 0,
            "fallback_evaluations": 0,
            "no_temperature_evaluations": 0,
            "lease_expiries": 0,
            "opening_cycles": 0,
            "open_seconds": 0,
        }
    restarts = 0
    for now in range(0, days * 86400 + 1, 60):
        if now == 120 * 3600:
            saved = engine.export()
            engine = Engine(simulation=True)
            engine.restore(saved)
            assert all(
                not c.state.opened and c.state.lease_deadline is None for c in engine.controllers.values()
            )
            restarts += 1
        hour, day_hour = now / 3600, (now / 3600) % 24
        engine.paused = 48 <= hour < 78
        engine.summer = 100 <= hour < 104
        before = {}
        for index, (zid, config) in enumerate(engine.zones.items()):
            state = engine.controllers[zid].state
            state.enabled = not (zid == "test3" and 110 <= hour < 114)
            before[zid] = (
                state.opened,
                state.last_transition,
                state.last_renewed,
                state.lease_deadline,
                state.heating_seconds,
                state.cycles,
            )
            value = 19 if 40 <= hour < 80 else 21 + 1.4 * math.sin(hour * math.pi / 4 + index / 3)
            missing = 8 <= day_hour < 9
            references_down = 6 <= day_hour < 7
            stale = 17 <= day_hour < 18
            wall_online = not (14 <= day_hour < 15)
            engine.inputs[zid] = {
                "wall": None if missing else value + (1.5 if config.references else 0),
                "target": 21,
                "humidity": 45,
                "wall_online": wall_online,
                "actuator_online": not (11 <= day_hour < 12),
                "references": {
                    ref: None if missing or references_down else value + (-0.1 if i else 0.1)
                    for i, ref in enumerate(config.references)
                },
                "ages": {ref: config.max_age + 1 if stale else 0 for ref in config.references},
            }
        engine.tick(now)
        for zid, controller in engine.controllers.items():
            state, config = controller.state, controller.config
            opened, transitioned, renewed, deadline, seconds, cycles = before[zid]
            measured = state.temperature
            record = metrics[zid]
            record["evaluations"] += 1
            record["opening_cycles"] += state.cycles - cycles
            record["open_seconds"] += state.heating_seconds - seconds
            assert state.heating_seconds >= seconds
            assert config.min_target <= state.target <= config.max_target
            assert state.relay == (state.opened if config.polarity == "NC" else not state.opened)
            assert state.filtered is None or math.isfinite(state.filtered)
            assert len(engine.history[zid]) <= 2880 and len(engine.events) <= 300
            if state.opened:
                assert (
                    state.lease_deadline is not None
                    and now < state.lease_deadline <= now + config.lease_seconds
                )
            if not engine.paused:
                record["fallback_evaluations"] += measured.source == "fallback"
                record["no_temperature_evaluations"] += measured.value is None
                if measured.source == "fallback":
                    assert measured.severity == "info" and measured.issue == "reference_fallback"
                if engine.summer or not state.enabled:
                    assert not state.opened
            unsuccessful = (
                engine.paused or measured.value is None or not engine.inputs[zid]["actuator_online"]
            )
            if unsuccessful and state.opened:
                assert state.last_renewed == renewed and state.lease_deadline == deadline
            if opened and deadline is not None and now >= deadline:
                record["lease_expiries"] += 1
            if state.opened != opened and transitioned is not None:
                if state.opened:
                    assert now - transitioned >= config.min_off
                elif not engine.summer and state.enabled and (deadline is None or now < deadline):
                    assert now - transitioned >= config.min_on
        engine.outbox.clear()
    for record in metrics.values():
        record["open_seconds"] = round(record["open_seconds"], 3)
    return {
        "version": VERSION,
        "kind": "software_state_machine_only",
        "synthetic_temperature_inputs": True,
        "hardware_access": False,
        "days": days,
        "step_seconds": 60,
        "zone_evaluations": sum(z["evaluations"] for z in metrics.values()),
        "restarts": restarts,
        "assertions": "passed",
        "zones": metrics,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = run_scenario(days=args.days)
    encoded = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded, encoding="utf-8")
    print(encoded)
