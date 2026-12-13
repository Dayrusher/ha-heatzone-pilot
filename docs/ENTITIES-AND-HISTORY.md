# Entities and history

## Overview and history in 0.5.0b1

The global binary sensor **HeatZone Pilot Central heat demand** follows confirmed heating across all zones. The valve binary sensor reports the physical relay inference during exercise and includes a `valve_exercise` attribute. The history chart and daily summary exclude marked exercise periods from heating. Valve opening counters still include physical exercise movements.

Change the setpoint directly with **−** and **+**. A small chart hint describes wheel, Shift + wheel and two-finger zoom.

The effective target sensor reflects local frost and vacation overrides. The original target remains available to the wall thermostat and the native climate entity. The history target falls back to the original target before the first effective-target record.

Daily counters use browser-local midnight. A start means an observed closed-to-open transition. A valve already open at the left boundary adds duration and no extra start. Gaps contribute no duration. A complete lack of recorded states displays a dash. The daily card can lag by one minute.

Click a legend item to hide a series. Choose another zone to compare its temperature. Red bands use the problem entity, including synchronization faults. Purple bands indicate a requested change delayed by a minimum time. Blue bands use the inference entity only while airing inference is enabled. They do not represent physical contact states.

The summary and CSV follow the visible time interval, including zoom. Hidden series remain in the export and calculations. The mean is weighted by known time, using the last recorded state until the next change. Comfort is the share of paired readings within ±0.5 °C of the effective target, weighted by duration. Coverage is shown separately for temperature and valve state. CSV uses UTC ISO timestamps, Celsius, percent and seconds, with empty cells for unknown values. Chart interpolation does not alter the exported values.

## Zone card controls

From **0.4.0b3**, Overview and the former Zones page are a single **Overview**. It contains every zone's ON/OFF switch, target, Edit, Live monitor, Airing detection and Remove actions. The duplicated Zones navigation tab is removed. Removal keeps the existing confirmed-closure check in active control and the separate confirmation dialog. No zone configuration or entity is removed by this navigation change.

From **0.4.0b3**, the History chart is taller and uses more available desktop width. **Soft lines** use shape-preserving interpolation with no measurement averaging, no overshoot between adjacent points, and no effect on control smoothing. The primary-source comparison line is subdued and stroke widths remain constant on screen. Disable Soft lines for straight connections. The tooltip continues to show recorded values, and targets remain stepped. Data-gap boundaries, isolated points and short target changes are preserved during reduction.

The chart toolbar provides **+ / −** for time-axis zoom, **← / →** to pan within the selected period, and **Whole period** to reset. The last inspected timestamp is used as the zoom focus when it lies in the view; otherwise the center is used. Zoom cannot leave the selected base period or go below one minute (unless the whole period is shorter). Numeric curves, heating track and tooltip all follow the visible range. These actions use cached data without another HA request or device write. Changing zone, calendar/rolling period or custom dates resets zoom; refreshing history keeps it. Zoom and Soft lines are local panel-session choices and do not alter zone configuration.

From 0.3.0b7, Overview and Zones show an ON/OFF switch beside each card's NC/NO indicator. It controls whether that zone may regulate; ON does not mean the valve is currently open. Switching OFF requests immediate closure without waiting for the normal minimum open time. From 0.4.0b4, manually switching OFF and then ON releases the current minimum closed time once, when heat demand and valid measurements/output feedback permit reopening. Repeating ON does not bypass later automatic cycles. The native climate OFF/HEAT services have the same behavior; no extra setting is needed. Pending feedback is shown, duplicate requests are blocked, and monitoring disables the switch. Editing/removal remains blocked until the output is confirmed closed, including when an OFF preference is already stored but closure failed or is unknown.

The edit/remove warning remains visible for 15 seconds across automatic refreshes. An explicit successful action or dismissal can resolve it earlier. A new error replaces the old notice without being cleared by its old timer.

## Additional entities per zone

