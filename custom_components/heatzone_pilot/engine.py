"""Application state used by both the integration and the standalone simulator."""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, replace
from datetime import datetime, timezone
from typing import Any

from .const import PROJECT_HARDWARE_CHECKS, VERSION
from .core import (
    EXERCISE_INTERVAL,
    Controller,
    Reading,
    ValidationError,
    ZoneConfig,
    boolean,
    choose_temperature,
    finite,
    validate_assignments,
)
from .hardware import Calibration
from .notifications import NotificationConfig, NotificationPolicy
from .statistics import ValveStatistics
from .synchronization import SetpointSync
from .ventilation import VentilationConfig, VentilationDetector


class Engine:
    def __init__(self, *, simulation: bool, control: bool = False):
        if simulation and control:
            raise ValidationError("invalid_mode")
        self.simulation = simulation
        self.control = control
        self.controls_allowed = simulation or control
        self.calibrations: dict[str, Calibration] = {}
        self.executions: dict[str, dict] = {}
        self.valve_statistics: dict[str, ValveStatistics] = {}
        self.zones: dict[str, ZoneConfig] = {}
        self.controllers: dict[str, Controller] = {}
        self.sync: dict[str, SetpointSync] = {}
        self.ventilation: dict[str, VentilationDetector] = {}
        self.inputs: dict[str, dict] = {}
        self.summer = False
        self.vacation = {"enabled": False, "target": 16, "group": ""}
        self.exercise_due = {}
        self.contact_since = {}
        self.contact_sent = set()
        self.low_batteries = set()
        self.notifications = NotificationConfig()
        self.policy = NotificationPolicy()
        self.events: deque[dict] = deque(maxlen=300)
        self.history: dict[str, deque[dict]] = {}
        self.now = 0.0
        self.paused = False
        self.revision = 0
        self.outbox: list[dict] = []
        self._last_reason: dict[str, str] = {}
        self._fault_lease_start: dict[str, float] = {}

    def event(self, zone: str | None, message: str, severity: str = "info") -> None:
        self.events.appendleft(
            {
                "at": datetime.now(timezone.utc).isoformat(),
                "simulation_seconds": self.now if self.simulation else None,
                "zone_id": zone,
                "message": message,
                "severity": severity,
            }
        )

    def export(self) -> dict:
        # Never restore output states, leases, a pending command, or sensor values.
        return {
            "schema": 1,
            "vacation": dict(self.vacation),
            **(
                {"statistics": {zid: stats.export() for zid, stats in self.valve_statistics.items()}}
                if not self.simulation
                else {}
            ),
            **(
                {
                    "exercise_in_progress": [
                        zid for zid, c in self.controllers.items() if c.state.exercise_until is not None
                    ],
                    "exercise_remaining": {
                        zid: max(0, due - self.now) for zid, due in self.exercise_due.items()
                    },
                }
                if self.control
                else {}
            ),
            "calibrations": {zid: calibration.export() for zid, calibration in self.calibrations.items()},
            "zones": [z.to_dict() for z in self.zones.values()],
            "summer": self.summer,
            "notifications": asdict(self.notifications),
            "preferences": {
                zid: {"target": c.state.target, "enabled": c.state.enabled}
                for zid, c in self.controllers.items()
            },
        }

    def restore(self, data: dict) -> None:
        if not isinstance(data, dict) or data.get("schema") != 1:
            raise ValidationError("storage_schema")
        raw_zones, preferences = data.get("zones", []), data.get("preferences", {})
        if not isinstance(raw_zones, list) or len(raw_zones) > 100:
            raise ValidationError("storage_zones")
        if not isinstance(preferences, dict):
            raise ValidationError("storage_preferences")
        zones = [ZoneConfig.parse(z, simulation=self.simulation) for z in raw_zones]
        validate_assignments(zones)
        summer = boolean(data.get("summer", False), "summer")
        notifications = NotificationConfig.parse(data.get("notifications", {}))
        # Validate the complete saved state before replacing any live data.
        # Output, lease, samples and pending writes always start from scratch.
        staged = Engine(simulation=self.simulation, control=self.control)
        for z in zones:
            staged.put_zone(z.to_dict())
            pref = preferences.get(z.id, {})
            if not isinstance(pref, dict):
                raise ValidationError("storage_preferences")
            controller = staged.controllers[z.id]
            target = pref.get("target", controller.state.target)
            if z.target_linked:
                target = max(z.min_target, min(z.max_target, finite(target, 5, 35, "target")))
            controller.set_target(target)
            controller.state.enabled = boolean(pref.get("enabled", True), "enabled")
            staged.sync[z.id].target = controller.state.target
            staged.inputs[z.id]["target"] = controller.state.target
        staged.summer, staged.notifications = summer, notifications
        if "vacation" in data:
            staged.set_vacation(data["vacation"])
        if self.control:
            # Restore no command. A pending movement is already over at
            # startup, so the first readback must close it unless heat is due.
            interrupted = data.get("exercise_in_progress", [])
            if not isinstance(interrupted, list) or not all(isinstance(zid, str) for zid in interrupted):
                raise ValidationError("exercise_in_progress")
            for zid in interrupted:
                if zid in staged.zones and staged.zones[zid].valve_protection:
                    staged.controllers[zid].state.exercise_until = 0
            remaining = data.get("exercise_remaining", {})
            if not isinstance(remaining, dict):
                raise ValidationError("exercise_remaining")
            for zid, z in staged.zones.items():
                if z.valve_protection and zid in remaining:
                    staged.exercise_due[zid] = finite(
                        remaining[zid], 0, EXERCISE_INTERVAL, "exercise_remaining"
                    )
        if not self.simulation:
            statistics = data.get("statistics", {})
            if not isinstance(statistics, dict):
                raise ValidationError("statistics_storage")
            for zid in staged.zones:
                staged.valve_statistics[zid] = ValveStatistics.restore(statistics.get(zid, {}))
                staged.mirror_statistics(zid)
        calibrations = data.get("calibrations", {})
        if not isinstance(calibrations, dict):
            raise ValidationError("calibration_storage")
        for zid, raw in calibrations.items():
            calibration = Calibration.restore(raw)
            if (
                zid in staged.zones
                and staged.zones[zid].source_kind == "st1820"
                and calibration.thermostat == staged.zones[zid].thermostat
            ):
                staged.calibrations[zid] = calibration
        self.__dict__.update(staged.__dict__)

    def imported(self, data):
        # Stage a portable backup separately. Never import hardware calibration,
        # device feedback, timers or active output preferences.
        if self.zones or not isinstance(data, dict) or not data.get("zones"):
            raise ValidationError("import_empty")
        staged = Engine(simulation=self.simulation, control=self.control)
        staged.restore(
            {
                k: v
                for k, v in data.items()
                if k in {"schema", "zones", "preferences", "vacation", "summer", "notifications"}
            }
        )
        for controller in staged.controllers.values():
            controller.state.enabled = False
        staged.revision = self.revision
        staged.now = self.now
        return staged

    def set_frost(self, data):

        zid = data.get("zone_id")
        if not isinstance(zid, str) or zid not in self.zones:
            raise ValidationError("unknown_zone")
        config = replace(
            self.zones[zid],
            frost=boolean(data.get("enabled"), "enabled"),
            frost_target=finite(data.get("target"), 5, 15, "frost_target"),
        )
        self.zones[zid] = self.controllers[zid].config = config

    def set_vacation(self, data):
        if (
            not isinstance(data, dict)
            or set(data) != {"enabled", "target", "group"}
            or not isinstance(data["group"], str)
            or len(data["group"]) > 100
        ):
            raise ValidationError("vacation")
        self.vacation = {
            "enabled": boolean(data["enabled"], "enabled"),
            "target": finite(data["target"], 5, 30, "target"),
            "group": data["group"],
        }

    def effective_target(self, zid):
        c = self.controllers[zid]
        v = self.vacation
        if c.config.frost:
            return c.config.frost_target
        if v["enabled"] and (not v["group"] or c.config.group == v["group"]):
            return min(c.state.target, v["target"])
        return c.state.target

    def confirmed_closed(self, zid):
        return self.controllers[zid].state.opened is False and (
            not self.control
            or (
                self.inputs[zid].get("actuator_online")
                and self.executions.get(zid, {}).get("status") in ("confirmed", "observed")
            )
        )

    def put_zone(self, data: dict) -> str:
        z = ZoneConfig.parse(data, simulation=self.simulation)
        candidates = [other for other in self.zones.values() if other.id != z.id] + [z]
        if len(candidates) > 100:
            raise ValidationError("too_many_zones")
        validate_assignments(candidates)
        existing = self.controllers.get(z.id)
        changed = existing is not None and existing.config != z
        if self.controls_allowed and existing and not self.confirmed_closed(z.id) and existing.config != z:
            raise ValidationError("disable_zone_before_edit")
        if existing and (
            existing.config.valve_protection != z.valve_protection
            or existing.config.actuator != z.actuator
            or existing.config.polarity != z.polarity
        ):
            self.exercise_due.pop(z.id, None)
        if existing and existing.config.contacts != z.contacts:
            self.inputs[z.id].pop("contact_open", None)
            self.contact_since.pop(z.id, None)
            self.contact_sent.discard(z.id)
        self.zones[z.id] = z
        if z.id in self.calibrations and (
            z.source_kind != "st1820" or self.calibrations[z.id].thermostat != z.thermostat
        ):
            del self.calibrations[z.id]
        if changed or z.id not in self.ventilation:
            self.ventilation[z.id] = VentilationDetector()
        if existing:
            if not self.simulation and (existing.config.actuator, existing.config.polarity) != (
                z.actuator,
                z.polarity,
            ):
                self.valve_statistics[z.id].observe(None, self.now)
            existing.config = z
            existing.set_target(max(z.min_target, min(z.max_target, existing.state.target)))
            if changed:
                existing.state.filtered = None
                existing.state.filter_source = "none"
                self.sync[z.id] = SetpointSync(target=existing.state.target)
                if self.simulation:
                    self.inputs[z.id]["target"] = existing.state.target
        else:
            self.controllers[z.id] = Controller(z)
            if not self.simulation:
                self.valve_statistics[z.id] = ValveStatistics()
            if self.control:
                self.controllers[z.id].state.opened = None
                self.controllers[z.id].state.relay = None
            self.sync[z.id] = SetpointSync(target=self.controllers[z.id].state.target)
            self.inputs[z.id] = {
                "wall": 21.0,
                "target": self.controllers[z.id].state.target,
                "humidity": 45.0,
                "wall_online": True,
                "actuator_online": True,
                "references": {},
                "ages": {},
            }
            self.history[z.id] = deque(maxlen=2880)
        if not z.target_linked:
            self.sync[z.id].status = "local"
        if self.simulation and z.contacts:
            self.inputs[z.id].setdefault("contact_open", False)
        for ref in z.references:
            self.inputs[z.id]["references"].setdefault(ref, 21.0)
        self.revision += 1
        self.event(z.id, "zone_saved")
        return z.id

    def remove_zone(self, zone_id: str) -> None:
        if zone_id not in self.zones:
            raise ValidationError("unknown_zone")
        if self.controls_allowed and not self.confirmed_closed(zone_id):
            raise ValidationError("disable_zone_before_delete")
        for mapping in (
            self.zones,
            self.controllers,
            self.sync,
            self.ventilation,
            self.inputs,
            self.history,
            self._last_reason,
            self.calibrations,
            self.executions,
            self.valve_statistics,
        ):
            mapping.pop(zone_id, None)
        self.exercise_due.pop(zone_id, None)
        self.contact_since.pop(zone_id, None)
        self.contact_sent.discard(zone_id)
        self.policy.remove_zone(zone_id)
        self._fault_lease_start.pop(zone_id, None)
        for rule in self.notifications.rules:
            if zone_id in rule.get("zones", []):
                rule["zones"].remove(zone_id)
                if not rule["zones"]:
                    rule["enabled"] = False
        self.revision += 1
        self.event(None, "zone_removed")

    def simulated_input(self, zone_id: str, data: dict) -> None:
        if not self.simulation:
            raise ValidationError("simulation_only")
        if zone_id not in self.zones:
            raise ValidationError("unknown_zone")
        if not isinstance(data, dict) or set(data) - {
            "wall",
            "target",
            "humidity",
            "contact_open",
            "wall_online",
            "actuator_online",
            "references",
        }:
            raise ValidationError("simulation_input")
        inp = self.inputs[zone_id]
        clean = dict(data)
        for key in ("wall", "target", "humidity"):
            if key in data:
                low, high = (0, 100) if key == "humidity" else (-40, 85)
                clean[key] = (
                    None
                    if data[key] is None
                    else self.controllers[zone_id].normalize_target(data[key])
                    if key == "target"
                    else finite(data[key], low, high, key)
                )
        for key in ("wall_online", "actuator_online", "contact_open"):
            if key in data:
                clean[key] = boolean(data[key], key)
        if "references" in data:
            if not isinstance(data["references"], dict) or set(data["references"]) - set(
                self.zones[zone_id].references
            ):
                raise ValidationError("references")
            clean["references"] = {
                **inp["references"],
                **{
                    k: None if v is None else finite(v, -40, 85, "reference")
                    for k, v in data["references"].items()
                },
            }
        inp.update(clean)
        if set(data) & {"wall", "humidity", "wall_online"}:
            inp["sample_id"] = self.now
            inp["sample_age"] = inp["humidity_age"] = 0
        if "target" in data:
            self.event(zone_id, "wall_setpoint_changed")

    def set_target(self, zone_id: str, value: Any) -> None:
        if zone_id not in self.zones:
            raise ValidationError("unknown_zone")
        if not self.controls_allowed:
            raise ValidationError("hardware_writes_locked")
        if self.paused:
            raise ValidationError("controller_paused")
        c, inp = self.controllers[zone_id], self.inputs[zone_id]
        # Validate and normalize without mutating the confirmed target.
        value = c.normalize_target(value)
        if not c.config.target_linked:
            c.state.target = self.sync[zone_id].target = inp["target"] = value
            self.sync[zone_id].status = "local"
            self.event(zone_id, "setpoint_local")
            return
        self.sync[zone_id].request(value, inp.get("target"), self.now, online=inp["wall_online"])
        if self.simulation:
            inp["target"] = value
        self.event(zone_id, "setpoint_requested")

    def set_enabled(self, zone_id: str, value: bool) -> None:
        if zone_id not in self.zones:
            raise ValidationError("unknown_zone")
        if not self.controls_allowed:
            raise ValidationError("hardware_writes_locked")
        if self.paused:
            raise ValidationError("controller_paused")
        self.controllers[zone_id].set_enabled(value)
        self.event(zone_id, "zone_enabled" if value else "zone_disabled")

    def set_ventilation(self, zone_id, settings):
        if zone_id not in self.zones:
            raise ValidationError("unknown_zone")

        parsed = asdict(VentilationConfig.parse(settings))
        config = replace(self.zones[zone_id], ventilation=parsed)
        if config != self.zones[zone_id]:
            self.ventilation[zone_id] = VentilationDetector()
        self.zones[zone_id] = self.controllers[zone_id].config = config
        self.revision += 1
        self.event(zone_id, "ventilation_settings_saved")

    def tick(self, now: float, *, notify: bool = True) -> None:
        if now < self.now:
            raise ValidationError("time_must_be_monotonic")
        self.now = now
        exercise_busy = any(c.state.exercise_until is not None for c in self.controllers.values())
        for zid, c in self.controllers.items():
            z, inp = c.config, self.inputs[zid]
            last_renewed = c.state.last_renewed
            wall_online = bool(inp.get("wall_online", False))
            wall = Reading(inp.get("wall"), inp.get("ages", {}).get("wall", 0), wall_online)
            refs = [
                Reading(inp.get("references", {}).get(ref), inp.get("ages", {}).get(ref, 0))
                for ref in z.references
            ]
            if not self.paused and z.target_linked:
                reported = self.sync[zid].observe(inp.get("target"), now, online=wall_online)
                c.state.target = max(z.min_target, min(z.max_target, reported))
                if reported != c.state.target:
                    self.sync[zid].target = c.state.target
                    self.sync[zid].status = "target_limited"
            if not z.target_linked:
                self.sync[zid].status = "local"
                inp["target"] = c.state.target
            detector = self.ventilation[zid]
            ended = detector.update(now, inp, z.ventilation, running=not self.paused)
            if not self.paused and self.notifications.enabled:
                if ended is not None and z.ventilation["notifications"] and self.notifications.recovery:
                    self._ventilation_notice(
                        zid,
                        {
                            "issue": "ventilation_ended",
                            "elapsed": ended,
                            "severity": "info",
                            "rule": "Lüftungssignal abgeklungen",
                        },
                    )
                for notice in detector.notices(now, z.ventilation):
                    self._ventilation_notice(zid, notice)
            for battery in inp.get("batteries", []):
                eid = battery["entity_id"]
                if not battery["low"]:
                    self.low_batteries.discard(eid)
                elif eid not in self.low_batteries and self.notifications.enabled and not self.paused:
                    self.low_batteries.add(eid)
                    self._ventilation_notice(
                        zid,
                        {
                            "issue": "battery_low",
                            "rule": "battery_low",
                            "entity_id": eid,
                            "device": battery["name"],
                            "severity": "info",
                        },
                    )
            contact = bool(z.contacts) and inp.get("contact_open") is True
            if contact:
                elapsed = now - self.contact_since.setdefault(zid, now)
                if (
                    self.notifications.enabled
                    and not self.paused
                    and elapsed >= z.contact_delay
                    and zid not in self.contact_sent
                ):
                    self.contact_sent.add(zid)
                    self._ventilation_notice(
                        zid,
                        {
                            "issue": "window_open",
                            "rule": "window_open",
                            "elapsed": elapsed,
                            "severity": "info",
                        },
                    )
            else:
                self.contact_since.pop(zid, None)
                self.contact_sent.discard(zid)
            if self.controls_allowed:
                track = z.valve_protection and c.state.enabled and bool(inp.get("actuator_online"))
                if not track or c.state.opened is not False:
                    self.exercise_due.pop(zid, None)
                elif zid not in self.exercise_due:
                    self.exercise_due[zid] = now + EXERCISE_INTERVAL
                due = not exercise_busy and zid in self.exercise_due and now >= self.exercise_due[zid]
                state = c.evaluate(
                    now,
                    wall,
                    refs,
                    summer=self.summer,
                    exercise_due=due,
                    exercise_allowed=(not z.contacts or inp.get("contact_open") is False)
                    and self.executions.get(zid, {}).get("status") != "error",
                    running=not self.paused,
                    actuator_available=bool(inp.get("actuator_online", False)),
                    local_timeout=bool(inp.get("local_timeout", True)),
                    window_hold=contact and z.contact_pause,
                    effective_target=self.effective_target(zid),
                    ventilation_hold=detector.snapshot(now, z.ventilation)["heating_paused"],
                )
                if state.exercise_until is not None:
                    exercise_busy = True
                if state.opened is not False:
                    self.exercise_due.pop(zid, None)
                elif track:
                    self.exercise_due.setdefault(zid, now + EXERCISE_INTERVAL)
            else:
                state = c.state
                state.temperature = choose_temperature(z, wall, refs)
                state.filtered = state.temperature.value
                state.reason = "monitor_only"
                state.relay = inp.get("relay")
                state.opened = (
                    (state.relay if z.polarity == "NC" else not state.relay)
                    if state.relay is not None
                    else None
                )
                self.observe_valve(zid, state.opened if inp.get("actuator_online") else None, now)
            if state.reason != self._last_reason.get(zid):
                self.event(zid, state.reason)
                self._last_reason[zid] = state.reason
            if notify and not self.paused:
                self.notify_zone(zid, last_renewed)
            hist = self.history[zid]
            sample = {
                "time": now,
                "temperature": state.temperature.value,
                "target": self.effective_target(zid),
                "filtered": state.filtered,
                "blocked": state.blocked_seconds,
                "airing": detector.active if z.ventilation["enabled"] else None,
                "fault": state.temperature.value is None or not inp.get("actuator_online"),
                "wall": inp.get("wall_reported", inp.get("wall")),
                "humidity": inp.get("humidity") if z.humidity_sensor or wall_online else None,
                "opened": (state.opened and state.exercise_until is None)
                if inp.get("actuator_online") and self.executions.get(zid, {}).get("status") != "error"
                else None,
            }
            if hist and hist[-1]["time"] == now:
                hist[-1] = sample
            else:
                hist.append(sample)

    def observe_valve(self, zid, opened, now, deadline=None):
        if not self.simulation:
            self.valve_statistics[zid].observe(opened, now, deadline)
            self.mirror_statistics(zid)

    def _ventilation_notice(self, zid, notice):
        self.event(zid, notice["issue"], "info")
        self.events[0]["notification"] = notice
        self.outbox.append({"zone_id": zid, **notice})

    def ventilation_snapshot(self, zid):
        result = self.ventilation[zid].snapshot(self.now, self.zones[zid].ventilation)
        result["pause_requested"] = result["heating_paused"] and self.controls_allowed
        result["heating_paused"] = (
            result["pause_requested"]
            and self.controllers[zid].state.opened is False
            and self.executions.get(zid, {}).get("status") != "error"
        )
        return result

    def mirror_statistics(self, zid):
        stats, state = self.valve_statistics[zid], self.controllers[zid].state
        state.heating_seconds, state.cycles = stats.heating_seconds, stats.cycles

    def zone_issues(self, zid):
        state, inp = self.controllers[zid].state, self.inputs[zid]
        issues = set()
        if state.temperature.issue:
            issues.add(state.temperature.issue)
        if not inp.get("actuator_online", False) or self.executions.get(zid, {}).get("status") == "error":
            issues.add("actuator_unavailable")
        if self.sync[zid].status not in (
            "initializing",
            "synchronized",
            "device_changed",
            "pending",
            "local",
        ):
            issues.add("sync_error")
        return issues

    def notify_zone(self, zid, last_renewed):
        inp = self.inputs[zid]
        issues = self.zone_issues(zid)
        if not inp.get("local_timeout", True):
            self._fault_lease_start.pop(zid, None)
        elif issues & {"no_temperature", "actuator_unavailable"}:
            if zid not in self._fault_lease_start and last_renewed is not None:
                self._fault_lease_start[zid] = last_renewed
        else:
            self._fault_lease_start.pop(zid, None)
        for message in self.policy.evaluate(
            zid,
            issues,
            self.now,
            self.notifications,
            lease_started_at=self._fault_lease_start.get(zid),
            lease_seconds=self.zones[zid].lease_seconds,
        ):
            self.event(zid, "notification", message["severity"])
            self.events[0]["notification"] = message
            self.outbox.append({"zone_id": zid, **message})

    def advance(self, seconds: Any) -> None:
        if not self.simulation:
            raise ValidationError("simulation_only")
        seconds = finite(seconds, 0, 604800, "seconds")
        end = self.now + seconds
        # Execute every minute; no lease renewal is skipped by a large time jump.
        while self.now < end:
            self.tick(min(end, self.now + 60))
        if seconds == 0:
            self.tick(self.now)

    @property
    def heat_demand(self):
        if not self.controls_allowed:
            return None
        if self.summer or self.paused:
            return False
        return any(
            c.state.enabled
            and c.state.opened is True
            and c.state.reason in ("heating", "minimum_on")
            and self.inputs[zid].get("actuator_online")
            and self.executions.get(zid, {}).get("status") != "error"
            for zid, c in self.controllers.items()
        )

    def snapshot(self) -> dict:
        return {
            "version": VERSION,
            "simulation": self.simulation,
            "hardware_writes": self.control,
            "heat_demand": self.heat_demand,
            "controls_allowed": self.controls_allowed,
            "mode": "simulation" if self.simulation else "control" if self.control else "monitor",
            "configuration": self.export(),
            "summer": self.summer,
            "paused": self.paused,
            "now": self.now,
            "revision": self.revision,
            "notifications": asdict(self.notifications),
            "zones": [
                {
                    "config": z.to_dict(),
                    "state": self.controllers[zid].snapshot(self.now),
                    "effective_target": self.effective_target(zid),
                    "exercise_in": max(0, self.exercise_due[zid] - self.now)
                    if zid in self.exercise_due
                    else None,
                    "sync": asdict(self.sync[zid]),
                    "execution": self.executions.get(zid),
                    "calibration": self.calibrations[zid].status if zid in self.calibrations else None,
                    "ventilation": self.ventilation_snapshot(zid),
                    "inputs": self.inputs[zid],
                    "history": list(self.history[zid])[-1441:] if self.simulation else [],
                }
                for zid, z in self.zones.items()
            ],
            "events": list(self.events),
            "hardware_checks": dict(PROJECT_HARDWARE_CHECKS),
        }
