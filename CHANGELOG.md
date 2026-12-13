# Changelog

## 0.5.0b1 — 2026-12-13

- Add opt-in year-round valve exercise, central heat demand and live contact selection for simulated heating. Remove the redundant target button and document zoom gestures in the chart.
- Add window contact reminders and optional heating pauses, linked battery checks, vacation and frost targets.
- Add quick setpoint controls, diagnostic explanations, summary charts and recorded heating time to the overview.
- Add history overlays, comparison, CSV, period statistics, wheel and pinch zoom.
- Add zone copying, configuration preview and import into an empty installation, plus a real notification test.
- Constrain linked targets on restore, handle conflicting calibration feedback and derive default lease warnings from the actual timer.
- Require fresh output feedback for active edits and removal. Isolate zone read failures and use an admin WebSocket subscription for the panel.

## 0.4.0b4 — 2026-12-09

- Release the current minimum closed time once after manual zone OFF → ON, in both the panel and native climate services. Apply normal heat demand, feedback and retry checks; retain minimum open time and subsequent automatic closed dwell.
- Cover NC/NO, failed commands, repeated ON, other holds, restart without replay, native services and browser/Python parity.
- Run HA adapter and installed-Core startup/restart checks against both 2026.11.3 and 2026.12.1, with matching frontends and versioned system reports. Keep the minimum supported version at 2026.11.3.

## 0.4.0b3 — 2026-12-03

- Merge Overview and Zones into one Overview with all zone controls and management actions; retain closure and confirmation checks for removal.

- Enlarge the History chart and page width, soften comparison strokes, and use rounded joins and constant screen stroke widths.
- Add optional shape-preserving soft curves without averaging measurements or changing regulation. Preserve gaps, extrema and stepped targets.
- Add time-axis +/− zoom, bounded left/right pan, zoom factor and whole-period reset, with local cached rendering and synchronized heating/tooltip ranges.
- Preserve every data-gap boundary and target change during dense history reduction; cover overshoot limits, spikes, gaps, zoom bounds, caching, raw values and the standalone bundle controls.

## 0.4.0b2 — 2026-12-03

- Add a valve-state heating track below History curves: amber open, gray closed, dashed unknown, with tooltip state and a shared time axis.
- Resolve the existing Valve open binary sensor through its registered entity ID, including renames and Recorder's initial state. Preserve every binary transition during long-range chart reduction.
- Support the same track and period clipping in both simulators; unavailable actuator feedback stays unknown.
- Cover interval clipping, missing/invalid states, one-second phases, tooltip states, registry renames, and actual binary Recorder history in isolated Core tests. No personal HA or real device changes.

## 0.4.0b1 — 2026-12-03

- Support standalone HA temperature sensors and other HA thermostats, with independent optional humidity and configurable battery report age. Store local targets or optionally synchronize generic climates through HA. Preserve legacy ST1820 behavior and restrict calibration RPC to ST1820 mode.
- Add opt-in airing inference from report-driven temperature/absolute-humidity trends, configurable notice/reminder times, editable thresholds, and restore defaults. Expose a native Airing inferred binary sensor and live diagnostics.
- Offer a separate OFF-by-default heating pause with recovery/max-duration limits that preserves targets and enabled preferences. Change airing settings without disabling the zone.
- Extend the standalone browser simulator, 369-point differential traces, generic HA adapter tests, and installed-Core restart/entity tests. Document sleeping-sensor limitations; no personal HA installation or device configuration was changed.

## 0.3.0b9 — 2026-12-02

- Add humidity to History with a teal line, an independent 0–100% axis, legend, and mouse/touch/keyboard tooltip.
- Query the existing zone humidity sensor through History/Recorder and resolve renamed entity IDs; preserve missing and invalid readings as gaps.
- Record humidity in both simulators and preserve its spikes/gaps during chart reduction. Leave regulation and device configuration unchanged.
- Cover humidity units, zero, gaps, independent scales, tooltip markers, registry renames, and actual Recorder history in isolated Core tests.

## 0.3.0b8 — 2026-12-02

- Replaced permanently pending hardware placeholders with documented reference-setup results, distinguishing user acceptance from observed bench checks.
- Recorded accepted 24-hour timer and ST1820 offset/display checks, plus successful real HA and Shelly 1PM Gen3 software-restart recovery.
- Kept installation-specific acceptance and power-loss/firmware-update tests separate; no control behavior changed.

## 0.3.0b7 — 2 December 2026

- Keep the edit/remove warning visible for 15 seconds across automatic refreshes, including a server-side rejection. Explicit user actions can resolve or dismiss it; an old timeout cannot hide a newer error.
- Add an accessible per-zone ON/OFF switch directly to cards in Overview and Zones. Show pending feedback without optimistically changing the state; monitoring remains read only.
- Keep editing blocked while the output is open or unknown, even when the zone's OFF preference has already been saved. A failed closure must not unlock editing.
- English/German labels, keyboard/touch controls, and regression coverage for refresh timing, repeated clicks, passive mode, and confirmed closure.

## 0.3.0b6 — 1 December 2026

- Deliberate manual/fallback ST1820 offset edits bypass the 15-minute automatic correction interval, including reset to zero.
- Pending fresh temperature feedback still prevents interpreting an old reading with a new device offset twice.
- Automatic reference updates remain limited; renaming or unchanged saves do not release an extra write. Baseline, range, and read-back checks remain intact.
- Regression coverage for −5 → +5 → 0, delayed reports, Celsius/Fahrenheit, fallback offset, and the HA save command. Corrected offset help text.

