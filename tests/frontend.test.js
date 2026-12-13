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
globalThis.requestAnimationFrame = () => {};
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
          enabled: true,
        },
      },
    ],
  };
  return instance;
}

const clickAction = (view, action) =>
  view._click({
    target: { closest: () => ({ disabled: false, dataset: { action } }) },
  });

test("hardware documentation renders supplied evidence with reference-setup scope in both languages", () => {
  const view = panel("control");
  view._state.hardware_checks = {
    timer_24h: "user_confirmed",
    timer_renewal: "bench_verified",
    st1820_offset_display: "user_confirmed",
    restart: "bench_verified",
  };
  for (const lang of ["de", "en"]) {
    view._lang = lang;
    const html = view._help();
    assert.ok(html.includes(TEXT[lang].hardwareCheckScope));
    for (const [key, status] of Object.entries(view._state.hardware_checks)) {
      assert.ok(
        html.includes(
          `<dt>${label(key, lang)}</dt><dd>${label(status, lang)}</dd>`,
        ),
      );
    }
    assert.doesNotMatch(
      html,
      /Hardwareprüfungen offen|Hardware checks pending/,
    );
  }
  view._state.hardware_checks.restart = "<unknown>";
  assert.ok(view._help().includes("&lt;unknown&gt;"));
});

test("zone power switch is available on both card pages and read-only in monitoring", () => {
  for (const mode of ["simulation", "monitor", "control"]) {
    for (const page of ["overview", "zones"]) {
      const view = panel(mode);
      view._page = page;
      const zone = view._state.zones[0];
      let html = view._zoneCard(zone);
      let button = html.match(/<button[^>]*data-action="enable:a"[^>]*>/)[0];
      assert.match(button, /role="switch"/);
      assert.match(button, /aria-checked="true"/);
      assert.equal(button.includes("disabled"), mode === "monitor");
      assert.equal((html.match(/data-action="enable:a"/g) || []).length, 1);
      zone.state.enabled = false;
      html = view._zoneCard(zone);
      button = html.match(/<button[^>]*data-action="enable:a"[^>]*>/)[0];
      assert.match(button, /aria-checked="false"/);
    }
  }
});

test("one Overview retains zone management and legacy navigation without bypassing removal checks", async () => {
  const view = panel("control");
  await clickAction(view, "page:zones");
  assert.equal(view._page, "overview");
  assert.equal(
    (view.shadowRoot.innerHTML.match(/data-action="page:overview"/g) || [])
      .length,
    1,
  );
  assert.doesNotMatch(view.shadowRoot.innerHTML, /data-action="page:zones"/);
  for (const action of [
    "up:a",
    "down:a",
    "edit:a",
    "live:a",
    "ventilation:a",
    "delete:a",
  ])
    assert.ok(
      view.shadowRoot.innerHTML.includes(`data-action="${action}"`),
      action,
    );
  await clickAction(view, "delete:a");
  assert.equal(view._dialog, null);
  assert.equal(view._error, TEXT.de.editDisabled);
  view._clearError();
  view._state.zones[0].state.opened = false;
  await clickAction(view, "delete:a");
  assert.equal(view._dialog.kind, "delete");
  assert.equal(view._state.zones.length, 1); // Removal still requires confirmation.
});

test("edit warning remains for fifteen seconds despite automatic refresh", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout", "Date"], now: 1000 });
  const view = panel("control");
  view._hass = { callWS: async () => view._state };
  await clickAction(view, "edit:a");
  assert.equal(view._dialog, null);
  for (const elapsed of [5000, 5000, 4999]) {
    t.mock.timers.tick(elapsed);
    await view._request("get");
    assert.equal(view._error, TEXT.de.editDisabled);
  }
  t.mock.timers.tick(1);
  assert.equal(view._error, "");
});

