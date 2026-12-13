# HeatZone Pilot

**Room-by-room underfloor heating control for Home Assistant**, using a temperature sensor or thermostat, a suitable Home Assistant switch actuator, and optional reference sensors. ST1820-specific display calibration remains available. Shelly 1 Gen4 is supported through the official Shelly integration; power metering is optional.

**Current public beta: [0.4.0b4](https://github.com/Dayrusher/ha-heatzone-pilot/releases/tag/v0.4.0b4). Tested compatibility targets: Home Assistant Core 2026.11.3 and 2026.12.1.** For beta downloads, open [Releases](https://github.com/Dayrusher/ha-heatzone-pilot/releases) and enable prereleases in HACS.

The interface supports English and German. Public documentation, contribution forms, and release descriptions are maintained in English.

## New in [0.5.0b1](docs/releases/0.5.0b1.md)

- Optional valve exercise opens an idle valve for five minutes after 14 days closed, year-round. The central heat demand binary sensor excludes these movements.
- Optional window contacts can remind you after 10 minutes. A separate switch enables heating pauses. Linked battery sensors warn at 20% or when a low-battery flag turns on.
- Vacation can cap the target for the entire installation or one existing group. Frost mode replaces the target in one enabled zone. Both modes are optional.
- Overview shows humidity, primary reading age, heating time, daily starts, a 24-hour chart, direct target controls and a diagnostic explanation.
- History includes a second zone for comparison, filtering and fault overlays, calendar days, clickable lines, wheel and pinch zoom, statistics and CSV export.
- Copy a zone or export and preview settings for import into an empty installation. Test saved notification destinations directly.
- See [setup and testing](docs/COMFORT.md) for mode priorities, defaults and limitations.

## Features

- An empty, five-step setup wizard with dynamic zones and optional floor/group names.
- One Overview for daily use and zone management: ON/OFF, targets, editing, live monitoring, airing settings and removal. Confirmed closure is required before editing/removal, with a readable 15-second warning when blocked.
- Normally closed (NC) and normally open (NO) actuators. Valve state is inferred from relay state and polarity; there is no physical valve-position measurement.
- Manual temperature correction or the average of valid reference sensors. If all references fail, a valid primary-source reading remains usable, with an optional fallback offset. This produces information, not a temperature alarm. A temperature alarm requires the loss of every valid temperature source.
- Hysteresis, adjustable temperature smoothing, and configurable minimum open/closed times. The 60/30-minute defaults are experimental starting values, to be tuned together using actual heating curves. Summer mode, zone OFF, and an enabled airing pause close it immediately.
- [Sensor-only control and optional airing detection](docs/SOURCES-AND-AIRING.md): use a Shelly H&T without an ST1820, configure notices/reminders and detection thresholds, and opt into a bounded heating pause. Both detection and automatic pause start disabled.
- Bidirectional [setpoint synchronization](docs/SETPOINT-SYNC.md), for ST1820 and optionally other compatible HA climates, confirmed by device feedback. Sensor-only zones store their target locally. Pending and failed requests remain separate from the confirmed setpoint. Offline requests are not replayed.
- ST1820 display correction with a saved original calibration baseline, device read-back, and write limits. Deliberate manual offset changes bypass the automatic 15-minute interval from 0.3.0b6 onward.
- Native climate, sensor, binary sensor, and summer-mode switch entities for dashboards and automations.
- A live monitor, editable notification rules, configuration export, privacy-filtered diagnostics, and interactive temperature/humidity [history charts](docs/ENTITIES-AND-HISTORY.md).

History offers a larger chart, optional shape-preserving soft lines, +/− time zoom, left/right pan and whole-period reset. Its valve-state track runs below the curves: amber while open, gray while closed, and dashed when unknown. It follows the selected time range and retains short heating phases during chart reduction. This uses the existing valve binary sensor in Recorder, not measured heat flow.

## Operating modes

| Mode | Behavior |
| --- | --- |
| Simulation (default) | Virtual temperatures and outputs, optional live window contact readings, no real push notifications |
| Monitoring | Read existing devices without writing to them |
| Active control | Control assigned actuators, synchronize setpoints, and adjust the ST1820 device offset |

Every installation starts with zero zones. The mode belongs to the integration entry; importing saved zone data cannot enable active control. No personal rooms, devices, or temperature presets are supplied.

## Requirements

You need HeatZone Pilot and the existing integrations for your selected temperature source and switch actuator. Use the **official Shelly integration** for native Shelly devices, including the ST1820 or H&T. You do not need to create helpers, separate automations, a Generic Thermostat, an MQTT broker, or a Node-RED flow.

Actuators are selected by their Home Assistant entities and capabilities, rather than a model whitelist. Existing integrations retain responsibility for device connections and credentials.

| Actuator connection | Commands and confirmation | Shutdown independent of Home Assistant |
| --- | --- | --- |
| Supported Shelly RPC switch, including Shelly 1 Gen4 through the official integration | Read-back of the selected channel, relay state, and timer | Device timers are configured and checked |
| Suitable generic HA `switch`, such as a Zigbee or Matter relay | Native HA switch action followed by state confirmation | No device-side timeout is configured by HeatZone Pilot |

Without a supported local timer, the last output state can persist if HA or its connection fails. Setup and the live monitor disclose this limitation; unsupported lease controls are hidden. NC/NO, hysteresis, minimum times, summer mode, and OFF still operate while the controller and actuator connection are available. Configuration switches and HeatZone Pilot's own switches are excluded from actuator selection. A Shelly connected through Matter uses the generic path; Shelly RPC timers require the official Shelly integration.

Home Assistant has no general public Shelly action for the required atomic relay-state-plus-timer command. `native_transport.py` therefore contains a small compatibility bridge to the existing `ShellyEntryData.rpc.device.call_rpc` connection. This boundary is checked against Core 2026.11.3 and 2026.12.1, uses no additional device sessions or stored credentials, and requires separate compatibility testing for other Core versions.

## Install with HACS

1. In HACS, open **Custom repositories**.
2. Add `https://github.com/Dayrusher/ha-heatzone-pilot` with category **Integration**.
3. Enable prerelease versions and download **HeatZone Pilot**.
4. Restart Home Assistant.
5. Open **Settings → Devices & services → Add integration → HeatZone Pilot**.
6. Choose **Simulation** for the first test, then create your own first zone.

No Python installation is needed on your PC. HACS manages the integration files. Inclusion in the default HACS repository list has not been claimed; use the custom repository above.

For updates, read the release notes, create an HA backup, download the new version in HACS, and restart HA. Reload the entire HA browser tab afterward to replace any older frontend still running in that tab. **Keep the existing integration entry:** zone settings are stored separately from program files. Removing the integration entry deletes its saved configuration.

Manual installation is also possible: extract `custom_components/heatzone_pilot` from the integration ZIP into your HA configuration directory, restart HA, and add the integration. Follow the [hardware-free user test](docs/ENDKUNDENTEST.md) before choosing active control.

## Try the interface without installing anything

Download the standalone HTML browser test from [Releases](https://github.com/Dayrusher/ha-heatzone-pilot/releases) and open it in a browser. No Python, Home Assistant, server, internet connection, or hardware is required. Older releases name this file `HeatZone-Pilot-Browsertest.html`; future builds use `HeatZone-Pilot-Browser-Test.html`.

Start with **Add zone**. All readings and outputs are virtual. Reloading starts an empty session; configuration can be exported locally. The HTML file bundles the real frontend with a JavaScript port of the simulation logic. Its content security policy blocks network access. Automated differential tests compare it with the Python simulator. This is an interface and simulation test, not an installed HA integration or a physical heating model.

## Device configuration and limitations

Active control configures supported Shelly RPC outputs with a detached input, a closed power-on state (NC OFF / NO ON), and a persistent return timer matching the configured lease duration: NC `auto_off`, NO `auto_on`. The other automatic timer is disabled. Configuration is read back and unchanged settings are not rewritten on every poll. Protection thresholds, networking, and any separate boiler or heat-pump controller remain outside this integration's scope. A required reboot is reported; the integration does not reboot the device itself.

Opening and renewal use the same relay state with `toggle_after`; renewal does not insert an OFF/ON pulse. The output and timer must be confirmed before a new lease is reported. Closing cancels and checks the flip-back timer. The default lease is 24 hours, renewed every five minutes while valid regulation succeeds. This is not a standalone frost-protection or backup controller.

**Shelly software reboot:** On a tested Shelly 1 Gen4 running firmware 2.2.0, a deliberate reboot retained the relay output but lost the one-shot timer. The persistent return timer starts a **new full interval** after reboot. It does not preserve the old remaining time, and repeated reboots can restart the interval repeatedly. Short NC/NO relay-logic tests passed without an attached thermal actuator. A full 24-hour run, power interruption, firmware-update reboot, other devices, and physical valve behavior remain separate tests. NO cannot be kept closed without electrical power.

**ST1820 calibration:** The original device offset is stored in HA and in the dedicated KVS key `heatzone_pilot_offset_base_v1`. A readable legacy dotted key is migrated without changing the original baseline. Invalid or unreadable metadata are not overwritten. Automatic correction uses a 15-minute interval and a 0.1 °C threshold; deliberate manual/fallback edits bypass that interval, while still waiting for a fresh report after the previous correction. A zero additional offset restores the original baseline. Device writes are limited to ±5 °C; a valid control temperature remains usable even if display correction exceeds that range. See the [device protocol](docs/DEVICE-PROTOCOL.md).

## Validation status

Version 0.5.0b1 passed **309 distinct automated tests** and four additional isolated HA Core system scenarios (startup and restart on each tested Core version). These cover domain logic, emulated device RPC, HA adapters, frontend behavior, and the installed ZIP through real HTTP/WebSocket/Recorder interfaces. [GitHub Actions](https://github.com/Dayrusher/ha-heatzone-pilot/actions) provides the published validation results, including HACS and Hassfest.

Short real Gen4 timer/reboot tests and ST1820 KVS checks are documented separately. The user confirmed relay switching, bidirectional setpoints, and ST1820 offset/display operation, and accepted the 24-hour timer item. Real HA and 1PM Gen3 software restarts and subsequent timer renewal were checked on 2 December without a thermal actuator. Humidity history uses the existing recorded sensor; no extra hardware is required. This is a public beta with a [specific hardware test plan](docs/HARDWARE-TESTPLAN.md), not a claim that every installation, firmware, or newer HA version has been validated.

## Development

Python 3.12 or later is required for the local simulator and domain tools:

```sh
python tools/simulator.py
```

Open `http://127.0.0.1:7084`. The server binds to loopback only, starts empty, keeps its data in memory, and stops with Ctrl+C.

```sh
python tools/build_browser_demo.py --output build/HeatZone-Pilot-Browser-Test.html
python tools/prepare_metadata.py
python -m unittest discover -s tests -v
node --test tests/frontend.test.js tests/history.test.js
python tools/run_scenarios.py --output scenarios.json
python -m compileall -q custom_components tools tests tests_ha tests_system
ruff check .
ruff format --check .
```

HA adapter tests use Python 3.14.2 and each of `homeassistant==2026.11.3` and `homeassistant==2026.12.1`: `python -m unittest discover -s tests_ha -v`. Coverage applies only to the HA-independent domain/protocol/orchestration modules. Browser differential tests additionally require the fixtures generated by `tools/browser_fixtures.py`; see the quality workflow for the environment variables and complete commands.

For isolated Core tests, also install `home-assistant-frontend==20261028.8` and run each phase in a separate process:

```sh
python tools/package_release.py --output build
python tests_system/run_ha_system.py --package build/HeatZone-Pilot-0.5.0b1-Integration.zip --config hzp-system-test --report build/core-initial.json
python tests_system/run_ha_system.py --package build/HeatZone-Pilot-0.5.0b1-Integration.zip --config hzp-system-test --phase restart --report build/core-restart.json
```

The first phase needs an unused `hzp-system-*` directory; restart uses the same directory. The server binds only to `127.0.0.1:7183` and stops after the scenario. The real Shelly stack and external discovery are not started. The Windows test launcher is not a claim of supported production HA installation on Windows. Packaging excludes internal notes, personal configuration, downloaded dependencies, runtimes, and caches.

## Documentation and support

- [Architecture](docs/ARCHITECTURE.md)
- [Device protocol and upstream references](docs/DEVICE-PROTOCOL.md)
- [Parameters and units](docs/PARAMETERS.md)
- [Hardware-free user test](docs/ENDKUNDENTEST.md)
- [Temperature sources, H&T setup, and airing detection](docs/SOURCES-AND-AIRING.md)
- [Setpoint synchronization](docs/SETPOINT-SYNC.md)
- [Entities, counters, and history](docs/ENTITIES-AND-HISTORY.md)
- [Hardware checks and remaining acceptance tests](docs/HARDWARE-TESTPLAN.md)
- [Test report and scope](docs/TESTREPORT.md)
- [Changelog](CHANGELOG.md)
- [Publishing and updates](docs/PUBLISHING.md)

Report bugs and feature requests in [GitHub Issues](https://github.com/Dayrusher/ha-heatzone-pilot/issues). Include the version, operating mode, reproduction steps, and expected/actual behavior. Do not publish credentials, tokens, private addresses, or complete unredacted HA logs.

Licensed under the [MIT License](LICENSE).
