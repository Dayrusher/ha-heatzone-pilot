"""Exercise real control code against independent emulated Shelly firmware."""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from device_emulator import CheckedTransport, DeviceEmulator
from domain_loader import load

core, hardware = load("core"), load("hardware")
Engine, ActiveRunner = load("engine").Engine, load("active").ActiveRunner


def config(**values):
    return core.ZoneConfig.parse(
        {
            "id": "a",
            "name": "A",
            "thermostat": "climate.wall",
            "actuator": "switch.actor",
            "smoothing": 0,
            **values,
        },
        simulation=False,
    )


class ProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def test_unprotected_software_reboot_reproduces_lost_one_shot(self):
        fake = DeviceEmulator()
        await fake.call("switch.actor", "Switch.Set", {"on": True, "toggle_after": 20})
        fake.reboot()
        fake.advance(100)
        self.assertTrue(fake.relay)
        self.assertIsNone(fake.deadline)

    async def test_persistent_timer_closes_after_software_reboot_without_ha(self):
        for polarity in ("NC", "NO"):
            with self.subTest(polarity=polarity):
                fake = DeviceEmulator(polarity=polarity)
                protocol = hardware.ShellyProtocol(CheckedTransport(fake, hardware.DeviceError))
                cfg = config(polarity=polarity, lease_seconds=600, renew_seconds=60)
                await protocol.prepare(cfg)
                await protocol.set_valve(cfg, True)
                fake.advance(590)
                transitions = fake.transitions
                before_reboot = len(fake.calls)
                fake.reboot()
                self.assertEqual(fake.transitions, transitions)
                self.assertEqual((await protocol.actor_status(cfg)).remaining, 600)
                fake.advance(599)
                self.assertTrue((await protocol.actor_status(cfg)).opened)
                fake.advance(1)
                self.assertFalse((await protocol.actor_status(cfg)).opened)
                self.assertFalse(any(c[1] == "Switch.Set" for c in fake.calls[before_reboot:]))

    async def test_persistent_timer_is_not_rewritten_on_each_poll(self):
        fake = DeviceEmulator()
        fake.actor_config["auto_on_delay"] = 42  # unused delay stays untouched
        protocol = hardware.ShellyProtocol(CheckedTransport(fake, hardware.DeviceError))
        await protocol.prepare(config(lease_seconds=600, renew_seconds=60))
        await protocol.prepare(config(lease_seconds=600, renew_seconds=60))
        self.assertEqual(sum(c[1] == "Switch.SetConfig" for c in fake.calls), 1)
        self.assertEqual(fake.actor_config["auto_on_delay"], 42)
        await protocol.prepare(config(lease_seconds=900, renew_seconds=60))
        self.assertEqual(fake.actor_config["auto_off_delay"], 900)
        self.assertEqual(sum(c[1] == "Switch.SetConfig" for c in fake.calls), 2)

    async def test_legacy_offset_anchor_migrates_without_using_corrected_offset(self):
        fake = DeviceEmulator(offset=-2)
        original = {"schema": 1, "baseline": 1}
        fake.kvs[hardware.LEGACY_OFFSET_BASE_KEY] = original.copy()
        protocol = hardware.ShellyProtocol(CheckedTransport(fake, hardware.DeviceError))
        self.assertEqual(await protocol.calibration_baseline(config(), -2), 1)
        self.assertEqual(fake.kvs[hardware.OFFSET_BASE_KEY], original)
        self.assertEqual(fake.kvs[hardware.LEGACY_OFFSET_BASE_KEY], original)
        self.assertEqual(await protocol.calibration_baseline(config(), -3), 1)
        self.assertEqual(sum(c[1] == "KVS.Set" for c in fake.calls), 1)

    async def test_invalid_new_or_legacy_anchor_is_never_overwritten(self):
        for key in (hardware.OFFSET_BASE_KEY, hardware.LEGACY_OFFSET_BASE_KEY):
            for value in ({"schema": 999}, {"schema": 1, "baseline": 99}):
                with self.subTest(key=key, value=value):
                    fake = DeviceEmulator()
                    fake.kvs[key] = value.copy()
                    protocol = hardware.ShellyProtocol(CheckedTransport(fake, hardware.DeviceError))
                    with self.assertRaises(core.ValidationError):
                        await protocol.calibration_baseline(config(), 0)
                    self.assertFalse(any(c[1] == "KVS.Set" for c in fake.calls))

    async def test_malformed_status_and_missing_clock_never_confirm_a_lease(self):
        for bad in (
            None,
            {"switch:0": [], "sys": {}},
            {
                "switch:0": {"output": True, "timer_duration": 86400, "timer_started_at": 1700000000},
                "sys": {"unixtime": None},
            },
        ):
            with self.subTest(response=bad):
                fake = DeviceEmulator()
                original = fake.call

                async def damaged(entity, method, params):
                    return bad if method == "Shelly.GetStatus" else await original(entity, method, params)

                fake.call = damaged
                protocol = hardware.ShellyProtocol(CheckedTransport(fake, hardware.DeviceError))
                with self.assertRaises(hardware.DeviceError):
                    await protocol.set_valve(config(), True)
                self.assertFalse(fake.relay)

    async def test_unconfirmed_safe_configuration_never_opens_output(self):
        fake = DeviceEmulator()
        original = fake.call

        async def reject_configuration(entity, method, params):
            return (
                {"restart_required": False}
                if method == "Switch.SetConfig"
                else await original(entity, method, params)
            )

        fake.call = reject_configuration
        with self.assertRaisesRegex(hardware.DeviceError, "actuator_config_not_confirmed"):
            await hardware.ShellyProtocol(CheckedTransport(fake, hardware.DeviceError)).prepare(config())
        self.assertFalse(any(c[1] == "Switch.Set" for c in fake.calls))

    async def test_nc_and_no_use_local_timer_without_pulse_when_renewed(self):
        for polarity in ("NC", "NO"):
            with self.subTest(polarity=polarity):
                fake = DeviceEmulator(polarity=polarity)
                protocol = hardware.ShellyProtocol(CheckedTransport(fake, hardware.DeviceError))
                cfg = config(polarity=polarity)
                await protocol.prepare(cfg)
                self.assertEqual(fake.actor_config["initial_state"], "off" if polarity == "NC" else "on")
                result = await protocol.set_valve(cfg, True)
                self.assertEqual(result.remaining, 86400)
                transitions = fake.transitions
                fake.advance(300)
                await protocol.set_valve(cfg, True)
                self.assertEqual(fake.transitions, transitions)
                self.assertEqual(fake.deadline, 86700)
                fake.advance(86400)
                self.assertEqual(fake.relay, polarity == "NO")
                self.assertFalse((await protocol.actor_status(cfg)).opened)

    async def test_close_cancels_flip_back_timer_for_both_polarities(self):
        for polarity in ("NC", "NO"):
            with self.subTest(polarity=polarity):
                fake = DeviceEmulator(polarity=polarity)
                protocol = hardware.ShellyProtocol(CheckedTransport(fake, hardware.DeviceError))
                cfg = config(polarity=polarity)
                await protocol.prepare(cfg)
                await protocol.set_valve(cfg, True)
                await protocol.set_valve(cfg, False)
                fake.reboot()
                fake.advance(172800)
                self.assertIsNone(fake.deadline)
                self.assertEqual(fake.relay, polarity == "NO")

    async def test_missing_timer_is_rejected_and_closing_is_attempted(self):
        fake = DeviceEmulator()
        fake.discard_timer = True
        protocol = hardware.ShellyProtocol(CheckedTransport(fake, hardware.DeviceError))
        with self.assertRaisesRegex(hardware.DeviceError, "lease_not_confirmed"):
            await protocol.set_valve(config(), True)
        self.assertFalse(fake.relay)
        self.assertEqual(fake.calls[-1][2], {"id": 0, "on": False})

    async def test_fahrenheit_offset_is_delta_and_virtual_numbers_stay_celsius(self):
        fake = DeviceEmulator(raw=23, offset=1, unit="F")
        protocol = hardware.ShellyProtocol(CheckedTransport(fake, hardware.DeviceError))
        reading = await protocol.wall(config())
        self.assertEqual((reading["temperature"], reading["offset"]), (24, 1))
        await protocol.set_offset(config(), -1.5, "F")
        self.assertAlmostEqual(fake.offset, -1.5)


