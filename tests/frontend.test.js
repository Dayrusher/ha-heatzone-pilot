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