## 0.3.0b5 — 30 November 2026

- Persistent return timers for Shelly RPC outputs: NC `auto_off`, NO `auto_on`, matching the lease. One-shot command timers remain in use for confirmed renewals.
- Real Gen4 2.2.0 software-reboot test confirmed a new full timer interval instead of an output left without any timer; the previous remaining time is not retained.
- Firmware-compatible ST1820 baseline key without dots; readable legacy anchors migrate without changing the baseline. Invalid anchors are not overwritten; transport access stays limited to owned keys.
- Regression tests for lost reboot timers, NC/NO return, avoiding repeated configuration writes, and migration. Bench settings were restored; the new version was not installed automatically into the user's HA.

## 0.3.0b4 — 30 November 2026

- Added per-zone problem, valve-open, smoothed-temperature, control-deviation, and remaining-lock entities.
- Real open-duration/cycle counters use confirmed observations and persistent totals without backfilling outages.
- Interactive history: rolling periods, calendar week/month, previous/next, custom dates, and mouse/touch/keyboard tooltip.
- Read existing HA History/Recorder, preserve gaps, and reject late responses for a previously selected zone.
- Entity and Recorder checks in isolated real Core; added the [history guide](docs/ENTITIES-AND-HISTORY.md). No personal HA changes for that update.

## 0.3.0b3 — 30 November 2026

- Read the ST1820 target immediately before writing; distinguish requested from confirmed values.
- Add one-second confirmation polling with a deadline starting at the request.
- Publish write errors immediately; unchanged old wall reports no longer clear them.
- Native climate synchronization/request/failure attributes and tests for feedback, reconnect, timing, and cleanup.
- Documented [operation and conflicts](docs/SETPOINT-SYNC.md). Software tests did not modify personal HA or constitute hardware acceptance.

## 0.3.0b2 — 30 November 2026

Removed the actuator model restriction. Suitable HA switches use their existing integration and require state confirmation. Shelly RPC outputs, including Shelly 1 Gen4, retain local leases and read-back; multichannel devices use the selected output. Power metering is optional and is not assigned ambiguously across channels.

Generic switches disclose missing device-side shutdown and hide unsupported lease controls. No nonexistent deadline/expiry is invented. Own/configuration switches are excluded. Added generic NC/NO, delayed/missing state, passive-lock, Gen4 binding, and channel tests.

## 0.3.0b1 — 30 November 2026

First public beta: HACS metadata, GitHub links, local brand icon, issue templates, install/update guidance, and gated quality/HACS/Hassfest/release workflows. Version, tag, and repository consistency are checked before publication.

The standalone browser demo bundles the frontend with a JavaScript simulator. Seven differential traces check 331 command checkpoints against Python. The user accepted the browser flow and the heating indicator increased from three to six pixels. Internal working notes are excluded from public source packages. Physical firmware/timer/display acceptance was still pending for this release; Core target 2026.11.3.

## 0.2.1 — 30 November 2026

Updated device-registry lookup to the Core 2026.11.3 integration-entry-scoped API, fixing first-zone creation in a real running Core. HA shutdown now drains in-flight operations, cancels timers/listeners/notification tasks, saves preferences, and rejects later commands.

135 automated tests passed, plus two isolated real-Core processes validating the installed ZIP through HTTP/WebSocket/native entities, restart, rename, reload, deletion, and shutdown. They did not start the Shelly stack/discovery. A repeat visual browser test was blocked by the Windows browser-control policy; hardware and user acceptance were still open.

## 0.2.0 — 30 November 2026

Implemented active NC/NO switching with time limits, output/timer read-back, confirmed setpoints, and rate-limited ST1820 offsets over the existing official Shelly connection. No extra device session or user automation.

Saved the original calibration baseline before correction and anchored it on the device. Associated delayed temperature reports with offset configuration. Missing display metadata does not invalidate a valid native temperature. Failed switching does not confirm a lease; retry/backoff preserves fault durations.

Simulation remains the empty default, monitoring passive, and active control explicit. Updated UI/entities/export/docs. 134 tests passed, including 24 independent protocol/active tests. No personal HA changes or full hardware acceptance.

## 0.1.2 — 30 November 2026

Preserved virtual target limits across create/edit/restore; simulated wall targets respect bounds and step. Configuration edits discard pending old setpoint requests. Smoothing starts fresh after pause/summer/OFF. Late recovery uses actual expiry rather than restarting elapsed minimum closed times; persistent actuator outages keep expiry visible.

Validated complete stored configuration before adoption, added boundary tests and a reproducible seven-day/seven-zone scenario. 103 tests passed. Real outputs remained locked in that version.

## 0.1.1 — 30 November 2026

Fixed temperature-unit handling when ST1820 temperature and actuator power were read together. Added Celsius/Fahrenheit with W/kW, unavailable power, stale GUI commands, unloaded commands, and version consistency checks. Real device writes remained locked.

## 0.1.0 — 30 November 2026

Initial software test version: empty wizard, executable simulation, passive Shelly assignment, correction/fallback, NC/NO regulation with experimental minimum times, 24-hour lease model, setpoint model, native entities, graphical notification rules, and local simulator. Real switching, target writes, and offset/display synchronization remained locked pending separate hardware tests.
