"""Notification policy; dispatch and destinations belong to the HA adapter."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from .core import ValidationError, boolean, finite, text

ISSUES = ("reference_partial", "reference_fallback", "no_temperature", "actuator_unavailable", "sync_error")


def default_rules() -> list[dict]:
    return [
        {
            "id": "info",
            "name": "Information",
            "after": 900,
            "issues": ["reference_partial", "reference_fallback"],
            "enabled": True,
        },
        {
            "id": "warning",
            "name": "Störung",
            "after": 900,
            "issues": ["no_temperature", "actuator_unavailable", "sync_error"],
            "enabled": True,
        },
        {
            "id": "reminder",
            "name": "Erinnerung",
            "after": 21600,
            "issues": ["no_temperature", "actuator_unavailable"],
            "enabled": True,
        },
        {
            "id": "critical",
            "name": "Heizfreigabe läuft bald ab",
            "after": 82800,
            "issues": ["no_temperature", "actuator_unavailable"],
            "enabled": True,
            "clock": "lease",
        },
        {
            "id": "expiry",
            "name": "Heizfreigabe abgelaufen",
            "after": 86400,
            "issues": ["no_temperature", "actuator_unavailable"],
            "enabled": True,
            "clock": "lease",
        },
    ]


@dataclass
class NotificationConfig:
    enabled: bool = True
    recovery: bool = True
    targets: list[str] = field(default_factory=list)
    rules: list[dict] = field(default_factory=default_rules)

    @classmethod
    def parse(cls, data: Any) -> NotificationConfig:
        if not isinstance(data, dict) or set(data) - {"enabled", "recovery", "targets", "rules"}:
            raise ValidationError("notification_config")
        raw = {**asdict(cls()), **data}
        boolean(raw["enabled"], "enabled")
        boolean(raw["recovery"], "recovery")
        if not isinstance(raw["targets"], list) or len(raw["targets"]) > 20:
            raise ValidationError("targets")
        import re

        for target in raw["targets"]:
            if not isinstance(target, str) or not re.fullmatch(r"notify\.[a-z0-9_]+", target):
                raise ValidationError("targets")
        if len(raw["targets"]) != len(set(raw["targets"])):
            raise ValidationError("targets")
        if not isinstance(raw["rules"], list) or len(raw["rules"]) > 30:
            raise ValidationError("rules")
        seen = set()
        clean = []
        for rule in raw["rules"]:
            required = {"id", "name", "after", "issues", "enabled"}
            if (
                not isinstance(rule, dict)
                or not required <= set(rule)
                or set(rule) - (required | {"zones", "clock"})
            ):
                raise ValidationError("rule")
            rid = text(rule["id"], "rule_id", 64)
            if rid in seen:
                raise ValidationError("duplicate_rule")
            seen.add(rid)
            issues = rule["issues"]
            if not isinstance(issues, list) or not issues or any(i not in ISSUES for i in issues):
                raise ValidationError("rule_issues")
            zones = rule.get("zones", [])
            if not isinstance(zones, list) or len(zones) > 100 or any(not isinstance(z, str) for z in zones):
                raise ValidationError("rule_zones")
            clock = rule.get("clock", "fault")
            if clock not in ("fault", "lease"):
                raise ValidationError("rule_clock")
            clean.append(
                {
                    "id": rid,
                    "name": text(rule["name"], "rule_name"),
                    "after": finite(rule["after"], 0, 604800, "rule_after"),
                    "issues": list(dict.fromkeys(issues)),
                    "enabled": boolean(rule["enabled"], "rule_enabled"),
                    "zones": list(dict.fromkeys(zones)),
                    "clock": clock,
                }
            )
        raw["rules"] = clean
        return cls(**raw)


class NotificationPolicy:
    def __init__(self):
        self.active: dict[tuple[str, str], float] = {}
        self.sent: set[tuple[str, str, str]] = set()

    def evaluate(
        self,
        zone: str,
        issues: set[str],
        now: float,
        config: NotificationConfig,
        *,
        lease_started_at: float | None = None,
        lease_seconds: float = 86400,
    ) -> list[dict]:
        events = []
        for key in list(self.active):
            if key[0] == zone and key[1] not in issues:
                del self.active[key]
                was_sent = any(s[:2] == key for s in self.sent)
                self.sent = {s for s in self.sent if s[:2] != key}
                if config.enabled and config.recovery and was_sent:
                    events.append({"issue": key[1], "rule": "recovery", "severity": "info"})
        for issue in sorted(issues):
            key = (zone, issue)
            self.active.setdefault(key, now)
            if not config.enabled:
                continue
            for rule in config.rules:
                token = (zone, issue, rule["id"])
                started = lease_started_at if rule.get("clock") == "lease" else self.active[key]
                delay = rule["after"]
                if rule.get("clock") == "lease":
                    if rule["id"] == "critical" and delay == 82800:
                        delay = lease_seconds - min(3600, lease_seconds / 10)
                        if started is not None and now - started >= lease_seconds:
                            continue
                    elif rule["id"] == "expiry" and delay == 86400:
                        delay = lease_seconds
                if (
                    rule["enabled"]
                    and issue in rule["issues"]
                    and (not rule.get("zones") or zone in rule["zones"])
                    and started is not None
                    and token not in self.sent
                    and now - started >= delay
                ):
                    self.sent.add(token)
                    events.append(
                        {
                            "issue": issue,
                            "rule": rule["name"],
                            "severity": "info" if issue.startswith("reference_") else "alarm",
                        }
                    )
        return events

    def remove_zone(self, zone: str) -> None:
        self.active = {k: v for k, v in self.active.items() if k[0] != zone}
        self.sent = {k for k in self.sent if k[0] != zone}