test("server-side edit rejection also survives refresh for fifteen seconds", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout", "Date"], now: 1000 });
  const view = panel("control");
  view._hass = {
    callWS: async () => {
      throw new Error("disable_zone_before_edit");
    },
  };
  await view._request("save_zone", {});
  view._hass.callWS = async () => view._state;
  t.mock.timers.tick(14999);
  await view._request("get");
  assert.equal(view._error, errorText("disable_zone_before_edit", "de"));
  t.mock.timers.tick(1);
  assert.equal(view._error, "");
});

test("an old warning timeout cannot clear a new connection error and unload cancels it", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout", "Date"], now: 1000 });
  const view = panel("control");
  await clickAction(view, "edit:a");
  t.mock.timers.tick(10000);
  view._hass = {
    callWS: async () => {
      throw new Error("device_command_failed");
    },
  };
  await view._request("get");
  const failure = view._error;
  assert.equal(failure, errorText("device_command_failed", "de"));
  t.mock.timers.tick(5000);
  assert.equal(view._error, failure);
  await clickAction(view, "edit:a");
  view.disconnectedCallback();
  assert.equal(view._errorTimer, null);
  assert.equal(view._error, "");
  t.mock.timers.tick(15000);
  assert.equal(view._error, "");
});

test("card switch waits for feedback, then allows editing a closed zone", async () => {
  const view = panel("control");
  view._state.revision = 42;
  const messages = [];
  let resolve;
  view._hass = {
    callWS: (message) => {
      messages.push(message);
      return new Promise((done) => {
        resolve = done;
      });
    },
  };
  const switching = clickAction(view, "enable:a");
  assert.equal(view._state.zones[0].state.enabled, true);
  assert.equal(view._pendingZone, "a");
  assert.match(view.shadowRoot.innerHTML, /Schaltet/);
  assert.deepEqual(messages[0], {
    type: "heatzone_pilot/request",
    action: "enable",
    payload: { zone_id: "a", value: false },
    revision: 42,
  });
  await clickAction(view, "enable:a");
  assert.equal(messages.length, 1);
  const response = structuredClone(view._state);
  response.zones[0].state.enabled = false;
  response.zones[0].state.opened = false;
  response.zones[0].state.reason = "disabled";
  response.revision++;
  resolve(response);
  await switching;
  assert.equal(view._pendingZone, null);
  await clickAction(view, "edit:a");
  assert.equal(view._dialog.kind, "wizard");
  assert.equal(view._dialog.revision, 43);
});

test("an OFF preference with open or unknown output still blocks editing", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout", "Date"], now: 1000 });
  for (const opened of [true, null]) {
    const view = panel("control");
    view._state.zones[0].state.enabled = false;
    view._state.zones[0].state.opened = opened;
    await clickAction(view, "edit:a");
    assert.equal(view._dialog, null);
    assert.equal(view._error, TEXT.de.editDisabled);
    view._clearError();
  }
  const passive = panel("monitor");
  passive._hass = {
    callWS: () => {
      throw new Error("Unexpected passive write");
    },
  };
  await clickAction(passive, "enable:a");
  assert.equal(passive._state.zones[0].state.enabled, true);
});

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
    ["temperature", "target", "wall", "humidity"].map((key) => [
      key,
      {
        style: {},
        attributes: {},
        setAttribute(name, value) {
          this.attributes[name] = value;
        },
      },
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
      {
        time: 0,
        temperature: 20,
        target: 21,
        wall: 22,
        humidity: 0,
        opened: true,
      },
      {
        time: 100,
        temperature: 23,
        target: 21,
        wall: null,
        humidity: 50,
        opened: false,
      },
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
  assert.match(tooltip.innerHTML, /Luftfeuchtigkeit/);
  assert.match(tooltip.innerHTML, /50.0 %/);
  assert.match(tooltip.innerHTML, /Ventil geschlossen/);
  assert.equal(points.humidity.attributes.cy, 187.5);
  assert.equal(points.temperature.attributes.cy, 93);
  assert.equal(parseFloat(line.style.left), (755 / 820) * 100);
  assert.equal(points.wall.style.display, "none");
  assert.ok(parseFloat(tooltip.style.left) <= 770);
  view._showChartPoint(0);
  assert.match(tooltip.innerHTML, /Ventil offen/);
  assert.match(tooltip.innerHTML, /0.0 %/);
  assert.equal(points.humidity.attributes.cy, 345);
  view._plot.samples[0].humidity = null;
  view._plot.samples[0].opened = null;
  view._showChartPoint(0);
  assert.equal(points.humidity.style.display, "none");
  assert.match(tooltip.innerHTML, /humidity-line[^]*?<b>—<\/b>/);
  assert.match(tooltip.innerHTML, /Zustand unbekannt/);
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
    assert.doesNotMatch(card, /data-action="target:a"/);
    const target = card.match(/<button[^>]*data-action="up:a"[^>]*>/)[0];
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
  assert.equal(label("fallback"), "Hauptquelle mit Rückfalloffset");
  assert.equal(label("fallback", "en"), "Primary source with fallback offset");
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
  const control = svg.match(/<path data-series="temperature" d="([^"]*)"/)[1];
  assert.equal((control.match(/M/g) || []).length, 2);
  assert.equal((control.match(/L/g) || []).length, 0);
});

