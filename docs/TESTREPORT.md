# Test report — HeatZone Pilot 0.5.0b1

Updated 13 December 2026. This release was developed and tested in isolated software environments. The user separately reported normal operation after personally upgrading HA to 2026.12.1; that report is initial field feedback, not a complete hardware retest. Generic source and airing checks used emulated devices, the offline browser, and isolated Core only; personal HA was not installed, configured or updated. The active protocol path is implemented and tested with independent device emulation. Authorized short Gen4 timer/reboot and ST1820 KVS tests took place on 30 November; settings were restored afterward. The 1 December offset-delay investigation was read only. The 0.3.0b7 card/timing checks used only the local virtual browser demo; personal HA and devices were not changed. On 2 December, the user accepted the 24-hour and ST1820 offset/display items; authorized real HA and 1PM Gen3 software restarts recovered successfully without a thermal actuator. See the hardware plan for limits and observations.

## Automated results

| Check | Environment | Result |
| --- | --- | --- |
| Domain logic, failures/boundaries, simulator, protocol, packaging | Python 3.12.16, unittest | 185 passed |
| Isolated HA adapter contracts | Python 3.14.2, HA Core 2026.11.3 and 2026.12.1 | 63 passed on each version |
| Frontend, history, browser simulator | Node, node:test | 61 passed |
| Installed ZIP, real HTTP/WebSocket/Recorder/entity lifecycle | Isolated Core 2026.11.3 / frontend 20261028.8 and Core 2026.12.1 / frontend 20261125.5, loopback | Initial startup and separate-process restart passed on each version |
| Python lint/format | Ruff 0.17.6 | Passed |
| JavaScript/CSS format | Prettier 3.7.4 | Passed |
| Python syntax | compileall | Passed |

