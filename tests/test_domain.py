"""Behavior tests, not hardware or full Home Assistant runtime tests."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from domain_loader import load

core = load("core")
Controller, Reading, ZoneConfig = core.Controller, core.Reading, core.ZoneConfig
ValidationError = core.ValidationError
Engine = load("engine").Engine
SetpointSync = load("synchronization").SetpointSync
NotificationConfig = load("notifications").NotificationConfig
NotificationPolicy = load("notifications").NotificationPolicy


def zone(**kwargs):
    return ZoneConfig.parse({"id": "test", "name": "Test", "smoothing": 0, **kwargs}, simulation=True)


class ConfigurationTests(unittest.TestCase):
    def test_defaults_match_agreement(self):
        z = zone()
        self.assertEqual((z.min_on, z.min_off, z.lease_seconds, z.renew_seconds), (3600, 1800, 86400, 300))

    def test_rejects_nonfinite_and_bool(self):
        for v in (float("nan"), float("inf"), True, "bad"):
            with self.subTest(v=v), self.assertRaises(ValidationError):
                zone(manual_offset=v)

    def test_rejects_invalid_ranges_and_unknown_fields(self):
        for data in (
            {"polarity": "maybe"},
            {"lease_seconds": 30},
            {"min_on": -1},
            {"min_target": 30, "max_target": 20},
            {"renew_seconds": 3600, "lease_seconds": 600},
            {"temperature_mode": "references"},
            {"target_step": 0.3},
            {"armed": True},
        ):
            with self.subTest(data=data), self.assertRaises(ValidationError):
                zone(**data)

    def test_monitor_requires_entity_assignments(self):
        with self.assertRaises(ValidationError):
            ZoneConfig.parse({"id": "x", "name": "X"}, simulation=False)

    def test_duplicates_prevented(self):
        e = Engine(simulation=True)
        e.put_zone({"id": "one", "name": "One", "actuator": "switch.actor", "thermostat": "climate.wall"})
        for data in (
            {"id": "two", "name": "Two", "actuator": "switch.actor"},
            {"id": "two", "name": "Two", "thermostat": "climate.wall"},
        ):
            with self.subTest(data=data), self.assertRaises(ValidationError):
                e.put_zone(data)

    def test_bad_reference_and_id(self):
        for data in (
            {"references": ["switch.bad"]},
            {"id": "../escape"},
            {"references": ["sensor.a", "sensor.a"]},
        ):
            with self.subTest(data=data), self.assertRaises(ValidationError):
                zone(**data)


class TemperatureTests(unittest.TestCase):
    def test_manual_offset(self):
        t = core.choose_temperature(zone(manual_offset=-1.5), Reading(23), [])
        self.assertEqual(t.value, 21.5)

    def test_reference_mean(self):
        t = core.choose_temperature(
            zone(temperature_mode="references", references=["sensor.a", "sensor.b"]),
            Reading(25),
            [Reading(21.2), Reading(21.6)],
        )
        self.assertAlmostEqual(t.value, 21.4)
        self.assertIsNone(t.severity)

    def test_partial_reference_is_information(self):
        t = core.choose_temperature(
            zone(temperature_mode="references", references=["sensor.a", "sensor.b"]),
            Reading(25),
            [Reading(None), Reading(21.6)],
        )
        self.assertEqual((t.value, t.severity, t.source), (21.6, "info", "references"))

    def test_all_reference_failure_falls_back_with_offset(self):
        t = core.choose_temperature(
            zone(temperature_mode="references", references=["sensor.a"], fallback_offset=-1.5),
            Reading(23),
            [Reading(None)],
        )
        self.assertEqual((t.value, t.severity, t.source), (21.5, "info", "fallback"))

    def test_zero_fallback_offset(self):
        t = core.choose_temperature(
            zone(temperature_mode="references", references=["sensor.a"]), Reading(23), [Reading(None)]
        )
        self.assertEqual(t.value, 23)

    def test_alarm_only_when_no_temperature_remains(self):
        t = core.choose_temperature(
            zone(temperature_mode="references", references=["sensor.a"]), Reading(None), [Reading(None)]
        )
        self.assertEqual((t.value, t.severity, t.issue), (None, "alarm", "no_temperature"))

    def test_external_reference_works_when_wall_offline(self):
        t = core.choose_temperature(
            zone(temperature_mode="references", references=["sensor.a"]),
            Reading(21, available=False),
            [Reading(20)],
        )
        self.assertEqual(t.value, 20)

    def test_stale_nan_future_and_impossible_readings(self):
        for reading in (
            Reading(20, age=1900),
            Reading(float("nan")),
            Reading(100),
            Reading(20, age=-100),
            Reading(True),
        ):
            with self.subTest(reading=reading):
                self.assertFalse(reading.valid(1800))


class RegulationTests(unittest.TestCase):
    def test_manual_off_on_reopens_immediately_for_nc_no_and_keeps_minimum_on(self):
        for polarity in ("NC", "NO"):
            with self.subTest(polarity=polarity):
                c = Controller(zone(polarity=polarity, min_on=600, min_off=1800))
                c.evaluate(0, Reading(19), [])
                c.set_enabled(False)
                c.evaluate(10, Reading(19), [])
                self.assertFalse(c.state.opened)
                c.set_enabled(True)
                s = c.evaluate(11, Reading(19), [])
                self.assertTrue(s.opened)
                self.assertEqual(s.relay, polarity == "NC")
                self.assertEqual((s.last_transition, s.blocked_seconds), (11, 0))
                self.assertFalse(s.manual_reopen_pending)
                self.assertTrue(c.evaluate(12, Reading(25), []).opened)
                self.assertEqual(c.state.blocked_seconds, 599)

    def test_manual_reopen_is_one_shot_and_repeated_on_does_not_skip_automatic_dwell(self):
        c = Controller(zone(min_on=0, min_off=1800))
        c.evaluate(0, Reading(19), [])
        c.set_enabled(False)
        c.evaluate(10, Reading(19), [])
        c.set_enabled(True)
        c.evaluate(11, Reading(19), [])
        c.evaluate(12, Reading(25), [])
        c.set_enabled(True)
        self.assertFalse(c.evaluate(13, Reading(19), []).opened)
        self.assertEqual(c.state.blocked_seconds, 1799)

    def test_manual_reopen_needs_heat_and_valid_temperature_and_actuator(self):
        c = Controller(zone(min_on=0, min_off=1800))
        c.evaluate(0, Reading(19), [])
        c.set_enabled(False)
        c.evaluate(10, Reading(19), [])
        c.set_enabled(True)
        self.assertFalse(c.evaluate(11, Reading(25), []).opened)
        self.assertFalse(c.evaluate(12, Reading(None), []).opened)
        self.assertFalse(c.evaluate(13, Reading(19), [], actuator_available=False).opened)
        self.assertTrue(c.evaluate(14, Reading(19), []).opened)

    def test_other_holds_cancel_manual_reopen_and_keep_their_closed_dwell(self):
        for hold in ({"summer": True}, {"ventilation_hold": True}, {"running": False}):
            with self.subTest(hold=hold):
                c = Controller(zone(min_on=0, min_off=1800))
                c.evaluate(0, Reading(19), [])
                c.set_enabled(False)
                c.evaluate(10, Reading(19), [])
                c.set_enabled(True)
                self.assertFalse(c.evaluate(11, Reading(19), [], **hold).opened)
                self.assertFalse(c.state.manual_reopen_pending)
                self.assertFalse(c.evaluate(12, Reading(19), []).opened)
                self.assertEqual(c.state.reason, "minimum_off")

    def test_toggle_without_a_closed_period_does_not_release_a_later_automatic_dwell(self):
        c = Controller(zone(min_on=0, min_off=1800))
        c.evaluate(0, Reading(19), [])
        c.set_enabled(False)
        c.set_enabled(True)
        c.evaluate(10, Reading(25), [])
        self.assertFalse(c.evaluate(11, Reading(19), []).opened)
        self.assertEqual(c.state.reason, "minimum_off")

    def test_heating_and_hysteresis(self):
        c = Controller(zone())
        self.assertTrue(c.evaluate(0, Reading(20), []).opened)
        self.assertTrue(c.evaluate(3600, Reading(21), []).opened)
        self.assertFalse(c.evaluate(3660, Reading(21.3), []).opened)

    def test_minimum_on(self):
        c = Controller(zone())
        c.evaluate(0, Reading(20), [])
        s = c.evaluate(1200, Reading(23), [])
        self.assertTrue(s.opened)
        self.assertEqual(s.blocked_seconds, 2400)
        self.assertFalse(c.evaluate(3600, Reading(23), []).opened)

    def test_minimum_off(self):
        c = Controller(zone())
        c.evaluate(0, Reading(20), [])
        c.evaluate(3600, Reading(23), [])
        self.assertFalse(c.evaluate(4000, Reading(19), []).opened)
        self.assertTrue(c.evaluate(5400, Reading(19), []).opened)

    def test_summer_bypasses_minimum_on(self):
        c = Controller(zone())
        c.evaluate(0, Reading(20), [])
        self.assertFalse(c.evaluate(1, Reading(20), [], summer=True).opened)

    def test_disabling_bypasses_minimum_on(self):
        c = Controller(zone())
        c.evaluate(0, Reading(20), [])
        c.state.enabled = False
        self.assertFalse(c.evaluate(1, Reading(20), []).opened)

    def test_polarity_nc_no(self):
        for polarity in ("NC", "NO"):
            c = Controller(zone(polarity=polarity))
            s = c.evaluate(0, Reading(20), [])
            self.assertEqual(s.relay, polarity == "NC")
            s = c.evaluate(1, Reading(20), [], summer=True)
            self.assertEqual(s.relay, polarity == "NO")

    def test_lease_renews_only_on_successful_regulation(self):
        c = Controller(zone())
        c.evaluate(0, Reading(20), [])
        self.assertEqual(c.state.lease_deadline, 86400)
        c.evaluate(300, Reading(20), [])
        self.assertEqual(c.state.lease_deadline, 86700)
        c.evaluate(600, Reading(None), [])
        self.assertEqual(c.state.lease_deadline, 86700)
        c.evaluate(900, Reading(20), [], actuator_available=False)
        self.assertEqual(c.state.lease_deadline, 86700)

    def test_paused_controller_cannot_extend_lease(self):
        c = Controller(zone())
        c.evaluate(0, Reading(20), [])
        self.assertTrue(c.evaluate(86399, Reading(20), [], running=False).opened)
        self.assertFalse(c.evaluate(86400, Reading(20), [], running=False).opened)
        self.assertEqual(c.state.reason, "lease_expired")
        self.assertEqual(c.evaluate(86500, Reading(20), [], running=False).reason, "lease_expired")

    def test_missing_temperature_expires(self):
        c = Controller(zone())
        c.evaluate(0, Reading(20), [])
        self.assertTrue(c.evaluate(86399, Reading(None), []).opened)
        self.assertFalse(c.evaluate(86400, Reading(None), []).opened)

    def test_reference_fallback_continues_lease(self):
        c = Controller(zone(temperature_mode="references", references=["sensor.a"], fallback_offset=-1))
        c.evaluate(0, Reading(21), [Reading(20)])
        c.evaluate(300, Reading(21), [Reading(None)])
        self.assertEqual(c.state.lease_deadline, 86700)
        self.assertEqual(c.state.temperature.source, "fallback")

    def test_long_gap_counts_heating_only_until_expiry(self):
        c = Controller(zone())
        c.evaluate(0, Reading(20), [])
        c.evaluate(200000, Reading(None), [], running=False)
        self.assertEqual(c.state.heating_seconds, 86400)

    def test_source_change_resets_filter(self):
        c = Controller(zone(temperature_mode="references", references=["sensor.a"], smoothing=600))
        c.evaluate(0, Reading(23), [Reading(20)])
        c.evaluate(60, Reading(23), [Reading(None)])
        self.assertEqual(c.state.filtered, 23)

    def test_target_step_and_validation(self):
        c = Controller(zone())
        self.assertEqual(c.set_target(22.4), 22.5)
        self.assertEqual(Controller(zone(target_step=1)).set_target(22.5), 23)
        with self.assertRaises(ValidationError):
            c.set_target(99)

    def test_actuator_recovery_does_not_reuse_old_filtered_temperature(self):
        c = Controller(zone(smoothing=600))
        c.evaluate(0, Reading(20), [])
        c.evaluate(100, Reading(24), [], actuator_available=False)
        self.assertIsNone(c.state.filtered)
        c.evaluate(4000, Reading(24), [])
        self.assertEqual(c.state.filtered, 24)
        self.assertFalse(c.state.opened)


class SynchronizationTests(unittest.TestCase):
    def test_wall_change_is_adopted(self):
        sync = SetpointSync()
        self.assertEqual(sync.observe(23, 0, online=True), 23)

    def test_ack_does_not_create_echo(self):
        sync = SetpointSync()
        sync.observe(21, 0, online=True)
        sync.request(22, 21, 1, online=True)
        self.assertEqual(sync.observe(21, 2, online=True), 21)
        self.assertEqual(sync.observe(22, 3, online=True), 22)
        self.assertIsNone(sync.pending)

    def test_new_wall_edit_wins_over_pending_command(self):
        sync = SetpointSync()
        sync.request(22, 21, 0, online=True)
        self.assertEqual(sync.observe(23, 1, online=True), 23)
        self.assertEqual(sync.status, "device_changed")

    def test_offline_commands_are_not_queued(self):
        sync = SetpointSync()
        with self.assertRaises(ValidationError):
            sync.request(22, 21, 0, online=False)
        self.assertIsNone(sync.pending)

    def test_timeout(self):
        sync = SetpointSync()
        sync.request(22, 21, 0, online=True)
        self.assertEqual(sync.observe(21, 16, online=True), 21)
        self.assertEqual(sync.status, "not_confirmed")

    def test_disconnect_cancels_pending_and_reconnect_adopts_wall(self):
        sync = SetpointSync()
        sync.request(22, 21, 0, online=True)
        sync.observe(None, 1, online=False)
        self.assertIsNone(sync.pending)
        self.assertEqual(sync.observe(24, 30, online=True), 24)

    def test_unchanged_old_value_does_not_clear_a_failed_request(self):
        sync = SetpointSync()
        sync.request(23, 21, 0, online=True)
        sync.observe(21, 15, online=True)
        sync.observe(21, 45, online=True)
        self.assertEqual(sync.status, "not_confirmed")
        self.assertEqual(sync.failed_target, 23)
        self.assertEqual(sync.target, 21)
        # A late device acknowledgement resolves the error without a write.
        sync.observe(23, 46, online=True)
        self.assertEqual(sync.status, "synchronized")
        self.assertIsNone(sync.failed_target)

    def test_explicit_retry_replaces_failure_and_still_requires_confirmation(self):
        sync = SetpointSync()
        sync.request(23, 21, 0, online=True)
        sync.fail("not_confirmed")
        sync.request(24, 21, 40, online=True)
        self.assertIsNone(sync.failed_target)
        self.assertEqual(sync.observe(21, 41, online=True), 21)
        self.assertEqual(sync.observe(24, 42, online=True), 24)


class NotificationTests(unittest.TestCase):
    def test_no_lease_expiry_notification_without_prior_heating(self):
        p = NotificationPolicy()
        c = NotificationConfig()
        p.evaluate("a", {"no_temperature"}, 0, c)
        messages = p.evaluate("a", {"no_temperature"}, 86400, c)
        self.assertFalse(
            any(m["rule"] in ("Heizfreigabe läuft bald ab", "Heizfreigabe abgelaufen") for m in messages)
        )

    def test_lease_rules_use_last_grant_not_fault_start(self):
        p = NotificationPolicy()
        c = NotificationConfig()
        p.evaluate("a", {"no_temperature"}, 200, c, lease_started_at=0)
        messages = p.evaluate("a", {"no_temperature"}, 82800, c, lease_started_at=0)
        self.assertTrue(any(m["rule"] == "Heizfreigabe läuft bald ab" for m in messages))

    def test_rule_zone_scope(self):
        p = NotificationPolicy()
        c = NotificationConfig.parse(
            {
                "rules": [
                    {
                        "id": "custom",
                        "name": "Only A",
                        "enabled": True,
                        "after": 0,
                        "issues": ["no_temperature"],
                        "zones": ["a"],
                    }
                ]
            }
        )
        self.assertEqual(len(p.evaluate("a", {"no_temperature"}, 0, c)), 1)
        self.assertEqual(p.evaluate("b", {"no_temperature"}, 0, c), [])

    def test_escalation_and_deduplication(self):
        p = NotificationPolicy()
        c = NotificationConfig()
        self.assertEqual(p.evaluate("a", {"no_temperature"}, 0, c), [])
        self.assertEqual(len(p.evaluate("a", {"no_temperature"}, 900, c)), 1)
        self.assertEqual(p.evaluate("a", {"no_temperature"}, 901, c), [])
        self.assertEqual(len(p.evaluate("a", {"no_temperature"}, 21600, c)), 1)

    def test_recovery_once(self):
        p = NotificationPolicy()
        c = NotificationConfig()
        p.evaluate("a", {"no_temperature"}, 0, c)
        p.evaluate("a", {"no_temperature"}, 900, c)
        self.assertEqual(p.evaluate("a", set(), 1000, c)[0]["rule"], "recovery")
        self.assertEqual(p.evaluate("a", set(), 1001, c), [])

    def test_notifications_off_does_not_change_control(self):
        e = Engine(simulation=True)
        e.put_zone({"id": "a", "name": "A", "smoothing": 0})
        e.notifications.enabled = False
        e.inputs["a"]["wall"] = 20
        e.tick(0)
        e.advance(3600)
        self.assertTrue(e.controllers["a"].state.opened)
        self.assertGreater(e.controllers["a"].state.lease_deadline, 86400)

    def test_fallback_not_escalated_as_alarm(self):
        p = NotificationPolicy()
        c = NotificationConfig()
        p.evaluate("a", {"reference_fallback"}, 0, c)
        out = p.evaluate("a", {"reference_fallback"}, 86400, c)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["severity"], "info")

    def test_arbitrary_notification_services_rejected(self):
        for value in ("shell_command.run", "notify.foo;bad", "homeassistant.restart"):
            with self.assertRaises(ValidationError):
                NotificationConfig.parse({"targets": [value]})


class EngineTests(unittest.TestCase):
    def test_manual_reopen_is_not_replayed_from_saved_preferences(self):
        e = Engine(simulation=True)
        e.put_zone({"id": "a", "name": "A"})
        e.set_enabled("a", False)
        e.tick(1)
        e.set_enabled("a", True)
        self.assertTrue(e.controllers["a"].state.manual_reopen_pending)
        exported = e.export()
        e.restore(exported)
        self.assertTrue(e.controllers["a"].state.enabled)
        self.assertFalse(e.controllers["a"].state.manual_reopen_pending)

    def test_history_does_not_confirm_valve_state_while_actuator_is_unavailable(self):
        e = Engine(simulation=True)
        e.put_zone({"id": "a", "name": "A", "smoothing": 0, "min_off": 0})
        e.simulated_input("a", {"wall": 19})
        e.tick(1)
        self.assertTrue(e.history["a"][-1]["opened"])
        e.simulated_input("a", {"actuator_online": False})
        e.tick(2)
        self.assertIsNone(e.history["a"][-1]["opened"])
        e.simulated_input("a", {"actuator_online": True})
        e.tick(3)
        self.assertTrue(e.history["a"][-1]["opened"])

    def test_starts_empty(self):
        e = Engine(simulation=True)
        self.assertEqual(e.snapshot()["zones"], [])

    def test_independent_dynamic_zones(self):
        e = Engine(simulation=True)
        for i in range(7):
            e.put_zone({"id": f"z{i}", "name": f"Zone {i}", "smoothing": 0})
        e.inputs["z0"]["wall"] = 19
        e.inputs["z1"]["wall"] = 24
        e.tick(0)
        self.assertTrue(e.controllers["z0"].state.opened)
        self.assertFalse(e.controllers["z1"].state.opened)
        self.assertEqual(len(e.snapshot()["zones"]), 7)

    def test_restore_does_not_restore_heating_or_lease(self):
        e = Engine(simulation=True)
        e.put_zone({"id": "a", "name": "A"})
        e.set_target("a", 23)
        e.tick(0)
        self.assertTrue(e.controllers["a"].state.opened)
        restored = Engine(simulation=True)
        restored.restore(json.loads(json.dumps(e.export())))
        self.assertFalse(restored.controllers["a"].state.opened)
        self.assertIsNone(restored.controllers["a"].state.lease_deadline)
        self.assertEqual(restored.controllers["a"].state.target, 23)

    def test_unknown_storage_schema_rejected(self):
        with self.assertRaises(ValidationError):
            Engine(simulation=True).restore({"schema": 999})

    def test_no_real_commands_in_monitor_mode(self):
        e = Engine(simulation=False)
        e.put_zone({"id": "a", "name": "A", "thermostat": "climate.st", "actuator": "switch.pm"})
        for action in (
            lambda: e.set_target("a", 23),
            lambda: e.set_enabled("a", True),
            lambda: e.advance(100),
            lambda: e.simulated_input("a", {}),
        ):
            with self.assertRaises(ValidationError):
                action()

    def test_hardware_lock_is_not_configurable(self):
        e = Engine(simulation=True)
        self.assertFalse(e.snapshot()["hardware_writes"])
        for data in (
            {"id": "a", "name": "A", "hardware_writes": True},
            {"id": "a", "name": "A", "armed": True},
        ):
            with self.assertRaises(ValidationError):
                e.put_zone(data)

    def test_simulation_pause_local_shutdown_and_recovery(self):
        e = Engine(simulation=True)
        e.put_zone({"id": "a", "name": "A", "smoothing": 0})
        e.inputs["a"]["wall"] = 19
        e.tick(0)
        e.paused = True
        e.advance(86400)
        self.assertFalse(e.controllers["a"].state.opened)
        e.paused = False
        e.advance(1800)
        self.assertTrue(e.controllers["a"].state.opened)

    def test_reference_return_replaces_fallback(self):
        e = Engine(simulation=True)
        e.put_zone(
            {
                "id": "a",
                "name": "A",
                "temperature_mode": "references",
                "references": ["sensor.a"],
                "fallback_offset": -1.5,
                "smoothing": 0,
            }
        )
        e.simulated_input("a", {"wall": 23, "references": {"sensor.a": None}})
        e.tick(0)
        self.assertEqual(e.controllers["a"].state.temperature.value, 21.5)
        e.simulated_input("a", {"references": {"sensor.a": 20}})
        e.tick(60)
        self.assertEqual(e.controllers["a"].state.temperature.value, 20)

    def test_delete_active_zone_requires_disabling(self):
        e = Engine(simulation=True)
        e.put_zone({"id": "a", "name": "A"})
        e.inputs["a"]["wall"] = 19
        e.tick(0)
        with self.assertRaises(ValidationError):
            e.remove_zone("a")
        e.set_enabled("a", False)
        e.tick(1)
        e.remove_zone("a")
        self.assertFalse(e.zones)

    def test_time_cannot_go_backwards(self):
        e = Engine(simulation=True)
        e.tick(100)
        with self.assertRaises(ValidationError):
            e.tick(50)

    def test_snapshot_is_json_serializable(self):
        e = Engine(simulation=True)
        e.put_zone({"id": "a", "name": "A"})
        e.tick(0)
        json.dumps(e.snapshot(), allow_nan=False)


if __name__ == "__main__":
    unittest.main()
