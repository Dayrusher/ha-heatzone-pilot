# Architecture

From 0.4.0b1, `source_kind` selects the legacy ST1820 adapter, a native HA climate, or a temperature sensor. Only ST1820 sources enter calibration RPC. Generic climates use optional native target services; unlinked climates and sensors keep a persisted HeatZone target. Independent humidity and report ages are read through HA.

`ventilation.py` consumes distinct primary reports before regulation, derives absolute humidity only from sufficiently synchronized readings, and maintains a transient airing inference. Configured notices enter the existing notification pipeline. An optional bounded hold closes the valve through the same confirmed actuator path without changing enabled/target preferences. The JS module mirrors this logic for offline simulation. Configuration persists; detection sessions relearn after restart. See [sources and airing](SOURCES-AND-AIRING.md).

One Home Assistant integration entry manages dynamic heating zones. Setup starts empty. Simulation, monitoring, and active control are separate entry modes; saved zone data cannot enable active control. Management WebSocket commands require administrator privileges on the server and carry a revision to reject stale forms.

## Updates and history

The administrator panel subscribes to `heatzone_pilot/subscribe` and coalesces update signals. After a signal it requests current state through the existing authenticated command endpoint. A one-minute fallback also handles older or interrupted connections. Editing dialogs retain their drafts. One Recorder request per minute at most for an unchanged set of overview entities supplies all small charts. The live snapshot omits the real-mode history buffer. The offline simulator keeps up to 1,441 recent points per zone.

The control runner prepares each actuator on first contact, after a changed signature, after communication errors and at least every five minutes during normal operation. It reads output feedback on every cycle. Unexpected adapter failures are isolated by zone. The notification test snapshots destinations while locked and sends outside the regulation lock.

## Modules and data flow

| Module | Responsibility |
| --- | --- |
| `core.py` | Validation, temperature selection, NC/NO, hysteresis, minimum times, lease model |
| `engine.py` | Zones, confirmed preferences, events, persistence, notification policy |
| `synchronization.py` | Setpoint requests and confirmed wall feedback; no offline queue |
| `notifications.py` | Editable rules, delays, zone scope, deduplication, recovery |
| `shelly_adapter.py` | Native device assignments and readings from existing HA integrations |
| `actuator.py` | Routing between supported Shelly RPC outputs and generic HA switches |
| `native_transport.py` | Bounded compatibility bridge to the existing official Shelly RPC connection |
| `hardware.py` | Device protocol, read-back checks, timers, calibration baseline |
| `active.py` | Observe → decide → command → confirm |
| `statistics.py` | Observed open-duration/cycle totals without inventing outage intervals |
| `coordinator.py` | HA scheduling, lock, storage, notifications, state subscriptions |
| `climate.py`, `sensor.py`, `binary_sensor.py`, `switch.py` | Native HA entities |
| `frontend/` | Web component, wizard, monitor, authenticated history, notifications editor |

Active control reads device feedback before evaluating regulation. Independent zones run concurrently with bounded I/O. Only necessary switching or renewal commands are sent. Unconfirmed commands do not advance the last confirmed output or lease optimistically. Notifications are evaluated after execution so repeated failures do not briefly appear recovered. Failed opening attempts back off; closing remains possible.

The transport keeps no extra hosts, device sessions, or Shelly credentials. Its HA-internal compatibility boundary is checked against Core 2026.11.3 and 2026.12.1. See the [device protocol](DEVICE-PROTOCOL.md) for upstream references.

## Temperature and calibration

Manual and fallback corrections are relative to the original device baseline saved before HeatZone Pilot's first correction. Valid external references are averaged. If every reference fails, a valid ST1820 remains usable and this condition is informational. A lease is not renewed without any valid control temperature.

Reference age uses the last report (`last_reported`), not the last value change. The official integration determines native ST1820 availability. Missing display-calibration metadata does not invalidate an otherwise valid native temperature.

Device correction uses the baseline or the reference mean and uncalibrated sensor value. An owned KVS entry preserves the original baseline across HA entry recreation. Pending report timestamps prevent interpreting an old corrected measurement with a newly configured offset. Automatic writes are rate limited; deliberate manual/fallback edits bypass the interval from 0.3.0b6, but still wait for fresh feedback after an earlier correction. Range limits and read-back confirmation remain in effect.

Smoothing restarts from a fresh valid reading after source changes and interruptions. Smoothing, hysteresis, and the experimental 60/30-minute defaults must be tuned together using real heating curves.

## Outages and restart

Summer mode and OFF bypass normal minimum times. A manual disabled-to-enabled edge arms a one-time release of the current closed dwell. Confirmed opening consumes it; failed commands retain it without bypassing retries. Summer mode, an airing hold or a stopped controller clears it. It is not persisted, repeated ON cannot arm it, and minimum open time and subsequent automatic closed dwell remain intact. No valid temperature or confirmable actuator connection means no new lease. Supported Shelly timers run independently of the HA process. A Shelly software reboot can lose the one-shot timer; the persistent return timer starts a new full interval. This does not preserve the old deadline. NC/NO determines the relay state; no physical valve-position feedback is used.

Open outputs, pending commands, sensor measurements, and monotonic lease deadlines are not restored from storage. Configuration, confirmed preferences, calibration metadata, and cumulative statistics are validated before adoption. Restart reads the wall setpoint, actual output, and any device timer again. Stored simulator state cannot replace current hardware feedback.

`ActuatorRouter` uses the selected registered Shelly channel where available. Generic switches use native HA actions and require state feedback; an action acknowledgment alone is insufficient. Their `local_timeout` capability is false, so no local deadline or renewal is invented. They remain valid actuator choices with the limitation disclosed.

## History, statistics, and diagnostics

Real charts use the existing authenticated HA History/Recorder interface and registry-derived entity IDs. Recorder retention and exclusions remain unchanged. Simulation uses only its bounded in-memory session history. Cumulative real open-duration/cycle totals use confirmed observations and are saved periodically; outages are not backfilled. See [entities and history](ENTITIES-AND-HISTORY.md).

Sanitized diagnostics omit zone names, entity IDs, measurements, IP addresses, and credentials. Explicit configuration exports contain user-defined zones, device assignments, and notification destinations. The portable export excludes internal calibration metadata and runtime counters. Hardware/firmware acceptance remains separate from automated software tests.