test("time zoom and pan use cached data, preserve raw readings and reset to the full period", async () => {
  const view = panel("monitor");
  view._page = "history";
  view._historyPeriod = "1h";
  view._historyData = {
    key: view._historyKey(),
    start: 0,
    end: 3600,
    samples: [
      { time: 0, temperature: 20, target: 21, opened: false },
      { time: 1200, temperature: 22, target: 21, opened: true },
      { time: 2400, temperature: 20, target: 21, opened: false },
      { time: 3600, temperature: 21, target: 21, opened: false },
    ],
  };
  const original = structuredClone(view._historyData);
  view._hass = {
    callWS: () => {
      throw Error("Zoom must not call HA");
    },
  };
  view._render();
  assert.match(view.shadowRoot.innerHTML, /viewBox="0 0 820 420"/);
  assert.match(view.shadowRoot.innerHTML, /aria-label="Zeitachse vergrößern"/);
  await clickAction(view, "history:zoom-in");
  assert.equal(view._plot.end - view._plot.start, 1800);
  assert.match(view.shadowRoot.innerHTML, />2×<\/span>/);
  await clickAction(view, "history:pan-left");
  assert.equal(view._plot.start, 0);
  await clickAction(view, "history:pan-right");
  assert.equal(view._plot.start, 1800);
  await clickAction(view, "history:zoom-out");
  assert.equal(view._plot.start, 0);
  assert.equal(view._plot.end, 3600);
  await clickAction(view, "history:zoom-in");
  await clickAction(view, "history:zoom-reset");
  assert.equal(view._historyZoom, null);
  assert.equal(view._plot.start, 0);
  assert.equal(view._plot.end, 3600);
  assert.deepEqual(view._historyData, original);
});

test("zoom controls disable without history and an old zone view cannot crop another zone", () => {
  const view = panel("control");
  view._page = "history";
  view._render();
  assert.match(
    view.shadowRoot.innerHTML,
    /data-action="history:zoom-in"[^>]*disabled/,
  );
  view._historyData = {
    key: view._historyKey(),
    start: 0,
    end: 3600,
    samples: [
      { time: 0, temperature: 20 },
      { time: 3600, temperature: 21 },
    ],
  };
  view._historyZoom = { key: "another-zone", start: 1800, end: 2400 };
  view._render();
  assert.equal(view._plot.start, 0);
  assert.equal(view._plot.end, 3600);
});

