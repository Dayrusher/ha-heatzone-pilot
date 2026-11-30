import test from "node:test";
import assert from "node:assert/strict";
import {
  esc,
  temperature,
  duration,
  chart,
  TEXT,
  REASONS,
  label,
  errorText,
} from "../custom_components/heatzone_pilot/frontend/model.js";

globalThis.HTMLElement = class {};
globalThis.customElements = { get: () => true };
const { HeatZonePilotPanel } =
  await import("../custom_components/heatzone_pilot/frontend/panel.js");

function panel(mode) {
  const instance = Object.create(HeatZonePilotPanel.prototype);
  instance._lang = "de";
  instance._page = "overview";
  instance._dialog = null;
  instance._error = "";
  instance.shadowRoot = { innerHTML: "" };
  instance._state = {
    mode,
    simulation: mode === "simulation",
    controls_allowed: mode !== "monitor",
    summer: false,
    zones: [
      {
        config: { id: "a", name: "A", polarity: "NC" },
        state: {
          temperature: { value: 20, source: "st1820" },
          target: 21,
          reason: "heating",
          opened: true,
        },
      },
    ],
  };
  return instance;
}

test("pending and failed setpoints remain separate from the confirmed temperature", () => {
  const view = panel("control");
  const zone = view._state.zones[0];
  zone.sync = { pending: 23, failed_target: null };
  let html = view._zoneCard(zone);
  assert.match(html, /21.0 °C/);
  assert.match(html, /Bestätigung ausstehend: 23.0 °C/);
  zone.sync = { pending: null, failed_target: 23 };
  html = view._zoneCard(zone);
  assert.match(html, /Nicht bestätigte Anforderung: 23.0 °C/);
  assert.doesNotMatch(html, /Bestätigung ausstehend/);
});

test("history requests follow registered entities and ignore a late response for another zone", async () => {
  const view = panel("control");
  view._page = "history";
  view._historyPeriod = "1h";
  view._historyOffset = 0;
  view._historySequence = 0;
  view._render = () => {};
  view._state.history_available = true;
  const first = view._state.zones[0];
  first.history_entities = {
    temperature: { entity_id: "sensor.renamed_a", unit: "°C" },
  };
  view._state.zones.push({
    ...first,
    config: { id: "b", name: "B" },
    history_entities: {
      temperature: { entity_id: "sensor.renamed_b", unit: "°C" },
    },
  });
  const pending = [];
  view._hass = {
    callWS: (message) =>
      new Promise((resolve) => pending.push({ message, resolve })),
  };
  const old = view._loadHistory(true);
  view._selected = "b";
  const current = view._loadHistory(true);
  assert.deepEqual(pending[1].message.entity_ids, ["sensor.renamed_b"]);
  assert.equal(pending[0].message.type, "history/history_during_period");
  pending[1].resolve({
    "sensor.renamed_b": [{ s: "23", lu: Date.now() / 1000 - 1, a: {} }],
  });
  await current;
  pending[0].resolve({
    "sensor.renamed_a": [{ s: "19", lu: Date.now() / 1000 - 1, a: {} }],
  });
  await old;
  assert.equal(view._historyData.key, view._historyKey());
  assert.equal(view._historyData.samples.at(-1).temperature, 23);
});

test("chart pointer shows timestamp and values, clamps tooltip and hides missing markers", () => {
  const view = panel("control");
  const tooltip = { style: {}, hidden: true },
    line = { style: {}, hidden: true };
  const points = Object.fromEntries(
    ["temperature", "target", "wall"].map((key) => [
      key,
      { style: {}, setAttribute() {} },
    ]),
  );
  const svg = {
    dataset: { low: "19", high: "24" },
    getBoundingClientRect: () => ({ left: 0, width: 1000 }),
  };
  const wrapper = {
    clientWidth: 1000,
    clientHeight: 300,
    getBoundingClientRect: () => ({ top: 0 }),
    querySelector: (selector) =>
      selector === "svg"
        ? svg
        : selector === ".chart-tooltip"
          ? tooltip
          : selector === ".chart-crosshair"
            ? line
            : points[selector.match(/data-point="([^"]+)"/)[1]],
    querySelectorAll: () => Object.values(points),
  };
  view.shadowRoot = { querySelector: () => wrapper };
  view._plot = {
    start: 0,
    end: 100,
    samples: [
      { time: 0, temperature: 20, target: 21, wall: 22 },
      { time: 100, temperature: 23, target: 21, wall: null },
    ],
  };
  view._chartPointer({
    clientX: 950,
    clientY: 180,
    target: { closest: () => wrapper },
  });
  assert.equal(tooltip.hidden, false);
  assert.match(tooltip.innerHTML, /23.0 °C/);
  assert.match(tooltip.innerHTML, /21.0 °C/);
  assert.equal(points.wall.style.display, "none");
  assert.ok(parseFloat(tooltip.style.left) <= 770);
  view._hideChartPoint();
  assert.equal(tooltip.hidden, true);
});

