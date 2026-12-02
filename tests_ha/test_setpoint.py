"""Setpoint commands and polling against real HA scheduling and climate classes."""

import asyncio
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import test_contract as contract

sys.path.insert(0, str(contract.ROOT / "tests"))
from device_emulator import CheckedTransport, DeviceEmulator  # noqa: E402


class SetpointTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.hass = contract.HomeAssistant(self.temp.name)
        self.hass.config_entries = contract.ConfigEntries(self.hass, {})
        self.hass.config.units = contract.METRIC_SYSTEM
        await self.hass.config_entries.async_initialize()
        contract.manager_module.dr.async_setup(self.hass)
        await contract.manager_module.dr.async_load(self.hass, load_empty=True)
        await contract.manager_module.er.async_load(self.hass, load_empty=True)
        entry = SimpleNamespace(data={"mode": "control"}, entry_id="setpoint-test")
        self.manager = contract.manager_module.HeatZoneManager(self.hass, entry)
        self.manager.engine.put_zone(
            {"id": "a", "name": "A", "thermostat": "climate.wall", "actuator": "switch.actor"}
        )
        self.fake = DeviceEmulator()
        self.manager.adapter.read = self.fake.read
        self.manager.adapter.catalog = lambda: {
            "thermostats": [],
            "actuators": [],
            "sensors": [],
            "notify_targets": [],
        }
        self.manager.runner.protocol.transport = CheckedTransport(
            self.fake, contract.transport_module.DeviceError
        )
        self.manager.runner.actuator = self.manager.runner.protocol
        await self.manager.runner.cycle(0)
        self.climate = contract.climate_module.ZoneClimate(self.manager, "a")

    async def asyncTearDown(self):
        await self.manager.async_stop()
        await self.hass.async_stop(force=True)
        await asyncio.sleep(0)
        self.temp.cleanup()

    async def test_native_climate_waits_for_confirmation_then_adopts_wall_edits(self):
        self.fake.drop_target = True
        with patch.object(contract.manager_module, "async_call_later") as schedule:
            cancel = schedule.return_value
            await self.climate.async_set_temperature(temperature=23)
            self.assertEqual(self.climate.native_target_temperature, 21)
            self.assertEqual(self.climate.extra_state_attributes["pending_target_temperature"], 23)
            self.assertEqual(schedule.call_args.args[1], 1)
            self.fake.target = 23
            await self.manager.async_tick()
            self.assertEqual(self.climate.native_target_temperature, 23)
            self.assertIsNone(self.climate.extra_state_attributes["pending_target_temperature"])
            cancel.assert_called()
            self.assertIsNone(self.manager._unsub_sync)
            self.fake.target = 22
            await self.manager.async_tick()
            self.assertEqual(self.climate.native_target_temperature, 22)
        self.assertEqual(sum(m == "Number.Set" for _, m, _ in self.fake.calls), 1)

    async def test_zone_off_closes_before_editing_and_failed_closure_keeps_guard(self):
        engine = self.manager.engine
        self.fake.actor_online = False
        await self.manager.async_command("enable", {"zone_id": "a", "value": False}, engine.revision)
        self.assertFalse(engine.controllers["a"].state.enabled)
        self.assertTrue(engine.controllers["a"].state.opened)
        config = {**engine.zones["a"].to_dict(), "name": "Edited after closure"}
        with patch.object(self.manager.adapter, "validate"):
            with self.assertRaisesRegex(
                contract.engine_module.ValidationError,
                "disable_zone_before_edit",
            ):
                await self.manager.async_command("save_zone", config, engine.revision)
        self.fake.actor_online = True
        self.fake.advance(1)
        await self.manager.async_tick()
        self.assertFalse(self.fake.relay)
        self.assertIsNone(self.fake.deadline)
        self.assertFalse(engine.controllers["a"].state.opened)
        with patch.object(self.manager.adapter, "validate"):
            await self.manager.async_command("save_zone", config, engine.revision)
        self.assertEqual(engine.zones["a"].name, "Edited after closure")

    async def test_save_zone_applies_repeated_manual_offsets_without_fifteen_minute_wait(self):
        engine = self.manager.engine
        await self.manager.async_command("summer", {"value": True}, engine.revision)
        self.fake.raw = 30
        self.fake.advance(1)
        await self.manager.async_tick()
        with patch.object(self.manager.adapter, "validate"):
            for requested in (-5, 5, 0):
                self.fake.advance(1)
                await self.manager.async_command(
                    "save_zone", {**engine.zones["a"].to_dict(), "manual_offset": requested}, engine.revision
                )
                self.assertEqual(self.fake.offset, requested)
                self.assertEqual(engine.controllers["a"].state.temperature.value, 30 + requested)
        self.assertEqual(sum(m == "Service.SetConfig" for _, m, _ in self.fake.calls), 3)
        self.assertFalse(self.fake.relay)

    async def test_deadline_starts_at_command_even_when_previous_tick_is_old(self):
        self.fake.drop_target = True
        clock = Mock(return_value=129)
        self.manager._last_clock = 100
        with (
            patch.object(contract.manager_module, "time", SimpleNamespace(monotonic=clock)),
            patch.object(contract.manager_module, "async_call_later"),
        ):
            await self.climate.async_set_temperature(temperature=23)
            self.assertEqual(self.manager.engine.sync["a"].pending_since, 29)
            clock.return_value = 130
            await self.manager.async_tick()
            self.assertEqual(self.manager.engine.sync["a"].status, "pending")
            clock.return_value = 144
            await self.manager.async_tick()
            self.assertEqual(self.manager.engine.sync["a"].status, "not_confirmed")
            self.assertEqual(self.climate.native_target_temperature, 21)
            self.assertEqual(self.climate.extra_state_attributes["failed_target_temperature"], 23)

    async def test_write_failure_is_published_immediately_without_replay(self):
        revision = self.manager.engine.revision
        self.fake.wall_online = False
        with patch.object(contract.manager_module, "async_dispatcher_send") as dispatch:
            with self.assertRaisesRegex(contract.climate_module.HomeAssistantError, "setpoint_not_confirmed"):
                await self.climate.async_set_temperature(temperature=23)
            self.assertEqual(self.climate.extra_state_attributes["synchronization"], "not_confirmed")
            self.assertEqual(self.manager.engine.revision, revision + 1)
            dispatch.assert_called_with(self.hass, contract.manager_module.SIGNAL_UPDATE)
        self.fake.wall_online, self.fake.target = True, 24
        await self.manager.async_tick()
        self.assertEqual(self.climate.native_target_temperature, 24)
        self.assertFalse(any(m == "Number.Set" for _, m, _ in self.fake.calls))

    async def test_poll_callback_coalesces_events_and_unload_cancels_timer(self):
        self.fake.drop_target = True
        with patch.object(contract.manager_module, "async_call_later") as schedule:
            await self.climate.async_set_temperature(temperature=23)
            callback = schedule.call_args.args[2]
            self.fake.target = 23
            callback(None)
            self.manager._state_changed(None)
            task = self.manager._state_task
            await task
            self.assertIs(self.manager._state_task, task)
            self.assertEqual(self.climate.native_target_temperature, 23)
            await self.climate.async_set_temperature(temperature=24)
            cancel = schedule.return_value
            await self.manager.async_stop()
            cancel.assert_called()
            self.assertIsNone(self.manager._unsub_sync)
            self.assertTrue(self.manager._stopped)

    async def test_second_request_while_pending_is_rejected_without_second_write(self):
        self.fake.drop_target = True
        await self.climate.async_set_temperature(temperature=23)
        with self.assertRaisesRegex(contract.climate_module.HomeAssistantError, "synchronization_pending"):
            await self.climate.async_set_temperature(temperature=24)
        self.assertEqual(sum(m == "Number.Set" for _, m, _ in self.fake.calls), 1)

    async def test_real_ha_timer_confirms_without_waiting_for_regular_tick(self):
        self.fake.drop_target = True
        await self.climate.async_set_temperature(temperature=23)
        self.fake.target = 23
        async with asyncio.timeout(3):
            while self.manager.engine.sync["a"].pending is not None:
                await asyncio.sleep(0.02)
        self.assertEqual(self.climate.native_target_temperature, 23)
        self.assertIsNone(self.manager._unsub_sync)

    async def test_confirmed_counters_survive_real_store_without_restoring_an_output(self):
        self.fake.advance(60)
        await self.manager.runner.cycle(60)
        await self.manager.async_stop()
        restored = contract.manager_module.HeatZoneManager(self.hass, self.manager.entry)
        await restored.async_load()
        state = restored.engine.controllers["a"].state
        self.assertEqual((state.heating_seconds, state.cycles), (60, 1))
        self.assertIsNone(state.opened)
        self.assertIsNone(state.lease_deadline)
        self.assertIsNone(restored.engine.valve_statistics["a"].observed_at)
        await restored.async_stop()
