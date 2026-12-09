# Device protocol

The software reuses the official Shelly integration's connection. `native_transport.py` is the HA-dependent boundary; `hardware.py` implements the device contract and `active.py` confirms execution. No general-purpose RPC service or additional network client is exposed.

## Actuators

Supported Shelly RPC outputs use the channel bound to the selected registered entity. Startup, input, and timer settings are applied and read back before active regulation. Opening uses `Switch.Set` with polarity-dependent `on` and `toggle_after`; renewal sets the same state again. `Shelly.GetStatus` supplies output, timer start/duration, and device time for remaining-time checks. An unconfirmed timer is a failed command. Closing omits `toggle_after` and checks that no active timer remains. See the upstream [Switch contract](https://shelly-api-docs.shelly.cloud/gen2/ComponentsAndServices/Switch/).

NC means open when energized; NO means open when de-energized. The flip-back timer returns to the opposite relay state. Usable device time is required for verification. A software model does not replace a real firmware test. NO cannot be kept closed during loss of electrical power.

From 0.3.0b5, a persistent automatic timer complements the one-shot command timer: NC enables `auto_off`, NO enables `auto_on`, using `lease_seconds`. The opposite automatic timer is disabled, input is `detached`, and the power-on state is closed. Only differing configuration is written, then checked by read-back. Unconfirmed configuration prevents an opening command.

On Shelly 1 Gen4 firmware 2.2.0, `Shelly.Reboot` was observed to retain the relay output but discard `toggle_after`. With a persistent timer, reboot starts a new full interval (`timer_type: auto_off` or `auto_on`). Short bench tests confirmed autonomous return in both polarities without HA switching commands, and renewal without an extra switch-on count. The old remaining time is not retained; repeated reboots can extend the interval repeatedly. Power loss, OTA updates, a full 24-hour run, and other firmware/devices remain separate tests. No scripts or extra automations are installed.

The old Shelly-1PM model filter was removed in 0.3.0b2. The actual registered `switch` component determines the channel and every Switch call validates it. Shelly 1 Gen4 provides `switch:0` and timers in its [device contract](https://shelly-api-docs.shelly.cloud/gen2/Devices/Gen4/Shelly1G4/); each installation still needs appropriate acceptance testing.

Generic HA switches use `switch.turn_on` / `switch.turn_off`, followed by confirmation through the native entity. No autonomous timer or vendor configuration is installed for this path. Its state can persist during an HA outage. Power sensors are optional; ambiguous assignments remain empty.

## ST1820

The ST1820 exposes service-owned Number components addressed by `owner: service:0` and roles `current_temperature` / `target_temperature`. `Number.Set` writes the target; matching read-back confirms it. `Service.GetConfig` / `Service.SetConfig` read and write calibration. See [ST1820](https://shelly-api-docs.shelly.cloud/gen2/Devices/ShellyX/XT1/LinkedGoSmartHeatingThermostat/) and [XT1 service](https://shelly-api-docs.shelly.cloud/gen2/Devices/ShellyX/XT1/).

Service-owned temperature numbers are Celsius. `temp_offset` follows the display unit. Fahrenheit offsets are differences, converted using factor 1.8 without adding a 32-degree origin.

The original offset is saved once as the baseline. The internal wall value for additional HeatZone Pilot correction is reported temperature minus current device offset plus baseline. Manual and fallback offsets are relative to that baseline. With valid references, the desired device correction is reference mean minus uncalibrated sensor value. This avoids accumulating the integration's own corrections.

If configuration is confirmed before a fresh temperature report arrives, the old report is still interpreted using its old offset. Display feedback may lag, but a valid measurement is not artificially discarded. From 0.3.0b6, deliberate changes to temperature mode or its manual/fallback offset bypass the automatic 15-minute interval. They still wait for fresh feedback after an earlier correction. Resetting to zero restores the saved baseline, not a newly invented baseline. Renaming, changing unrelated regulation settings, or saving identical values does not bypass the interval. Last-processed offset settings are transient process metadata.

The owned [KVS key](https://shelly-api-docs.shelly.cloud/gen2/ComponentsAndServices/KVS/) is `heatzone_pilot_offset_base_v1`. Current firmware rejects dotted keys; this was confirmed on ST1820 2.1.0-xc. If the new key is absent, the old owned key `heatzone_pilot.offset_base.v1` is searched and validated first. Only if both are absent can the current device offset initialize the baseline. Legacy keys are read only, never changed or deleted. A new existing anchor takes priority. Unreadable/invalid metadata are not overwritten and suspend display synchronization without invalidating a genuine native temperature.

## Failures and recovery

- Output and new lease are reported only after device confirmation. Failed requests do not advance the previous confirmed lease.
- No valid control temperature means no renewal. Valid ST1820 fallback remains ordinary usable control data and an informational condition.
- Renewals do not insert an OFF/ON cycle. Repeated errors use bounded retries without resetting the fault duration.
- Setpoint requests read the fresh wall target before writing, require matching feedback, and are not queued offline. See [setpoint synchronization](SETPOINT-SYNC.md).
- HA restart reads current wall setpoint, output, and timer again. It does not restore an unverified output from storage.
- Zone failures do not block independent healthy zones; device I/O has time limits. Simulation never uses the transport.
- The HA-internal bridge is checked against Core 2026.11.3 and 2026.12.1. Its boundary is documented by upstream [ShellyEntryData](https://github.com/home-assistant/core/blob/2026.11.3/homeassistant/components/shelly/coordinator.py) and the [native RPC entity](https://github.com/home-assistant/core/blob/2026.11.3/homeassistant/components/shelly/entity.py). The corresponding [2026.12.1 coordinator](https://github.com/home-assistant/core/blob/2026.12.1/homeassistant/components/shelly/coordinator.py) retains this boundary. Other Core versions need separate checks; isolated contracts do not replace real-device acceptance.