Total: **309 distinct tests plus four Core system scenarios. The 63 HA adapter tests run on both Core versions**. The production manager uses the same ActiveRunner/ShellyProtocol exercised by emulated-device tests. Published commit results, including HACS and Hassfest, are available in [GitHub Actions](https://github.com/Dayrusher/ha-heatzone-pilot/actions).

## Comfort and diagnostics in 0.5.0b1

Fifteen browser/Python traces compare 424 checkpoints. Exercise checks cover both seasons, NC and NO, idle timing, interruption, handover to heating and exclusion from recorded heating. A simulated HA zone tracks a selected opening sensor. The system tests verify global demand changes and entity lifecycle. New tests include 500 seeded changes in mode and contact inputs, timer thresholds, conflicting offset feedback, legacy imports, isolated failures and readback checks. Other tests cover linked battery entities, simulated notification services, admin subscriptions, gap-aware summaries, zone copying and conditional chart layers. The installed ZIP serves the new frontend module and delivers real admin subscription events in isolated Core. Physical contact behavior, mobile push delivery, touch gestures on a handset and thermal response require separate checks.

## Manual OFF/ON and HA 2026.12.1 in 0.4.0b4

Six additional domain tests cover NC/NO manual reopening, the next automatic closed period, repeated ON, missing temperatures/actuators, summer/airing/controller holds, no observed closure, and restart without replay. Two protocol tests cover confirmed output and failed commands with retained intent and unchanged retry backoff. One HA adapter test invokes the native climate OFF/HEAT methods. Two additional differential traces compare the browser and Python behavior.

The installed-ZIP scenario exercises native climate OFF/HEAT via real HTTP with a 30-minute minimum closed time, confirms immediate heating and zero blocked time, and restores OFF before the separate-process restart. CI runs both adapter and installed-Core checks for 2026.11.3 and 2026.12.1 with their matching frontend packages. These are isolated software tests; no personal installation or physical relay was changed.

## Larger chart, soft lines and zoom in 0.4.0b3

An additional navigation test verifies that the unified Overview exposes every zone control, routes a legacy Zones action to Overview, and retains closure and confirmation checks for removal.

Seven additional history/frontend tests verify time zoom bounds and focus, minimum span, pan clamping, reset, cached rendering without HA calls, unchanged raw samples, empty history and zone isolation. Shape-preserving cubic paths are sampled between all adjacent observations to check that spikes remain at their recorded values and no overshoot is introduced; missing/unordered points split paths. Every data-gap and target boundary survives reduction. The bundled offline frontend also exercises the actual zoom/reset controls and Soft lines change handler, keeping the local target unchanged. The taller layout's tooltip markers and percent axis are checked against the new geometry. These changes do not modify any backend regulation settings.

## Heating track in 0.4.0b2

Five new history tests cover boolean Recorder values, initial states, unavailable/invalid gaps, interval clipping, one-second phases through large reductions, timeline-only charts and simulator period boundaries. Tooltip tests cover open/closed/unknown states. One additional HA test resolves a renamed valve binary entity without a numeric unit. Installed-Core tests query the renamed binary sensor through real Recorder and assert both open and closed states. A domain test ensures unavailable actuator feedback does not become a confirmed history state.

## Sources and airing in 0.4.0b1

Twenty domain tests cover inference, distinct/stale/out-of-order reports, absolute-humidity physics, skew, thresholds, confirmation/recovery, notice timing, bounded NC/NO pause, unchanged preferences, reset and restart. Ten HA adapter tests cover sensor-only control, Fahrenheit/Kelvin, battery ages, optional humidity, native climate services/feedback, capability limits, legacy defaults and no ST1820 calibration RPC for generic sources. The actual frontend wizard and live airing settings/reset are exercised in the standalone bundle. Differential testing compares ten traces and 369 command checkpoints. Installed-Core tests also verify the new binary entity, native local target, live pause/resume, saved settings and fresh learning after process restart. These are software checks, not a validation of real-room detection accuracy.

## Humidity history in 0.3.0b9

Humidity is loaded through the existing zone sensor's registered entity ID, including renames and percent-unit fallback before the state is available. Tests cover independent percent/temperature scales, zero, invalid readings, missing reports, humidity-only plots, spike/gap-preserving reduction, and tooltip/marker positions. Both simulators now record humidity and mark ST1820 outages as gaps. An isolated real-Core test renames the humidity entity and reads its percent history from Recorder through the authenticated WebSocket API. Personal HA and device settings are untouched by this update.

## Reference test results in 0.3.0b8

The Documentation panel now renders the evidence status supplied by the backend instead of labeling every item pending. User acceptance and observed bench checks have distinct labels, and the panel states that these are reference-setup results rather than automatic acceptance of every installation. A bilingual rendering test and browser/Python differential checks cover the change. Control behavior is unchanged.

## Card controls and message timing in 0.3.0b7

Six additional frontend tests verify the power switch in Overview/Zones, disabled monitoring controls, pending feedback without optimistic state, duplicate-click suppression, the edit warning surviving refresh for 15 seconds, server-side rejection timing, replacement errors, timer cleanup, and open/unknown output blocking editing despite an OFF preference. One additional HA manager test verifies that failed closure keeps the edit guard and that reconnection/confirmed closure permits saving.

The standalone browser was also operated through its visible UI: a virtual NC zone with a 60-minute minimum open time was heated, editing produced the warning across background refresh, the notice expired on its 15-second timer, the card switch closed immediately at unchanged simulation time, and the wizard opened after closure. Both card pages, light/dark appearance, Space-key switching, and English/German labels were checked. This is a local simulation test, not a physical switching or mobile acceptance test.

## Device protocol coverage

43 Python tests cover protocol and active execution. Independent emulation implements relay states, timers, device time, delayed temperature/setpoint reports, configuration, and KVS without importing HA or the controller.

- NC/NO output polarity, local expiry, same-state renewal without additional transitions, closing/cancellation, missing timers, malformed status, missing time, unconfirmed configuration, and failed commands without optimistic leases/counters.
- Summer/OFF overriding normal minimum times; loss of valid temperatures stopping renewal; valid ST1820 reference fallback remaining informational; independent zones despite failures.
- Original offset baseline, no repeated addition after reports/restart/entry recreation, Fahrenheit differences with Celsius virtual numbers, stale report handling, write/range limits, and valid measurements surviving missing display metadata.
- Setpoint read-before-write, delayed matching confirmation, physical edits winning conflicts, missing confirmation remaining visible, offline cancellation, no replay/echo, and bounded failure retries.
- Real open-duration/cycle statistics from confirmed observations, persistence of totals only, and no outage backfill or phantom cycles.

Version 0.3.0b5 added software-reboot reproduction: relay retained while the one-shot timer disappears, followed by NC/NO recovery with a new persistent timer interval. Tests also cover unchanged configuration avoiding repeated writes, duration changes, no reopening after cancellation, dotted-key rejection, baseline migration, damaged anchors without overwrite, owned KVS restrictions, and selected-channel timer configuration.

Version 0.3.0b6 added four protocol tests for rapid −5 → +5 → 0 manual edits, pending old reports without double correction, Celsius/Fahrenheit with an unchanged original baseline, and fallback changes while renaming cannot bypass automatic limits. A HA manager test exercises the same `save_zone` command as the UI. Rapid-change tests reproduced the 15-minute failure before the correction.

## HA adapter contracts

The 58 adapter tests use real Core classes for configuration flow, entities, storage, and WebSockets. External I/O/registries are isolated at their boundaries. Coverage includes admin requirements, stale revision rejection, validation, lifecycle/startup failure cleanup, asset registration, passive write locks, real Store round trips, no restored open output/deadline, and cleanup of tasks queued during an in-flight shutdown.

They also check empty active setup without device calls, reuse of the official Shelly connection, rejection of foreign RPC/keys/unavailable entities, generic HA switches with delayed state feedback, local-timeout disclosure, correct Shelly channel binding, and command recovery. Setpoint tests include real HA timer scheduling without waiting for the normal 30-second tick.

These are not a running HA server or real Shelly connection. On Windows, one unrelated Bluetooth type required by an HA OAuth helper import is substituted; the integration does not use Bluetooth. The native connection bridge is checked against Core 2026.11.3 and 2026.12.1 internals.

## Isolated real-Core scenarios

`tests_system/run_ha_system.py` installs the integration ZIP into a dedicated test configuration and verifies its actual import path. The server binds to loopback only; no personal HA or device connection is used.

1. Initial process: real HTTP config flow and empty setup; zone/native entity creation; climate setpoint/OFF; new binary/numeric entities and translations; real SQLite Recorder returning compressed authenticated WebSocket history; stale editor and non-admin rejection; packaged panel serving.
2. Fresh restart process: automatic stored entry reload; target/OFF preserved without an old lease/output; device rename; actual HTTP entry reload without duplicate entities; zone and native entity deletion.

Each scenario is run on both tested Core versions, and reports include Core/frontend versions. Both phases stop Core, cancel listeners/timers, reject later commands, and fail on unexpected background errors. Deliberate authorization-denial logs are narrowly expected. The Shelly stack, Bluetooth, and external discovery are not started; this tests simulation with real Core subsystems, not a complete native Shelly stack. GitHub also runs the scenarios on Linux. The Windows launcher is not a production support claim.

## Long-run simulation, frontend, and coverage

`python tools/run_scenarios.py --output scenarios.json` processes seven zones over seven virtual days in minute steps: 70,567 zone evaluations covering NC/NO, reference/ST1820 modes, stale data, outages, a 30-hour controller pause, summer mode, disabled zones, and restart. Checked invariants passed. This is not a seven-day hardware run or validated thermal building model.

Coverage 7.18.0 measured **94% statement coverage over 1218 statements** across `core.py`, `engine.py`, `notifications.py`, `synchronization.py`, `hardware.py`, `active.py`, `statistics.py`, and `ventilation.py`. HA adapters and frontend are excluded from that percentage.

Frontend tests cover English/German text, active/passive permissions, HTML escaping, missing values, periods/calendar boundaries, gaps/unit conversion, reduction, hover/touch/keyboard tooltips, and rejecting stale history responses. Twelve browser differential traces compare 405 command checkpoints with Python. The standalone file is tested with a DOM stand-in and no network/module loader. The user completed its interactive test and accepted the six-pixel heating indicator. A local browser check additionally confirmed the history period selector and tooltip; a full mobile visual audit is not claimed.

## Physical evidence and remaining limits

See the [hardware test plan](HARDWARE-TESTPLAN.md) for precise firmware-specific observations. Short Gen4 2.2.0 timers, renewal/cancel, and persistent software-reboot recovery for NC/NO relay logic passed without a thermal actuator. ST1820 2.1.0-xc KVS read/write was checked. The user confirmed setup, switching, and basic bidirectional setpoints.

A full 24-hour run, power interruption, OTA reboot, wiring/mechanical position, complete display correction, and regulation of an actual heating circuit remain open. The 0.3.0b6 fix still needs its physical display round trip. Hysteresis, smoothing, and experimental minimum times are not yet tuned from real heating curves. Software results do not replace these acceptance checks.