class ActiveTests(unittest.IsolatedAsyncioTestCase):
    async def test_manual_reopen_uses_confirmed_output_and_keeps_normal_minimum_off_afterwards(self):
        for polarity in ("NC", "NO"):
            fake, engine, runner, _ = self.make(
                DeviceEmulator(polarity=polarity), polarity=polarity, min_on=0, min_off=1800
            )
            await runner.cycle(0)
            engine.set_enabled("a", False)
            fake.advance(30)
            await runner.cycle(30)
            self.assertFalse(engine.controllers["a"].state.opened)
            engine.set_enabled("a", True)
            fake.advance(1)
            await runner.cycle(31)
            self.assertTrue(engine.controllers["a"].state.opened)
            self.assertEqual(engine.executions["a"]["status"], "confirmed")
            self.assertFalse(engine.controllers["a"].state.manual_reopen_pending)
            fake.raw = 25
            fake.advance(1)
            await runner.cycle(32)
            fake.raw = 19
            fake.advance(1)
            await runner.cycle(33)
            self.assertFalse(engine.controllers["a"].state.opened)
            self.assertEqual(engine.controllers["a"].state.reason, "minimum_off")

    async def test_failed_manual_reopen_retains_request_without_bypassing_retry_backoff(self):
        fake, engine, runner, _ = self.make(min_on=0, min_off=1800)
        await runner.cycle(0)
        engine.set_enabled("a", False)
        fake.advance(30)
        await runner.cycle(30)
        fake.discard_timer = True
        engine.set_enabled("a", True)
        fake.advance(1)
        await runner.cycle(31)
        self.assertFalse(engine.controllers["a"].state.opened)
        self.assertTrue(engine.controllers["a"].state.manual_reopen_pending)
        self.assertEqual(engine.executions["a"]["status"], "error")
        fake.discard_timer = False
        fake.advance(1)
        await runner.cycle(32)
        self.assertFalse(engine.controllers["a"].state.opened)
        retry_at = runner.faults["a"]["retry_at"]
        fake.advance(retry_at - 32)
        await runner.cycle(retry_at)
        self.assertTrue(engine.controllers["a"].state.opened)
        self.assertFalse(engine.controllers["a"].state.manual_reopen_pending)

    def make(self, fake=None, **values):
        fake = fake or DeviceEmulator()
        engine = Engine(simulation=False, control=True)
        engine.put_zone(config(**values).to_dict())
        save = AsyncMock()
        runner = ActiveRunner(engine, fake, CheckedTransport(fake, hardware.DeviceError), save)
        return fake, engine, runner, save

    async def test_adapter_exception_isolated_from_second_zone(self):
        fake, engine, runner, _ = self.make()
        engine.put_zone(config(id="b", name="B", thermostat="climate.b", actuator="switch.b").to_dict())
        read = fake.read

        def flaky(cfg):
            if cfg.id == "b":
                raise RuntimeError("unavailable adapter")
            return read(cfg)

        fake.read = flaky
        with self.assertLogs(level="ERROR"):
            await runner.cycle(0)
        self.assertTrue(engine.controllers["a"].state.opened)
        self.assertEqual(engine.executions["b"]["status"], "error")
        self.assertIsNone(engine.history["b"][-1]["opened"])

    async def test_short_exercise_device_timer_and_handover_without_pulse(self):
        for polarity in ("NC", "NO"):
            fake, engine, runner, _ = self.make(
                DeviceEmulator(polarity=polarity, raw=22), valve_protection=True, polarity=polarity
            )
            await runner.cycle(0)
            interval = 14 * 86400
            fake.advance(interval)
            await runner.cycle(interval)
            self.assertTrue(engine.controllers["a"].state.opened)
            self.assertEqual(fake.timer_duration, 300)
            self.assertFalse(engine.heat_demand)
            fake.advance(60)
            await runner.cycle(interval + 60)
            self.assertEqual(fake.deadline, interval + 300)
            transitions = fake.transitions
            fake.raw = 18
            fake.advance(30)
            await runner.cycle(interval + 90)
            self.assertEqual(fake.transitions, transitions)
            self.assertEqual(fake.timer_duration, 86400)
            self.assertTrue(engine.heat_demand)
            self.assertEqual(engine.controllers["a"].state.reason, "heating")

    async def test_interrupted_exercise_is_not_replayed_or_promoted_in_deadband(self):
        fake, engine, runner, _ = self.make(DeviceEmulator(raw=21), valve_protection=True)
        await runner.cycle(0)
        fake.advance(14 * 86400)
        await runner.cycle(14 * 86400)
        self.assertTrue(fake.relay)
        engine.restore(engine.export())
        await runner.cycle(0)
        self.assertFalse(fake.relay)
        self.assertFalse(engine.heat_demand)
        self.assertEqual(fake.transitions, 2)

    async def test_disappearing_exercise_timer_does_not_turn_into_regular_heat(self):
        fake, engine, runner, _ = self.make(DeviceEmulator(raw=21), valve_protection=True)
        await runner.cycle(0)
        fake.advance(14 * 86400)
        await runner.cycle(14 * 86400)
        fake.reboot()
        fake.advance(30)
        await runner.cycle(14 * 86400 + 30)
        self.assertFalse(fake.relay)
        self.assertFalse(engine.heat_demand)

    async def test_preparation_cache_still_reads_switch_each_cycle(self):
        fake, _, runner, _ = self.make()
        runner.actuator.prepare = AsyncMock(wraps=runner.actuator.prepare)
        runner.actuator.actor_status = AsyncMock(wraps=runner.actuator.actor_status)
        for t in (0, 30, 300):
            if t:
                fake.advance(30 if t == 30 else 270)
            await runner.cycle(t)
        self.assertEqual(runner.actuator.prepare.await_count, 2)
        self.assertGreaterEqual(runner.actuator.actor_status.await_count, 3)

    async def test_real_counters_follow_confirmed_openings_for_nc_and_no(self):
        for polarity in ("NC", "NO"):
            fake, engine, runner, _ = self.make(
                DeviceEmulator(polarity=polarity), polarity=polarity, min_on=0, min_off=0
            )
            await runner.cycle(0)
            self.assertEqual(engine.controllers["a"].state.cycles, 1)
            fake.advance(30)
            await runner.cycle(30)
            self.assertEqual(engine.controllers["a"].state.heating_seconds, 30)
            fake.raw = 25
            fake.advance(30)
            await runner.cycle(60)
            state = engine.controllers["a"].state
            self.assertFalse(state.opened)
            self.assertEqual((state.heating_seconds, state.cycles), (60, 1))

    async def test_failed_opening_does_not_increment_real_counters(self):
        fake, engine, runner, _ = self.make()
        fake.discard_timer = True
        await runner.cycle(0)
        await runner.cycle(30)
        state = engine.controllers["a"].state
        self.assertEqual((state.heating_seconds, state.cycles), (0, 0))

    async def test_offline_interval_is_not_counted_and_expiry_caps_known_duration(self):
        fake, engine, runner, _ = self.make()
        await runner.cycle(0)
        fake.actor_online = False
        fake.advance(30)
        await runner.cycle(30)
        fake.actor_online = True
        fake.advance(970)
        await runner.cycle(1000)
        self.assertEqual(engine.controllers["a"].state.heating_seconds, 0)
        fake.advance(30)
        await runner.cycle(1030)
        self.assertEqual(engine.controllers["a"].state.heating_seconds, 30)
        deadline = engine.controllers["a"].state.lease_deadline
        engine.summer = True
        fake.advance(deadline + 100 - 1030)
        await runner.cycle(deadline + 100)
        self.assertEqual(engine.controllers["a"].state.heating_seconds, deadline - 1000)

    async def test_first_command_requires_confirmed_output_and_timer(self):
        fake, engine, runner, _ = self.make()
        await runner.cycle(0)
        self.assertTrue(fake.relay)
        self.assertEqual(engine.controllers["a"].state.lease_deadline, 86400)
        self.assertEqual(engine.executions["a"]["status"], "confirmed")

    async def test_failed_timer_never_publishes_a_new_lease(self):
        fake, engine, runner, _ = self.make()
        fake.discard_timer = True
        await runner.cycle(0)
        self.assertFalse(engine.controllers["a"].state.opened)
        self.assertIsNone(engine.controllers["a"].state.lease_deadline)
        self.assertEqual(engine.executions["a"]["status"], "error")

    async def test_reference_fallback_renews_but_no_temperature_does_not(self):
        fake, engine, runner, _ = self.make(temperature_mode="references", references=["sensor.ref"])
        fake.references = {"sensor.ref": 20}
        await runner.cycle(0)
        fake.references = {"sensor.ref": None}
        fake.advance(300)
        await runner.cycle(300)
        state = engine.controllers["a"].state
        self.assertEqual(state.temperature.source, "fallback")
        self.assertEqual(state.temperature.severity, "info")
        self.assertEqual(state.lease_deadline, 86700)
        fake.wall_online = False
        fake.advance(300)
        await runner.cycle(600)
        self.assertIsNone(engine.controllers["a"].state.temperature.value)
        self.assertEqual(fake.deadline, 86700)
        fake.advance(86100)
        await runner.cycle(86700)
        self.assertFalse(fake.relay)
        self.assertFalse(engine.controllers["a"].state.opened)

    async def test_summer_closes_before_minimum_on(self):
        fake, engine, runner, _ = self.make()
        await runner.cycle(0)
        engine.summer = True
        fake.advance(30)
        await runner.cycle(30)
        self.assertFalse(fake.relay)
        self.assertIsNone(fake.deadline)

    async def test_setpoint_acknowledgement_and_physical_edit(self):
        fake, engine, runner, _ = self.make()
        await runner.cycle(0)
        engine.set_target("a", 23)
        self.assertEqual(engine.controllers["a"].state.target, 21)
        await runner.target("a")
        await runner.cycle(1)
        self.assertEqual(engine.controllers["a"].state.target, 23)
        self.assertIsNone(engine.sync["a"].pending)
        fake.target = 22
        await runner.cycle(2)
        self.assertEqual(engine.controllers["a"].state.target, 22)

    async def test_offline_setpoint_is_not_queued(self):
        fake, engine, runner, _ = self.make()
        fake.wall_online = False
        await runner.cycle(0)
        before = len(fake.calls)
        with self.assertRaises(core.ValidationError):
            engine.set_target("a", 23)
        self.assertIsNone(engine.sync["a"].pending)
        self.assertEqual(len(fake.calls), before)

    async def test_delayed_device_confirmation_does_not_publish_or_echo_a_request(self):
        fake, engine, runner, _ = self.make()
        await runner.cycle(0)
        fake.target_delay = 3
        engine.set_target("a", 23)
        await runner.target("a")
        await runner.cycle(1)
        self.assertEqual(engine.controllers["a"].state.target, 21)
        self.assertEqual(engine.sync["a"].pending, 23)
        fake.advance(3)
        await runner.cycle(3)
        self.assertEqual(engine.controllers["a"].state.target, 23)
        self.assertEqual(engine.sync["a"].status, "synchronized")
        self.assertEqual(sum(method == "Number.Set" for _, method, _ in fake.calls), 1)

    async def test_read_before_write_replaces_stale_baseline(self):
        fake, engine, runner, _ = self.make()
        await runner.cycle(0)
        fake.target, fake.target_delay = 22, 3
        engine.set_target("a", 23)
        await runner.target("a")
        await runner.cycle(1)
        self.assertEqual(engine.controllers["a"].state.target, 22)
        self.assertEqual(engine.sync["a"].status, "pending")
        fake.advance(3)
        await runner.cycle(3)
        self.assertEqual(engine.controllers["a"].state.target, 23)

    async def test_missing_acknowledgement_is_visible_until_device_changes(self):
        fake, engine, runner, _ = self.make()
        await runner.cycle(0)
        fake.drop_target = True
        engine.set_target("a", 23)
        await runner.target("a")
        await runner.cycle(15)
        await runner.cycle(30)
        self.assertEqual(engine.controllers["a"].state.target, 21)
        self.assertEqual(engine.sync["a"].status, "not_confirmed")
        self.assertEqual(engine.sync["a"].failed_target, 23)
        fake.target = 22
        await runner.cycle(31)
        self.assertEqual(engine.controllers["a"].state.target, 22)
        self.assertEqual(engine.sync["a"].status, "synchronized")
        self.assertEqual(sum(method == "Number.Set" for _, method, _ in fake.calls), 1)

    async def test_pending_request_yields_to_a_different_device_setpoint(self):
        fake, engine, runner, _ = self.make()
        await runner.cycle(0)
        fake.drop_target = True
        engine.set_target("a", 23)
        await runner.target("a")
        fake.target = 22
        await runner.cycle(1)
        self.assertEqual(engine.controllers["a"].state.target, 22)
        self.assertEqual(engine.sync["a"].status, "device_changed")
        self.assertIsNone(engine.sync["a"].pending)
        self.assertEqual(sum(method == "Number.Set" for _, method, _ in fake.calls), 1)

    async def test_disconnect_after_request_never_replays_on_reconnect(self):
        fake, engine, runner, _ = self.make()
        await runner.cycle(0)
        engine.set_target("a", 23)
        fake.wall_online = False
        with self.assertRaisesRegex(hardware.DeviceError, "setpoint_not_confirmed"):
            await runner.target("a")
        self.assertIsNone(engine.sync["a"].pending)
        fake.wall_online, fake.target = True, 24
        await runner.cycle(30)
        self.assertEqual(engine.controllers["a"].state.target, 24)
        self.assertFalse(any(method == "Number.Set" for _, method, _ in fake.calls))

    async def test_offset_is_not_added_again_after_report_or_restart(self):
        fake, engine, runner, save = self.make(DeviceEmulator(raw=23, offset=1), manual_offset=-1)
        await runner.cycle(0)
        self.assertGreater(save.await_count, 0)
        self.assertEqual(fake.offset, 0)
        self.assertEqual(engine.controllers["a"].state.temperature.value, 23)
        # The old sensor report remains valid during the offset config ACK.
        await runner.cycle(1)
        self.assertEqual(engine.controllers["a"].state.temperature.value, 23)
        fake.advance(30)
        await runner.cycle(30)
        self.assertEqual(engine.controllers["a"].state.temperature.value, 23)
        saved = json.loads(json.dumps(engine.export()))
        restored = Engine(simulation=False, control=True)
        restored.restore(saved)
        restarted = ActiveRunner(restored, fake, CheckedTransport(fake, hardware.DeviceError), AsyncMock())
        fake.advance(30)
        await restarted.cycle(0)
        self.assertEqual(fake.offset, 0)
        self.assertEqual(restored.controllers["a"].state.temperature.value, 23)
        writes = [c for c in fake.calls if c[1] == "Service.SetConfig"]
        self.assertEqual(len(writes), 1)

    async def test_reference_display_offset_uses_raw_not_already_corrected_value(self):
        fake, engine, runner, _ = self.make(
            DeviceEmulator(raw=23, offset=1), temperature_mode="references", references=["sensor.ref"]
        )
        fake.references = {"sensor.ref": 20}
        await runner.cycle(0)
        self.assertEqual(fake.offset, -3)
        fake.advance(30)
        await runner.cycle(30)
        self.assertEqual(fake.reported, 20)
        self.assertEqual(engine.controllers["a"].state.temperature.value, 20)
        self.assertEqual(len([c for c in fake.calls if c[1] == "Service.SetConfig"]), 1)

    async def test_recreating_entry_keeps_device_calibration_anchor(self):
        fake, _, runner, _ = self.make(DeviceEmulator(raw=23, offset=1), manual_offset=-1)
        await runner.cycle(0)
        fake.advance(30)
        _, new_engine, new_runner, _ = self.make(fake, manual_offset=-1)
        await new_runner.cycle(0)
        self.assertEqual(fake.offset, 0)
        self.assertEqual(new_engine.calibrations["a"].baseline, 1)
        self.assertEqual(new_engine.controllers["a"].state.temperature.value, 23)

    async def test_missing_calibration_anchor_does_not_invalidate_valid_wall_temperature(self):
        fake, engine, runner, _ = self.make()
        fake.kvs["heatzone_pilot.offset_base.v1"] = {"schema": 999}
        await runner.cycle(0)
        self.assertEqual(engine.controllers["a"].state.temperature.value, 20)
        self.assertTrue(fake.relay)
        self.assertEqual(engine.executions["a"]["offset_issue"], "offset_baseline_unavailable")
        self.assertFalse(any(call[1] == "Service.SetConfig" for call in fake.calls))

    async def test_calibration_rpc_failure_keeps_valid_native_st1820_measurement(self):
        fake, engine, runner, _ = self.make(manual_offset=-1)
        original_call = runner.protocol.transport.call

        async def metadata_failure(entity, method, params):
            if method == "Service.GetConfig":
                raise hardware.DeviceError("device_command_failed")
            return await original_call(entity, method, params)

        runner.protocol.transport.call = metadata_failure
        await runner.cycle(0)
        self.assertEqual(engine.controllers["a"].state.temperature.value, 20)
        self.assertIsNone(engine.controllers["a"].state.temperature.issue)
        self.assertTrue(fake.relay)
        self.assertEqual(engine.executions["a"]["offset_issue"], "using_reported_temperature")

    async def test_failed_zone_does_not_block_an_independent_healthy_zone(self):
        devices = {"a": DeviceEmulator(), "b": DeviceEmulator()}
        devices["a"].actor_online = devices["a"].wall_online = False
        engine = Engine(simulation=False, control=True)
        for zid in devices:
            engine.put_zone(config(id=zid, thermostat=f"climate.{zid}", actuator=f"switch.{zid}").to_dict())

        class Multiplexer:
            async def call(self, entity, method, params):
                fake = devices[entity.split(".")[1]]
                return await CheckedTransport(fake, hardware.DeviceError).call(entity, method, params)

            def read(self, cfg):
                return devices[cfg.id].read(cfg)

        connection = Multiplexer()
        runner = ActiveRunner(engine, connection, connection, AsyncMock())
        await runner.cycle(0)
        self.assertFalse(devices["a"].relay)
        self.assertTrue(devices["b"].relay)
        self.assertIsNone(engine.controllers["a"].state.lease_deadline)
        self.assertEqual(engine.executions["a"]["status"], "error")
        self.assertEqual(engine.executions["b"]["status"], "confirmed")

    async def test_display_offset_updates_are_rate_limited_and_range_limited(self):
        fake, engine, runner, _ = self.make(
            DeviceEmulator(raw=23), temperature_mode="references", references=["sensor.ref"]
        )
        fake.references = {"sensor.ref": 20}
        await runner.cycle(0)
        fake.advance(30)
        fake.references = {"sensor.ref": 21}
        await runner.cycle(30)
        self.assertEqual(fake.offset, -3)
        self.assertEqual(engine.calibrations["a"].status, "offset_rate_limited")
        fake.advance(900)
        await runner.cycle(930)
        self.assertEqual(fake.offset, -2)
        fake.advance(900)
        fake.references = {"sensor.ref": 10}
        await runner.cycle(1830)
        self.assertEqual(fake.offset, -2)
        self.assertEqual(engine.controllers["a"].state.temperature.value, 10)
        self.assertEqual(engine.calibrations["a"].status, "device_offset_range")

    async def test_manual_offset_can_change_from_minus_five_to_plus_five_and_zero(self):
        fake, engine, runner, _ = self.make(DeviceEmulator(raw=30), manual_offset=-5)
        await runner.cycle(0)
        self.assertEqual(fake.offset, -5)
        for seconds, requested in ((30, 5), (60, 0), (90, -2)):
            with self.subTest(offset=requested):
                fake.advance(30)
                engine.put_zone({**engine.zones["a"].to_dict(), "manual_offset": requested})
                await runner.cycle(seconds)
                self.assertEqual(fake.offset, requested)
                self.assertEqual(engine.calibrations["a"].baseline, 0)
                fake.advance(1)
                await runner.cycle(seconds + 1)
                self.assertEqual(engine.controllers["a"].state.temperature.value, 30 + requested)
        self.assertEqual(sum(m == "Service.SetConfig" for _, m, _ in fake.calls), 4)

    async def test_manual_edit_waits_for_fresh_report_then_applies_without_cooldown(self):
        fake, engine, runner, _ = self.make(DeviceEmulator(raw=30), manual_offset=-5)
        await runner.cycle(0)
        engine.put_zone({**engine.zones["a"].to_dict(), "manual_offset": 5})
        await runner.cycle(1)  # old uncorrected report, config ACK only
        self.assertEqual(fake.offset, -5)
        self.assertEqual(engine.controllers["a"].state.temperature.value, 35)
        fake.advance(2)
        await runner.cycle(2)
        self.assertEqual(fake.offset, 5)
        # Still the previous report during the second config ACK: no double correction.
        await runner.cycle(3)
        self.assertEqual(engine.controllers["a"].state.temperature.value, 35)
        fake.advance(2)
        await runner.cycle(4)
        self.assertEqual(engine.controllers["a"].state.temperature.value, 35)

    async def test_manual_edits_keep_original_baseline_with_celsius_and_fahrenheit_display(self):
        for unit in ("C", "F"):
            with self.subTest(unit=unit):
                fake, engine, runner, _ = self.make(
                    DeviceEmulator(raw=30, offset=1, unit=unit), manual_offset=-4
                )
                await runner.cycle(0)
                self.assertEqual(fake.offset, -3)
                for seconds, requested in ((30, 4), (60, 0)):
                    fake.advance(30)
                    engine.put_zone({**engine.zones["a"].to_dict(), "manual_offset": requested})
                    await runner.cycle(seconds)
                    self.assertEqual(fake.offset, 1 + requested)
                saved = json.loads(json.dumps(engine.export()))
                self.assertEqual(saved["calibrations"]["a"]["baseline"], 1)
                self.assertNotIn("last_settings", saved["calibrations"]["a"])

    async def test_fallback_offset_edit_bypasses_cooldown_but_rename_does_not(self):
        fake, engine, runner, _ = self.make(
            DeviceEmulator(raw=30),
            temperature_mode="references",
            references=["sensor.ref"],
            fallback_offset=-5,
        )
        await runner.cycle(0)
        fake.advance(30)
        engine.put_zone({**engine.zones["a"].to_dict(), "fallback_offset": 0})
        await runner.cycle(30)
        self.assertEqual(fake.offset, 0)
        fake.advance(30)
        fake.references = {"sensor.ref": 28}
        engine.put_zone({**engine.zones["a"].to_dict(), "name": "Renamed"})
        await runner.cycle(60)
        self.assertEqual(fake.offset, 0)
        self.assertEqual(engine.calibrations["a"].status, "offset_rate_limited")

    async def test_unreachable_actor_does_not_publish_successful_shutdown(self):
        fake, engine, runner, _ = self.make()
        await runner.cycle(0)
        deadline = engine.controllers["a"].state.lease_deadline
        fake.actor_online = False
        engine.set_enabled("a", False)
        fake.advance(30)
        await runner.cycle(30)
        self.assertTrue(fake.relay)
        self.assertTrue(engine.controllers["a"].state.opened)
        self.assertEqual(engine.controllers["a"].state.lease_deadline, deadline)
        self.assertEqual(engine.executions["a"]["status"], "error")

    async def test_new_control_zone_output_is_unknown_until_observed(self):
        fake, engine, runner, _ = self.make()
        self.assertIsNone(engine.controllers["a"].state.opened)
        fake.actor_online = False
        await runner.cycle(0)
        self.assertIsNone(engine.controllers["a"].state.opened)
        self.assertIsNone(engine.controllers["a"].state.relay)
        self.assertIsNone(engine.controllers["a"].state.lease_deadline)

    async def test_monitor_and_simulation_cannot_restore_control_mode(self):
        _, active, _, _ = self.make()
        for simulation in (True, False):
            isolated = Engine(simulation=simulation)
            isolated.restore(active.export())
            self.assertFalse(isolated.control)
            self.assertFalse(isolated.snapshot()["hardware_writes"])

    async def test_repeated_failed_timer_keeps_fault_clock_and_does_not_emit_false_recovery(self):
        fake, engine, runner, _ = self.make()
        fake.discard_timer = True
        for now in range(0, 901, 30):
            if now:
                fake.advance(30)
            await runner.cycle(now)
        self.assertEqual(len(engine.outbox), 1)
        self.assertEqual(engine.outbox[0]["issue"], "actuator_unavailable")
        self.assertNotEqual(engine.outbox[0]["rule"], "recovery")
        self.assertEqual(len([c for c in fake.calls if c[1] == "Switch.Set" and c[2]["on"]]), 1)

    async def test_closed_valve_with_a_flip_back_timer_has_timer_cancelled(self):
        fake, engine, runner, _ = self.make(DeviceEmulator(raw=24))
        await fake.call("switch.actor", "Switch.Set", {"id": 0, "on": False, "toggle_after": 60})
        await runner.cycle(0)
        self.assertIsNone(fake.deadline)
        fake.advance(120)
        self.assertFalse(fake.relay)
        self.assertFalse(engine.controllers["a"].state.opened)
