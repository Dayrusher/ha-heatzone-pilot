# Parameters

Domain temperatures are Celsius. The HA reading adapter converts Fahrenheit and Kelvin sensor inputs. UI durations below use minutes/hours; stored durations use seconds.

| Parameter | Default | Range / meaning |
| --- | --- | --- |
| Name | Empty | Required, up to 100 characters |
| Floor / group | Empty | Optional, up to 100 characters |
| Source type | ST1820 | ST1820, another HA climate, or a temperature sensor |
| Primary entity | Unassigned | Selected climate or temperature sensor; virtual in simulation |
| Humidity entity | None | Optional percent sensor; otherwise a climate's native humidity |
| Generic target sync | Optional | Other climates only; sensor-only targets remain local |
| Maximum primary sensor report age | 180 min | 1–1440 min; separate from reference and airing limits |
| Actuator | Unassigned | Suitable normal HA `switch`; virtual in simulation |
| Actuator polarity | NC | NC or NO per zone |
| Temperature mode | Manual | Primary reading plus offset, or external references |
| Additional manual offset | 0 °C | −10 to +10 °C software correction; ST1820 uses the saved baseline |
| Fallback offset | 0 °C | −10 to +10 °C; zero adds no fallback correction |
| References | None | Up to 20 temperature entities; at least one in reference mode |
| Minimum open time | 60 min | 0–1440 min; normal regulation transitions |
| Minimum closed time | 30 min | 0–1440 min; normal regulation transitions; manual OFF → ON releases the current closed period once |
| Switch-on difference | 0.3 °C | 0.05–5 °C below target |
| Switch-off difference | 0.2 °C | 0.05–5 °C above target |
| Smoothing time | 10 min | 0–60 min; zero disables smoothing |
| Maximum external report age | 30 min | 1–1440 min; match actual reporting intervals |
| Minimum setpoint | 5 °C | 5–35 °C; lower than maximum |
| Maximum setpoint | 30 °C | 5–35 °C |
| Setpoint step | 0.5 °C | 0.1 / 0.5 / 1 °C; verify actual device support |
| Heating lease | 24 h | 10 min–24 h, only with a supported local timer |
| Renewal interval | 5 min | 30 s–60 min; less than half the lease duration |

A virtual zone starts at 21 °C, constrained and rounded to the selected target range/step. This is a simulator value, not a personal heating preset. Range changes survive later evaluation and restart. Monitoring reads the real wall setpoint without writing configured limits back to the device.

Smoothing is a time constant for weighting new readings, not a fixed waiting period. Zero disables it. A new source or recovery from a pause, summer mode, or zone OFF starts with a fresh valid reading. Smoothing, hysteresis, and the experimental 60/30-minute minimum times must be tuned together using actual heating curves.

Manual/fallback offsets are relative to the original stored ST1820 baseline. Zero restores that baseline. Active control writes the correction within the supported device range (software limit ±5 °C device offset). A larger required correction does not invalidate a valid control temperature; the live monitor reports the display limitation. Automatic corrections use a 15-minute interval and 0.1 °C threshold. From 0.3.0b6, deliberate changes to the applicable offset bypass this interval, but still wait for a fresh report after the previous correction. Simulation and monitoring do not write device offsets.

For sensor-only and generic climate sources, offsets affect HeatZone only and never write device calibration. Their local target starts at 21 °C (constrained to configured limits) and persists. See [sources and airing](SOURCES-AND-AIRING.md) for all new detection thresholds, timing ranges, defaults, reset behavior and battery limitations.

## Optional controls

| Setting | Default | Scope or range |
| --- | --- | --- |
| Valve exercise | Off | Per enabled zone, 5 minutes after 14 days closed, year-round |
| Window contacts | None | Up to 20 opening, window, door or garage door entities per zone |
| Pause on open contact | Off | Per zone, independent of inferred airing |
| Open contact reminder | 10 min | 0–1440 min, once per continuous opening |
| Vacation | Off, 16 °C | 5–30 °C cap, all zones or one group |
| Frost mode | Off, 8 °C | 5–15 °C fixed target, per zone |
| Battery warning | Automatic | At or below 20% or a low-battery flag |

## Notification rules

Each rule has a name, enabled state, delay, time reference, trigger, and optional zone scope. Recipients and recovery messages are global. Empty zone selection means all zones. Zero rules or globally disabled notifications are allowed and do not disable regulation or the watchdog model.

Defaults: information after 15 min, fault after 15 min, reminder after 6 h; lease warning after 23 h and expiry notice after 24 h since the last lease. No previous lease means no lease-expiry notice. The default lease warning follows the final 10% of shorter timers with a maximum lead of one hour. The default expiry follows the configured lease. Custom delay values are retained.

## Interpretation and limits

- The ST1820 reading is a device-reported value, not a guaranteed uncalibrated raw measurement.
- Valve open/closed is derived from relay state and NC/NO, with no physical position feedback.
- Since 0.3.0b4, real open-duration/cycle totals use confirmed observations. They are estimates and do not backfill outages. See [entities and history](ENTITIES-AND-HISTORY.md).
- Electrical actuator power is not delivered heating energy. An unambiguous supported power sensor is displayed in watts; otherwise the field is empty. There is no automatic power-based fault diagnosis.
- Supported Shelly RPC outputs use local timers. Generic switches do not receive a HeatZone Pilot device-side shutdown timer; their unsupported timer fields are hidden.
- Persistent Shelly timers restart with a full interval after software reboot, rather than retaining the original remaining duration. See [device protocol](DEVICE-PROTOCOL.md).
