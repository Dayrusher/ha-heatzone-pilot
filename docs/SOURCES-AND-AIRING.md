# Temperature sources and airing detection

Available from **0.4.0b1**. Existing ST1820 zones retain their assignments and behavior. No migration to a different source is automatic.

## Use a Shelly H&T without an ST1820

1. Add the H&T through its existing Home Assistant integration (the official Shelly integration for native Shelly devices). Check that its temperature entity reports a valid value.
2. In HeatZone Pilot, add a zone. In **Hardware**, select **Temperature sensor** as the source, then select the H&T temperature entity and your actuator switch. Optionally select the H&T humidity entity separately.
3. Keep the matching NC/NO polarity. Set offsets, hysteresis and minimum times as appropriate. The default maximum primary-report age is **180 minutes**, independent of the reference-sensor age limit.
4. Create the zone and set its target in HeatZone or its native HA climate entity. This target is stored by HeatZone; no setpoint or calibration command is sent to the H&T.

To change an existing zone's source or actuator, first switch it off and wait for confirmed closure. Airing settings can be changed directly from the zone card while it is running.

| Source | Reading | Target | Offset/display behavior |
| --- | --- | --- | --- |
| ST1820 | Native climate plus specialized Shelly read-back | Bidirectionally synchronized | Existing saved-baseline ST1820 calibration |
| Other HA thermostat | Native climate `current_temperature` | HeatZone-local, or optional bidirectional `climate.set_temperature` synchronization when supported | Software correction only; no calibration RPC |
| HA temperature sensor | Selected sensor in °C, °F or K, normalized to °C | HeatZone-local | Software correction only; no sensor writes |

An independent humidity entity in percent is optional. A thermostat's native humidity can be used if no separate entity is selected. References and informational fallback work with every source type. Derived HeatZone sensors and climates are excluded from source selection to prevent feedback loops. Connections and credentials remain with the existing HA integrations.

HeatZone does not disable a linked thermostat's internal relay or heating program. Setpoint synchronization does not imply control over those functions.

## Airing detection

This is a **heuristic**, not a window contact. It infers a possible airing event from new reports from the selected primary source. References, temperature smoothing and manual correction do not substitute for that report stream. Humidity is corroborating evidence, not a requirement. A humidity change alone does not trigger an event.

On a zone card, open **Airing detection**, enable detection and save. Detection is initially off; **automatically pause heating is separately off**. Existing zones therefore acquire no new automatic heating interruption. The inference is exposed as a native **Airing inferred** binary sensor for dashboards and your own automations. Unknown/stale/learning states are not presented as a verified closed window.

The following are experimental defaults, to tune using your rooms' actual curves:

| Setting | Default | Meaning |
| --- | --- | --- |
| Comparison window | 10 min | Compare distinct reports within this interval |
| Temperature drop with moisture evidence | 0.8 °C | Requires the absolute humidity drop below too |
| Absolute humidity drop | 0.5 g/m³ | Derived from synchronized temperature and relative humidity |
| Temperature drop without moisture evidence | 1.5 °C | Stronger fallback threshold |
| Signal confirmation | 1 min | Delay after the first qualifying trend |
| First notice | 10 min | Since the inferred onset, not the physical opening |
| Window-check reminder | 20 min | Same inferred onset; separately enabled |
| Repeating reminders | Off (0 min) | Optional interval after the first reminder |
| Recovery rise | 0.4 °C | Above the lowest temperature of the inferred event |
| Recovery confirmation | 5 min | Sustained recovery evidence before clearing inference |
| Maximum detection report age | 30 min | Older data cannot start a new event or send reminders |
| Maximum temperature/humidity report skew | 2 min | Otherwise use temperature-only evidence |
| Maximum automatic heating pause | 60 min | Resume normal regulation after this cap |

All these values and notice/reminder toggles are editable under the zone's airing settings. **Restore defaults** changes the dialog draft; press **Save** to apply. Reset also disables detection and automatic pause. Global notification enable/targets and recovery preferences still apply. In simulation notices remain local and never send real pushes.

When enabled, automatic pause requests valve closure immediately, overriding normal minimum-open time. The zone's enabled preference and target remain unchanged. After the signal recovers or the pause cap expires, normal regulation resumes, including minimum-closed time. A manually disabled zone remains disabled. Closure is only reported as a successful heating pause after confirmed output feedback; an actuator error is not hidden. If readings stop during an inferred event, no new reminders are sent and the pause remains bounded. Expiry of the pause does not claim the window is closed.

Settings and local targets survive HA restart. Transient detection history and elapsed airing sessions deliberately do not: detection relearns from fresh reports and does not replay old notices. Changing detection settings also restarts learning.

## Battery reporting and practical limits

The H&T generation and its reporting configuration determine reaction time. For **H&T Gen3**, Shelly documents measurement every minute on batteries, threshold-triggered reporting, a five-minute cooldown after reporting, and an unconditional report after two hours. USB uses five-minute reporting. See the [official H&T Gen3 documentation](https://kb.shelly.cloud/knowledge-base/shelly-h-t-gen3). Other generations may differ.

Polling HA repeatedly cannot make a sleeping sensor take a new measurement. HeatZone uses report identity and age rather than treating every controller tick as a fresh observation. The three-hour primary age limit permits slow battery reports for basic regulation; the stricter thirty-minute airing age limit does not manufacture a trend from hours-old observations. Consequently, a ten-minute notice cannot be guaranteed to arrive ten minutes after the actual window opening, and short airing events may be missed entirely.

Sunlight, heating changes, sensor placement, doors, showers and weather can imitate or hide the pattern. Absolute humidity helps avoid interpreting the normal relative-humidity rise during cooling as added moisture; it does not prove that a window is open. The conversion follows standard vapor-pressure relationships; see [Vaisala's absolute humidity reference](https://docs.vaisala.com/r/M211280EN-E/en-US/GUID-6454B70E-2FB0-437D-8D3E-0DA8A5AD35D2). Our thresholds are not manufacturer-validated detection specifications. Start with notifications only and inspect real curves before enabling automatic pause.
