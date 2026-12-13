# Comfort controls and testing

## Try a window without touching a relay

1. Open the offline HTML file in a browser. Add a zone and choose **Virtual window** in **Hardware**. Keep the pause option off and set the reminder to one minute.
2. In **Live monitor**, edit the virtual inputs and mark the window open. Advance the clock by a minute. Look for an open-window reminder in the event list. The heating preference stays unchanged.
3. Close the window in the virtual inputs, then reopen it to start another reminder. To try automatic pausing, switch the zone off, enable the pause in **Manage → Edit**, and switch it on again. An open contact requests immediate closure. After the last open contact closes, normal demand and dwell rules apply.

## Exercise idle valves in either season

Enable **Valve exercise** in step 4, **Regulation**, for each zone that needs it. The default is off. An enabled zone with 14 days of observed closure can open for five minutes in summer or winter. A season change preserves the countdown. A normal opening restarts it from the next closure. Turning the zone off or losing actuator feedback resets tracking. A restart can restore saved remaining time. Time offline is excluded.

Only one exercise starts at a time. Unknown or open selected contacts, missing temperature, missing output feedback and active airing holds inhibit exercise. If the valve is already open for heat, the integration leaves it alone. Heat demand during exercise takes priority. A compatible timed actuator gets a short device timer and can switch to its normal heating lease without a closing pulse. A generic switch needs Home Assistant online to close it. The close command runs on the first control cycle at or after five minutes. Water can still circulate if the heating system is already running.

For a quick test in simulation, keep the current temperature above the target with the zone enabled. Leave any selected contact closed. Use **+ 7 days** twice in Live monitor. Look for the exercise status and check the central heat demand. Advance five minutes to see the valve return to closed.

## Central heat demand

The global binary sensor **HeatZone Pilot Central heat demand** is on when at least one enabled zone is confirmed open for heating, including its minimum open time. A blocked start, a failed output confirmation or a maintenance opening does not request heat. Summer mode and a paused simulation produce OFF. Monitoring alone has no controller demand and reports unknown. This signal is available to automations. HeatZone does not switch a boiler or pump automatically. In simulation the demand is simulated.

## Check a physical contact

In the Home Assistant simulation you can select actual opening contacts in the hardware step and read their live states with a virtual heating actuator. Choose either the virtual window or one or more live contacts. The standalone HTML file has no Home Assistant connection. You can enter a contact entity ID to prepare an assignment for export, and the window state stays simulated.

In Home Assistant verify that the opening entity reads ON when the window opens and OFF when closed. In HeatZone use **Manage → Edit → Hardware**. If editing is blocked, switch the zone off and wait for confirmation. Select the corresponding binary sensor and leave automatic heating pause off for the first check. Save the zone, then restore the desired ON/OFF preference. Verify the open and closed indications before depending on reminders.

Any confirmed open contact starts one shared timer. A closed indication requires every selected contact to be closed. An unavailable contact with no confirmed opening produces an unknown indication. Only a confirmed opening requests a pause. An interruption resets the reminder timer. Temperature and humidity inference can be left disabled. If enabled separately, its pause and reminders are independent.

## Check notification delivery

Save targets in **Notifications** and enable notifications. **Test notification** creates a local Home Assistant notification and invokes each saved target. Check actual receipt at the destination. Service acceptance alone does not confirm delivery. Simulation only writes an event.

Battery monitoring reads battery entities linked by Home Assistant device ID to the thermostat, temperature, humidity, reference or contact sensors. Diagnostics lists the available batteries. A low reading produces one notification until recovery within the current session. A restart can produce a fresh warning. Devices without linked battery entities cannot report battery health here.

## Understand a heating decision

**Diagnostics** shows the effective target, filtered measurement, start and stop thresholds and any current hold. At a 21 °C target with 0.3 °C cold tolerance and 0.2 °C hot tolerance, the thresholds are 20.7 °C and 21.2 °C. Between them the current state is retained.

Vacation applies a cap to all zones or one named group. Frost mode replaces the target in its zone and takes precedence over that cap. Enabled heating, valid readings and a functioning actuator are required. Summer mode, disabled zones and active heating pauses still inhibit heating. Normal minimum times continue to apply. These are convenience setpoints, with no autonomous freeze protection during outages. Wall thermostat synchronization keeps the normal target.

## Copy or transfer configuration

**Manage → Copy** starts the wizard with a new identifier and cleared hardware, contact and reference assignments. Select the source, actuator and any references again. Check copied parameters before saving.

**Documentation** downloads a local JSON file containing zone names, entity identifiers, targets, notification destinations and settings. Keep it private. Import into an empty installation only. Review the device mappings before confirming. Imported zones start disabled. In active control, assigned devices can be prepared, closed or calibrated. The import does not enable active control, preserve counters, restore pending commands, or copy calibration baselines. A full Home Assistant backup is still needed for rollback.