| Entity | Type | Meaning |
| --- | --- | --- |
| Problem | Diagnostic binary sensor | ON for no valid control temperature, unavailable/failed actuator access, or setpoint synchronization error. The `issues` attribute lists causes. |
| Airing inferred | Binary sensor (`window`) | Inferred airing, not physical window position. Unknown while disabled, learning or stale; attributes expose age, evidence and pause status. |
| Valve open | Binary sensor | Derived from relay state and NC/NO polarity. Unknown without valid feedback or after failed execution; not a physical position measurement. |
| Smoothed control temperature | Temperature sensor | Filtered control reading; unknown without a valid value or after filter reset. A smoothing setting of 0 uses the current control value directly. |
| Control deviation | Temperature difference | Target minus smoothed control temperature. Positive is below target; negative is above. Uses HA's `temperature_delta` class for correct Fahrenheit difference conversion. |
| Switching lock remaining | Duration sensor, seconds | Remaining minimum time when it blocks an otherwise required regulation transition; 0 means no currently blocking minimum time. |

A valid primary-source fallback does not itself turn the problem sensor on. The sensor reports faults immediately, independently of notification-rule delays. Binary values are unknown before the first evaluation.

Existing entity IDs are retained, including the original textual valve sensor. New entities have English and German translations and belong to the zone device. The global summer-mode switch is available among the integration's entities and applies to all zones.

The primary reading sensor retains its existing unique ID when changing source type. The climate exposes source type and airing diagnostics. See [sources and airing](SOURCES-AND-AIRING.md) for setup and notification/pause behavior.

## Open duration and opening cycles

From **0.4.0b2**, History includes a heating track immediately below the numeric curves, using their exact time axis. Amber means valve open, gray means valve closed, and dashed gaps mean unknown. The tooltip includes the selected timestamp's valve state. The track is based on the registered **Valve open** binary sensor, including entity renames, initial state at the query boundary and unavailable/unknown reports. It does not infer heating from temperature rises or the room target. It does not measure physical heat flow or valve position. Every state transition is retained during chart reduction; short heating phases do not vanish in longer ranges. The existing Recorder retention/exclusions apply, and missing historical states cannot be reconstructed. Simulation uses its virtual valve history, carrying a known state across the selected period boundary.

Counters work in real control and read-only monitoring. Cycles count observed closed-to-open transitions. An initially open observation after startup or reconnection does not invent a new cycle. Failed commands do not count.

Duration is approximated from consecutive observations, capped by a known local shutdown deadline. Missing feedback breaks the interval; connection/HA outages are not backfilled as open. These totals are neither physical valve measurements nor heat-meter readings.

Totals are saved approximately once a minute and on orderly shutdown. An abrupt crash can lose the unsaved increment. Restart restores totals only, not relay states, timers, or running intervals. Counters start with version 0.3.0b4 and do not reconstruct older usage. Simulation retains its session-based modeled counters.

## Chart controls

In **History**, select a zone and a period:

- Last hour, last 12/24 hours, or last 7/30 days.
- Calendar week starting Monday, or calendar month. The current period ends at now; previous/next browses other periods.
- Custom from/to range, up to 93 days per request. Future and reversed ranges are rejected.

Previous/next shifts the selected period. Refresh reloads data; an open history tab refreshes current data about once a minute. Calendars and labels use the browser's local time zone.

Point with a mouse or tap on mobile to show a vertical marker and tooltip with time, control temperature, target, and primary-source reading. The chart is keyboard accessible: Left/Right moves between data points, Home/End selects an edge, and Escape hides the tooltip. Missing values appear as a dash, never zero. Target changes use a step line.

From 0.3.0b9, a teal humidity line uses a separate right-hand axis fixed at **0–100%**. The tooltip also shows humidity in percent. Zero is a valid reading; missing, unavailable, out-of-range, or non-percent readings are gaps. Humidity does not change the temperature axis and can be displayed even when no temperature curve is available. The chart uses the existing registered zone humidity sensor, including entity renames. No extra sensor or user automation is created.

## Data source and retention

Real history uses HA's existing authenticated History WebSocket interface and registry-derived sensor IDs, including renamed entities. It does not query devices directly or change Recorder settings.

HA History and Recorder must be available and recording the relevant sensors. Only retained recordings can be shown. Selecting 30 days does not create missing data or extend retention. Excluded sensors, purged history, or absent recordings remain empty. A missing history connection is disclosed; regulation and status entities continue independently.

Simulation charts use only the current virtual session, with no Recorder queries. Rendering reduction preserves spikes and gaps; the tooltip still uses the loaded data points.
