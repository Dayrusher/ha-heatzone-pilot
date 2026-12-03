# Setpoint synchronization

From 0.4.0b1, sensor-only zones and generic climates with synchronization disabled use a persisted local HeatZone target (`local` status). No target write or synchronization fault is generated for those sources. Generic climates with synchronization enabled use the native HA `climate.set_temperature` action, capability/range checks and subsequent state feedback; no ST1820-specific RPC is issued. ST1820 zones retain the behavior below. See [temperature sources](SOURCES-AND-AIRING.md).

In **Active control**, the ST1820 and HeatZone Pilot zone form a synchronized setpoint pair. The thermostat stays connected through the official Shelly integration. No additional helpers or automations are needed. Simulation uses virtual values; monitoring blocks writes.

## Operation

- **HeatZone Pilot → wall:** Change the setpoint on the zone card or native HeatZone Pilot climate entity. Both use the same device path.
- **Wall → HeatZone Pilot:** Adjust the ST1820 target. Device feedback updates the zone. Changes through the original Shelly climate entity are also adopted once the device reports them.
- **Pending:** The card shows the requested temperature separately. Regulation and the main setpoint display continue using the confirmed value. A second request is rejected while confirmation is pending.
- **Not confirmed:** The last confirmed target remains valid; the failed request stays visible on the card and live monitor. Check the connection and wall value, then explicitly retry if needed.

## Feedback and conflicts

Immediately before writing, the device target is read again. This avoids treating an older HA cache value as a later wall change. A successful write response alone is not confirmation. Pending requests schedule an additional check after one second while ordinary state monitoring continues.

Only matching device feedback confirms the request. If the device instead reports a target different from the fresh pre-write baseline, that wall value wins and ends the pending request. This covers physical edits and device-adjusted targets. Nearly simultaneous operations cannot be ordered exactly using a shared clock.

The confirmation deadline is 15 seconds from the request. Bounded in-flight I/O may affect when the status becomes visible. On expiry, the latest wall value is used and the request is marked unconfirmed. Repeated reports of the unchanged old target do not clear that error; a later changed wall value or a new explicit request does.

Reading a target does not echo it back as a write. Offline requests are rejected and connection loss cancels pending requests. Reconnection or restart adopts the current wall value without replaying stored preferences or old commands.

## Physical device check

After completing setup and explicitly selecting active control:

1. Compare the wall target and confirmed target in the live monitor.
2. Request a different target in HeatZone Pilot; check the pending value, confirmation, and ST1820 display.
3. Change the target on the ST1820; check the live monitor and native HeatZone Pilot climate entity.
4. Change the native HeatZone Pilot climate target and check device feedback.

The user has confirmed basic bidirectional operation. Automated tests use emulated devices; delayed feedback, conflicts, and other firmware still require appropriate installation-specific checks.
