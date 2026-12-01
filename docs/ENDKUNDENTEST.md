# Hardware-free user test

Start with an empty installation. No personal floors, devices, or setpoints are preconfigured. One freely named virtual zone is enough. This document keeps its original filename for existing links.

## Setup

1. Open the standalone browser demo, start the developer simulator, or add the integration in **Simulation** mode.
2. Select **Add zone**, choose a name, and optionally enter a group.
3. Check the virtual hardware and select NC.
4. Choose external reference sensors, two virtual sensors, and a fallback offset of −1.5 °C.
5. Review the experimental 60/30-minute minimum times and 24-hour lease; they are editable.
6. Check the summary. Hardware acceptance must still be marked as pending.
7. Create the zone. No YAML file, helper, or automation is required.

## Reference sensors

Open the simulated device values in the live monitor:

| Input | Expected behavior |
| --- | --- |
| Reference 1 = 21.2 °C; reference 2 = 21.6 °C | Control temperature 21.4 °C |
| Reference 1 unavailable | Use reference 2; information only |
| Both references unavailable; ST1820 = 23 °C; fallback offset −1.5 °C | Control temperature 21.5 °C from ST1820 fallback; no temperature alarm |
| References unavailable and ST1820 offline | No control temperature; temperature fault; no new lease |
| References restored | Use the reference mean again |

## Hysteresis and minimum times

1. Set a low valid reading and advance virtual time until the zone opens. Smoothing may require several virtual minutes.
2. Raise the reading above target. The zone should remain open until the normal minimum open time expires.
3. Let it close, then lower the reading. The minimum closed time should prevent immediate reopening.
4. Summer mode or zone OFF should close an open zone immediately, before the normal minimum open time expires.

## Watchdog model

1. Create a heating demand with a valid temperature. For NC, the relay should be ON.
2. Check the remaining heating lease.
3. Simulate an HA outage and advance by 24 hours.
4. The virtual local timer should close the zone and record expiry.
5. No central renewals or real messages should occur during the simulated pause.
6. Restore HA. Normal regulation should resume after valid evaluation and any remaining minimum closed time.

This is a software model, not an outage test on a real Shelly.

## Setpoints and NO

- Change the target in the overview and then the simulated wall target. Both directions should converge in the display.
- Mark the simulated ST1820 offline and request a new target. The request should fail and must not be replayed later.
- Create a second virtual NO zone. An open valve should correspond to relay OFF; a closed valve to relay ON.

## Notifications and usability

- Add, edit, and remove a rule; restrict one rule to a single zone.
- Turn notifications off globally. Regulation and the lease model should continue.
- Trigger a test notification. Simulation records it only in its event log.
- Try English/German and light/dark appearance.
- Export the configuration and verify that it contains only your own virtual test data.

Record the version, steps, and expected/actual behavior when reporting a fault. A screenshot may help. Credentials and complete unredacted HA diagnostics are unnecessary.
