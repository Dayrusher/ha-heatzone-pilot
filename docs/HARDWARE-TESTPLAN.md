# Hardware checks and remaining acceptance tests

Status: 2 December 2026. Short bench tests were authorized on 30 November using a Shelly 1 Gen4 **without an attached thermal actuator**. These observations apply to that setup, not every installation. Software and short-duration passes are not full hardware acceptance. Simulation remains the default; active control requires explicit selection.

## Observed bench results

- The user confirmed Gen4 switching and bidirectional ST1820/HeatZone Pilot setpoint synchronization.
- Gen4 firmware 2.2.0: a 20-second one-shot timer switched OFF autonomously. Same-state renewal moved the deadline without incrementing the switch-on count. Closing canceled the timer without later reopening.
- Fault found: software reboot during `toggle_after` retained the relay output but lost the timer, despite `initial_state: off`. This is not a power-loss result.
- Correction introduced in 0.3.0b5: persistent NC `auto_off` (30 s) and NO relay-logic `auto_on` (20 s) restarted after software reboot and autonomously returned to the closed relay state. Only read requests occurred before expiry; no HA switching commands were sent. NO was tested as inverted electrical relay logic without a physical NO actuator.
- Renewal with the persistent timer enabled did not add a switch-on count. Closing removed the one-shot timer. This is not an oscilloscope measurement of electrical impulses.
- `auto_off_delay: 86400` was accepted and read back with the auto-timer disabled, then restored. This verifies parameter acceptance, not an uninterrupted 24-hour run.
- The persistent timer starts a new full interval after every software reboot. The previous remaining time is not retained; repeated reboots can restart the interval repeatedly.
- ST1820 2.1.0-xc rejected the dotted KVS key with error -103. The new key without dots was written and read back successfully, then the test entry was removed. Device offset stayed at 0 °C. This was not a full offset/display test.
- Existing controllers were temporarily paused for timer isolation, then restored. Device configuration and output were restored; no new integration version was installed into the user's HA during these checks.
- On 1 December, the user reported a successful first manual −5 °C correction followed by blocked edits within 15 minutes. Read-only inspection confirmed `offset_rate_limited`. Version 0.3.0b6 fixes the software behavior. On 2 December, the user confirmed that offset editing and the physical display now work correctly.

On 2 December, the user accepted the 24-hour timer and ST1820 offset/display items as complete for the reference setup. This is recorded as user acceptance; the agent did not independently observe an uninterrupted 24-hour run.

## Restart verification on 2 December

The current reference zone used a **Shelly 1PM Gen3, firmware 2.2.0**, with no thermal actuator attached, and HeatZone Pilot 0.3.0b7.

- A real Home Assistant Core restart completed. The existing zone, enabled preference, target, original calibration baseline, and cumulative usage loaded again. The current wall target was adopted and regulation resumed from fresh feedback, without setting the installation up again.
- The 1PM was rebooted through its existing HA restart button while its output was ON. After reboot, device uptime was 5 seconds, output remained ON, `source` was `init`, and the persistent `auto_off` timer reported 86400 seconds. The switch-on count remained 2.
- HeatZone recorded the brief actuator outage and recovered approximately 11 seconds after the restart request. Live feedback again confirmed the relay, timer, and synchronized target/offset. No target, offset, timer duration, actuator assignment, or mode was changed for this test.
- After recovery, normal five-minute renewal changed the 1PM timer start to a later timestamp and its type to `toggle_after`, with output still ON and the switch-on count still 2. This confirms renewal without an extra cycle in device feedback; it is not an oscilloscope measurement.
- A software reboot starts a new full timer interval. This verifies recovery and a running persistent timer, not expiry after a complete day.
- Runtime switching locks and smoothing state are not persisted. A minimum-closed-time wait before the HA restart was not continued afterward; control was recalculated from current feedback and demand. Configuration values themselves remained unchanged.

Still separate: power loss, OTA reboot, mechanical position, multiple channels, and other firmware.

## ST1820 checklist

- Verify model, firmware, entities, target limits, and step size.
- Change targets at the wall and in HA; test simultaneous edits, rounding, delays, and lost confirmations.
- Disconnect/reconnect: adopt the current wall target without replaying offline commands.
- Check device/HA restart and whether reported temperature already includes device calibration.
- Check offset range, step, persistence, acknowledgment, fresh temperature reports, and physical display.
- Exercise repeated manual edits (−5 → +5 → 0) and return to the stored original baseline.
- Verify that automatic reference correction cannot accumulate its own offset.
- The wall thermostat's internal relay/heating icon can differ from the actual HeatZone Pilot actuator. A firmware-supported independent relay-disable mode has not been confirmed.

## Supported Shelly RPC outputs

- Verify firmware, selected channel, and isolation from other channels.
- Use short timers first. The reference setup's 24-hour item has user acceptance; verify the duration separately on other hardware.
- Renew repeatedly without an intermediate relay cycle and check actual timer feedback.
- Interrupt HA and network separately; verify autonomous return without further HA commands.
- Test software reboot, power interruption, and firmware-update reboot separately.
- Treat NC/NO separately; NO cannot remain closed without power.
- Identify competing cloud control, automations, physical input, and manual commands.
- Summer mode and zone OFF must establish and confirm the closed output state immediately.

## Generic HA switches and complete installation

- Check state feedback, unknown/unavailable behavior, OFF/summer mode, delayed commands, and recovery. A missing local timeout must remain clearly disclosed; no autonomous shutdown may be claimed.
- Check one real heating circuit before multiple independent zones. Power metering is optional.
- Lose every reference: use valid ST1820 plus fallback offset, information only, and normal supported lease renewal.
- Lose ST1820 too: temperature alarm and no renewal.
- Test actual notification recipients and delivery failures.
- Observe heating curves for several days before tuning hysteresis, smoothing, and the experimental 60/30-minute values.
- Separate heat-source control remains independent; HeatZone Pilot does not control the boiler/heat pump.

## Example actuator specification

The supplied actuator photos show 230 V AC, NC, 1 W, maximum 550 mA inrush, and 4 mm stroke. These are not hardcoded universal requirements. Electrical sizing and mechanical valve compatibility are separate from software testing.