test("generic actuators disclose missing device timeout and hide unsupported timer controls", () => {
  const view = panel("control");
  const config = {
    ...view._state.zones[0].config,
    actuator: "switch.other",
    thermostat: "climate.wall",
    temperature_mode: "manual",
    min_on: 3600,
    min_off: 1800,
    smoothing: 600,
    max_age: 1800,
    cold_tolerance: 0.3,
    hot_tolerance: 0.2,
    min_target: 5,
    max_target: 30,
    target_step: 0.5,
    lease_seconds: 86400,
    renew_seconds: 300,
  };
  view._state.catalog = {
    thermostats: [],
    actuators: [{ entity_id: "switch.other", local_timeout: false }],
  };
  view._dialog = { kind: "wizard", step: 3, config };
  let html = view._wizardHtml();
  assert.ok(html.includes('name="min_on"'));
  assert.ok(!html.includes('name="lease_seconds"'));
  assert.ok(!html.includes('name="renew_seconds"'));
  view._dialog.step = 4;
  html = view._wizardHtml();
  assert.ok(html.includes("Bei HA- oder Verbindungs-Ausfall"));
  assert.ok(html.includes("nicht eingerichtet"));
  assert.ok(!html.includes("Shelly 1PM Gen3"));
});

test("active control exposes setpoints while passive monitoring disables them", () => {
  for (const mode of ["simulation", "monitor", "control"]) {
    const view = panel(mode);
    const card = view._zoneCard(view._state.zones[0]);
    const target = card.match(/<button[^>]*data-action="target:a"[^>]*>/)[0];
    assert.equal(target.includes("disabled"), mode === "monitor");
    assert.equal(view._simulationTools() === "", mode !== "simulation");
  }
});

test("active control is clearly labeled separately from simulation and monitoring", () => {
  const view = panel("control");
  view._render();
  assert.ok(view.shadowRoot.innerHTML.includes("Aktive Regelung"));
  assert.ok(view.shadowRoot.innerHTML.includes("werden angesteuert"));
  assert.ok(!view.shadowRoot.innerHTML.includes("ausschließlich gelesen"));
});

test("validation errors are understandable without backend implementation names", () => {
  assert.match(errorText("duplicate_actuator"), /anderen Zone/);
  assert.match(errorText("thermostat_offline", "en"), /not queued/);
  assert.ok(!errorText("some_unexpected_backend_name").includes("backend"));
});

test("HTML escapes user-provided zone names and attributes", () => {
  assert.equal(
    esc('<img src=x onerror="alert(1)">'),
    "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;",
  );
  assert.equal(esc("'&"), "&#39;&amp;");
});
test("missing temperatures are not represented as zero", () => {
  for (const value of [null, undefined, NaN, Infinity, "21"])
    assert.equal(temperature(value), "—");
  assert.equal(temperature(21.45), "21.4 °C");
});
test("lease countdown formats expired and unavailable values", () => {
  assert.equal(duration(null), "—");
  assert.equal(duration(0), "0 s");
  assert.equal(duration(86400), "24.0 h");
});
test("all UI translations have German and English counterparts", () => {
  assert.deepEqual(Object.keys(TEXT.de).sort(), Object.keys(TEXT.en).sort());
  for (const pair of Object.values(REASONS)) assert.equal(pair.length, 2);
});
test("domain status labels are available in both languages", () => {
  assert.equal(label("fallback"), "ST1820 mit Rückfalloffset");
  assert.equal(label("fallback", "en"), "ST1820 with fallback offset");
});
test("empty history is handled without an invalid SVG", () => {
  assert.equal(chart([]), "");
  assert.equal(chart([{ time: 0, temperature: null }]), "");
});
test("history gaps interrupt paths instead of inventing temperatures", () => {
  const svg = chart([
    { time: 0, temperature: 20, target: 21, wall: 22 },
    { time: 60, temperature: null, target: 21, wall: 22 },
    { time: 120, temperature: 20.5, target: 21, wall: 22 },
  ]);
  assert.ok(!svg.includes("NaN"));
  assert.ok(svg.includes('role="img"'));
  const control = svg.match(
    /<path d="([^"]*)"[^>]*stroke="var\(--primary-color/,
  )[1];
  assert.equal((control.match(/M/g) || []).length, 2);
  assert.equal((control.match(/L/g) || []).length, 0);
});
