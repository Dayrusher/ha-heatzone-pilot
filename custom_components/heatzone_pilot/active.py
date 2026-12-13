"""Transactional orchestration of the real control path, testable via fake RPC."""

import asyncio
import logging
import time
from copy import deepcopy

from .core import ValidationError
from .hardware import Calibration, DeviceError, ShellyProtocol


class ActiveRunner:
    def __init__(self, engine, adapter, transport, save, actuator_factory=None):
        self.engine, self.adapter, self.save = engine, adapter, save
        self.protocol = ShellyProtocol(transport)
        self.actuator = actuator_factory(self.protocol) if actuator_factory else self.protocol
        self.wall_readings = {}
        self.faults = {}
        self._prepared = {}

    async def sample(self, zid, now):
        engine, config = self.engine, self.engine.zones[zid]
        data = self.adapter.read(config)
        capabilities = getattr(self.actuator, "capabilities", None)
        data["local_timeout"] = capabilities(config)["local_timeout"] if capabilities else True
        state = engine.controllers[zid].state
        engine.executions[zid] = {"status": "observing", "issue": None}
        try:
            async with asyncio.timeout(10):
                signature = (config.actuator, config.polarity, config.lease_seconds, data["local_timeout"])
                previous = self._prepared.get(zid)
                if not previous or previous[0] != signature or now - previous[1] >= 300:
                    await self.actuator.prepare(config)
                    self._prepared[zid] = (signature, now)
                observed = await self.actuator.actor_status(config)
            engine.observe_valve(zid, observed.opened, now, state.lease_deadline)
            if state.exercise_until is not None and observed.opened and observed.local_timeout:
                if not observed.remaining or observed.remaining > max(0, state.exercise_until - now) + 10:
                    state.exercise_until = 0
            if state.opened != observed.opened and state.last_evaluated is not None:
                state.last_transition = now
            if (
                state.opened
                and not observed.opened
                and state.lease_deadline is not None
                and now >= state.lease_deadline
            ):
                engine.event(zid, "lease_expired")
            state.opened, state.relay = observed.opened, observed.relay
            if observed.opened:
                state.manual_reopen_pending = False
            remaining = (
                observed.remaining
                if observed.remaining is not None and observed.remaining <= config.lease_seconds + 2
                else 0
            )
            state.lease_deadline = (
                now + (remaining or 0) if observed.opened and observed.local_timeout else None
            )
            state.last_renewed = (
                state.lease_deadline - config.lease_seconds if state.lease_deadline is not None else None
            )
            data["actuator_online"] = True
            data["relay"] = observed.relay
            data["actor_timer_remaining"] = observed.remaining
            data["local_timeout"] = observed.local_timeout
            engine.executions[zid]["local_timeout"] = observed.local_timeout
            engine.executions[zid]["status"] = "observed"
            if (
                not observed.local_timeout
                and self.faults.get(zid, {}).get("requested_opened") == observed.opened
            ):
                # A delayed native HA state report can confirm a previously
                # timed-out generic command; there is no periodic lease write
                # that would otherwise clear that error later.
                self.faults.pop(zid, None)
            if zid in self.faults:
                engine.executions[zid].update(status="error", issue=self.faults[zid]["issue"])
        except (DeviceError, TimeoutError) as error:
            self._prepared.pop(zid, None)
            engine.observe_valve(zid, None, now)
            data["actuator_online"] = False
            engine.executions[zid] = {"status": "error", "issue": str(error) or "device_command_failed"}
        self.wall_readings.pop(zid, None)
        if config.source_kind == "st1820" and data.get("wall_online"):
            try:
                async with asyncio.timeout(10):
                    reading = await self.protocol.wall(config)
                calibration = engine.calibrations.get(zid)
                if calibration is None:
                    try:
                        baseline = await self.protocol.calibration_baseline(config, reading["offset"])
                        calibration = engine.calibrations[zid] = Calibration(config.thermostat, baseline)
                        # Baseline must survive a crash BEFORE a first offset write.
                        await self.save()
                    except ValidationError:
                        engine.executions[zid]["offset_issue"] = "offset_baseline_unavailable"
                # Missing display-sync metadata does not invalidate a genuine
                # ST1820 temperature; simply refrain from changing its offset.
                data["wall"] = (
                    calibration.normalized_wall(reading)
                    if calibration is not None
                    else reading["temperature"]
                )
                data["wall_reported"] = reading["temperature"]
                data["device_offset"] = reading["offset"]
                data["target"] = reading["target"]
                data["sample_id"] = f"st1820:{reading['stamp']}:{data.get('humidity')}"
                if reading["stamp"] > 1000000000:
                    data["sample_age"] = max(0, time.time() - reading["stamp"])
                self.wall_readings[zid] = reading
            except (DeviceError, TimeoutError):
                # Native Shelly still decides whether its temperature is valid.
                # Missing calibration RPC metadata alone is not a temperature
                # outage. Use its already-corrected report unchanged until the
                # calibration relationship can be read again.
                if data.get("wall") is not None:
                    data["wall_reported"] = data["wall"]
                    data["wall"] -= (
                        config.fallback_offset
                        if config.temperature_mode == "references"
                        else config.manual_offset
                    )
                    engine.executions[zid]["offset_issue"] = "using_reported_temperature"
                else:
                    data["wall_online"] = False
        engine.inputs[zid] = data

    async def apply(self, zid, before, now):
        engine, config = self.engine, self.engine.zones[zid]
        controller, data = engine.controllers[zid], engine.inputs[zid]
        state = controller.state
        execution = engine.executions[zid]
        changed = state.opened != before.opened
        renewal = state.opened and state.last_renewed != before.last_renewed
        close_unleased = not state.opened and bool(
            data.get("relay") if config.polarity == "NC" else not data.get("relay", True)
        )
        cancel_timer = not state.opened and (data.get("actor_timer_remaining") or 0) > 0
        blocked = state.opened and zid in self.faults and now < self.faults[zid]["retry_at"]
        if blocked:
            controller.state = self._rollback(before, state, now)
        elif (data.get("actuator_online") or not state.opened) and (
            changed or renewal or close_unleased or cancel_timer
        ):
            try:
                async with asyncio.timeout(10):
                    if state.exercise_until is not None and state.opened:
                        # Keep an interruption marker before moving a valve.
                        await self.save()
                        confirmed = await self.actuator.set_valve(config, True, exercise=True)
                    else:
                        confirmed = await self.actuator.set_valve(config, state.opened)
                state.relay, state.opened = confirmed.relay, confirmed.opened
                state.lease_deadline = (
                    now + confirmed.remaining if confirmed.opened and confirmed.local_timeout else None
                )
                state.last_renewed = now if confirmed.opened and confirmed.local_timeout else None
                execution.update(
                    status="confirmed",
                    issue=None,
                    timer_confirmed=confirmed.opened and confirmed.local_timeout,
                    local_timeout=confirmed.local_timeout,
                )
                self.faults.pop(zid, None)
            except (DeviceError, TimeoutError) as error:
                # Never publish a new lease or output merely because it was
                # requested. Keep the previous confirmed state after failure.
                controller.state = self._rollback(before, state, now)
                data["actuator_online"] = False
                self._prepared.pop(zid, None)
                execution.update(status="error", issue=str(error) or "device_command_failed")
                self.faults[zid] = {
                    "issue": execution["issue"],
                    "requested_opened": state.opened,
                    "retry_at": now + max(30, min(config.min_off, 1800)),
                }
                engine.event(zid, "actuation_failed", "alarm")
        elif (
            data.get("actuator_online")
            and not state.opened
            and state.reason in ("satisfied", "summer", "disabled", "ventilation", "window_open")
        ):
            self.faults.pop(zid, None)
            execution.update(status="observed", issue=None)
        reading = self.wall_readings.get(zid)
        if reading is not None and zid in engine.calibrations:
            calibration = engine.calibrations[zid]
            desired = calibration.desired_offset(
                config, reading, controller.state.temperature.reference_mean, now
            )
            if desired is not None:
                calibration.begin_write(reading, desired, now)
                await self.save()
                try:
                    async with asyncio.timeout(10):
                        await self.protocol.set_offset(config, desired, reading["unit"])
                except (DeviceError, TimeoutError) as error:
                    calibration.status = str(error) or "offset_not_confirmed"
                    engine.event(zid, "offset_not_confirmed", "info")

    @staticmethod
    def _rollback(before, requested, now):
        before.temperature = requested.temperature
        before.filtered, before.filter_source = requested.filtered, requested.filter_source
        before.target, before.last_evaluated = requested.target, now
        before.reason = "actuation_failed"
        return before

    async def cycle(self, now):
        engine = self.engine
        failed_reads = set()

        async def sample(zid):
            try:
                await self.sample(zid, now)
            except Exception:
                failed_reads.add(zid)
                logging.getLogger(__name__).exception("Could not read zone %s", zid)
                self._prepared.pop(zid, None)
                self.wall_readings.pop(zid, None)
                engine.inputs[zid] = {"wall_online": False, "actuator_online": False, "references": {}}
                engine.observe_valve(zid, None, now)
                engine.executions[zid] = {"status": "error", "issue": "device_command_failed"}

        await asyncio.gather(*(sample(zid) for zid in list(engine.zones)))
        before = {zid: deepcopy(c.state) for zid, c in engine.controllers.items()}
        engine.tick(now, notify=False)

        async def apply(zid):
            if zid in failed_reads:
                engine.controllers[zid].state = self._rollback(
                    before[zid], engine.controllers[zid].state, now
                )
                return
            try:
                await self.apply(zid, before[zid], now)
            except Exception:
                logging.getLogger(__name__).exception("Could not apply zone %s", zid)
                engine.controllers[zid].state = self._rollback(
                    before[zid], engine.controllers[zid].state, now
                )
                engine.inputs[zid]["actuator_online"] = False
                engine.executions[zid] = {"status": "error", "issue": "device_command_failed"}
                self._prepared.pop(zid, None)

        await asyncio.gather(*(apply(zid) for zid in list(engine.zones)))
        # Replace any optimistic curve sample by the final confirmed outcome.
        for zid, controller in engine.controllers.items():
            data = engine.inputs[zid]
            state = controller.state
            valid = data.get("actuator_online") and engine.executions[zid].get("status") != "error"
            engine.observe_valve(zid, state.opened if valid else None, now, state.lease_deadline)
            engine.notify_zone(zid, before[zid].last_renewed)
            if engine.history[zid]:
                engine.history[zid][-1]["opened"] = (
                    (state.opened and state.exercise_until is None) if valid else None
                )

    async def target(self, zid):
        engine, config = self.engine, self.engine.zones[zid]
        sync = engine.sync[zid]
        if sync.pending is None:
            return
        try:
            async with asyncio.timeout(5):
                # Read immediately before writing: an older HA/cache value must
                # not masquerade as a physical edit during acknowledgement.
                baseline = (
                    await self.protocol.get_target(config)
                    if config.source_kind == "st1820"
                    else self.adapter.get_target(config)
                )
                sync.old_wall = sync.target = baseline
                engine.inputs[zid]["target"] = baseline
                engine.controllers[zid].state.target = max(
                    config.min_target, min(config.max_target, baseline)
                )
                if config.source_kind == "st1820":
                    await self.protocol.set_target(config, sync.pending)
                else:
                    await self.adapter.set_target(config, sync.pending)
        except (ValidationError, TimeoutError):
            sync.fail("not_confirmed")
            raise DeviceError("setpoint_not_confirmed") from None