test("airing background requires enabled inference and can be toggled", async () => {
  const v = panel("simulation");
  v._state.now = 1200;
  v._historyPeriod = "1h";
  v._historyOffset = 0;
  v.zone.config.ventilation = { enabled: false };
  v.zone.history = [
    { time: 0, temperature: 20, airing: true, blocked: 20 },
    { time: 800, temperature: 21, airing: false },
  ];
  assert.doesNotMatch(v._history(), /data-band="airing"/);
  v.zone.config.ventilation.enabled = true;
  assert.match(v._history(), /data-band="airing"/);
  assert.match(v._history(), /data-band="blocked"/);
  await clickAction(v, "curve:airing");
  assert.doesNotMatch(v._history(), /data-band="airing"/);
});
test("copy clears all hardware and starts at setup", async () => {
  const v = panel("control");
  Object.assign(v.zone.config, {
    actuator: "switch.a",
    thermostat: "climate.a",
    contacts: ["binary_sensor.a"],
    references: ["sensor.a"],
    temperature_sensor: "sensor.b",
    humidity_sensor: "sensor.c",
  });
  await clickAction(v, "copy:a");
  const c = v._dialog.config;
  assert.notEqual(c.id, "a");
  assert.deepEqual(c.contacts, []);
  assert.deepEqual(c.references, []);
  for (const key of [
    "actuator",
    "thermostat",
    "temperature_sensor",
    "humidity_sensor",
  ])
    assert.equal(c[key], "");
  assert.equal(v.zone.config.actuator, "switch.a");
});
test("diagnostics escape sensor names and show threshold values", () => {
  const v = panel("control");
  Object.assign(v.zone.config, { cold_tolerance: 0.3, hot_tolerance: 0.2 });
  v.zone.inputs = { batteries: [{ name: "<svg>", level: 12 }] };
  const html = v._diagnosis(v.zone);
  assert.match(html, /20.7 °C/);
  assert.match(html, /21.2 °C/);
  assert.match(html, /&lt;svg&gt;/);
});
test("overview requests a single recorder batch across zones", async () => {
  const v = panel("control");
  v._state.history_available = true;
  v.zone.history_entities = { temperature: { entity_id: "sensor.a" } };
  v._state.zones.push({
    config: { id: "b" },
    history_entities: { temperature: { entity_id: "sensor.b" } },
  });
  let calls = 0;
  v._hass = {
    callWS: async (m) => {
      calls++;
      assert.deepEqual(m.entity_ids, ["sensor.a", "sensor.b"]);
      return {};
    },
  };
  await v._loadOverview();
  await v._loadOverview();
  assert.equal(calls, 1);
  assert.equal(v._daily.size, 2);
});

test("real HA contact picker and offline ID input stay distinct", () => {
  const v = panel("simulation");
  v._state.catalog = {
    contacts: [
      {
        name: "Window <a>",
        entity_id: "binary_sensor.room_window",
        available: true,
      },
    ],
  };
  const c = { contacts: ["binary_sensor.room_window"], contact_delay: 600 };
  const live = v._contactFields(c);
  assert.match(live, /binary_sensor.room_window" checked/);
  assert.match(live, /Window &lt;a&gt;/);
  assert.doesNotMatch(live, /name="contact_id"/);
  assert.equal(v._simulatedContact(c), false);
  v._state.catalog = {};
  assert.match(v._contactFields(c), /name="contact_id"/);
  assert.equal(v._simulatedContact(c), true);
});
test("exercise shows no heating strip or second target button", () => {
  const v = panel("simulation");
  v._state.now = 0;
  v._state.heat_demand = false;
  Object.assign(v.zone.state, {
    exercise_until: 300,
    reason: "valve_exercise",
  });
  const html = v._overview();
  assert.match(html, /Ventilschutz aktiv/);
  assert.match(html, /Zentraler Wärmebedarf/);
  assert.doesNotMatch(html, /zone-card heating|data-action="target:a"/);
  assert.match(html, /data-action="up:a"/);
  assert.match(html, /data-action="down:a"/);
});
test("visible chart includes concise wheel, shift and touch hint", () => {
  const v = panel("simulation");
  v._state.now = 1800;
  v._historyPeriod = "1h";
  v._historyOffset = 0;
  v.zone.history = [
    { time: 0, temperature: 19 },
    { time: 1800, temperature: 21 },
  ];
  assert.match(
    v._history(),
    /class="zoom-hint".*Shift \+ Mausrad oder zwei Fingern/,
  );
});
