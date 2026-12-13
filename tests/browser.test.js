import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import { BrowserSimulator } from "../browser/simulator.js";

const fixturePath = process.env.HZP_BROWSER_FIXTURES;
function close(actual, expected, location = "snapshot") {
  if (typeof expected === "number") {
    assert.ok(
      typeof actual === "number" &&
        Math.abs(actual - expected) <= 1e-8 * Math.max(1, Math.abs(expected)),
      `${location}: ${actual} != ${expected}`,
    );
  } else if (expected !== null && typeof expected === "object") {
    assert.deepEqual(
      Object.keys(actual)
        .filter((k) => k !== "at")
        .sort(),
      Object.keys(expected)
        .filter((k) => k !== "at")
        .sort(),
      location,
    );
    for (const key of Object.keys(expected))
      if (key !== "at") close(actual[key], expected[key], `${location}.${key}`);
  } else assert.equal(actual, expected, location);
}
test(
  "browser command traces match the original Python simulation",
  { skip: !fixturePath },
  () => {
    const traces = JSON.parse(readFileSync(fixturePath, "utf8"));
    for (const trace of traces) {
      const simulator = new BrowserSimulator();
      for (const [index, step] of trace.trace.entries()) {
        const location = `${trace.name} #${index} ${step.message.action}`;
        if (step.error)
          assert.throws(
            () => simulator.command(step.message),
            (error) => error.message === step.error,
            location,
          );
        else close(simulator.command(step.message), step.state, location);
      }
    }
  },
);
test("standalone simulator starts empty and cannot select real control", () => {
  const simulator = new BrowserSimulator();
  assert.equal(simulator.snapshot().zones.length, 0);
  assert.equal(simulator.snapshot().hardware_writes, false);
  assert.equal(simulator.snapshot().simulation, true);
  assert.throws(
    () => simulator.command({ action: "control", revision: 0 }),
    /unknown_action/,
  );
  assert.throws(
    () =>
      simulator.command({
        action: "save_zone",
        revision: -1,
        payload: { id: "a", name: "A" },
      }),
    /configuration_changed_reload/,
  );
});
test("reference fallback remains information, missing temperature raises an alarm", () => {
  const s = new BrowserSimulator();
  const command = (action, payload) =>
    s.command({ action, payload, revision: s.revision });
  command("save_zone", {
    id: "a",
    name: "A",
    temperature_mode: "references",
    references: ["sensor.a"],
    fallback_offset: -1.5,
  });
  let state = command("simulation_input", {
    zone_id: "a",
    values: { wall: 23, references: { "sensor.a": null } },
  });
  assert.equal(state.zones[0].state.temperature.value, 21.5);
  assert.equal(state.zones[0].state.temperature.severity, "info");
  state = command("simulation_input", {
    zone_id: "a",
    values: { wall_online: false },
  });
  assert.equal(state.zones[0].state.temperature.severity, "alarm");
});
test("local NC/NO timers expire during a simulated HA failure", () => {
  for (const polarity of ["NC", "NO"]) {
    const s = new BrowserSimulator();
    const command = (action, payload) =>
      s.command({ action, payload, revision: s.revision });
    command("save_zone", { id: "a", name: "A", polarity, smoothing: 0 });
    command("simulation_input", { zone_id: "a", values: { wall: 19 } });
    command("pause", { value: true });
    const state = command("advance", { seconds: 86400 }).zones[0].state;
    assert.equal(state.opened, false);
    assert.equal(state.relay, polarity === "NO");
    assert.equal(state.reason, "lease_expired");
  }
});
const demoPath = process.env.HZP_BROWSER_HTML;
test(
  "single-file bundle boots the actual UI without a module loader or network",
  { skip: !demoPath },
  async () => {
    const html = readFileSync(demoPath, "utf8");
    assert.ok(html.includes("connect-src 'none'"));
    assert.ok(!/<(?:script|link)[^>]+(?:src|href)=/i.test(html));
    const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)];
    assert.equal(scripts.length, 1);
    assert.ok(!scripts[0][1].includes("import.meta"));
    let componentClass,
      startupRemoved = false;
    let formValues = [];
    class OfflineFormData {
      constructor() {
        this.values = new Map(formValues);
      }
      *[Symbol.iterator]() {
        yield* this.values;
      }
      get(key) {
        return this.values.get(key) ?? null;
      }
      has(key) {
        return this.values.has(key);
      }
      getAll(key) {
        return this.has(key) ? [this.get(key)] : [];
      }
    }
    const listeners = new Map();
    const shadow = {
      innerHTML: "",
      addEventListener(name, listener) {
        listeners.set(name, listener);
      },
      querySelector(selector) {
        return ["#wizardForm", "#dialogForm", "#ventilationForm"].includes(
          selector,
        )
          ? { reportValidity: () => true }
          : null;
      },
    };
    class Element {
      attachShadow() {
        this.shadowRoot = shadow;
      }
      get isConnected() {
        return true;
      }
    }
    let panel;
    const context = vm.createContext({
      HTMLElement: Element,
      customElements: {
        get: () => false,
        define(name, cls) {
          componentClass = cls;
        },
      },
      document: {
        querySelector(selector) {
          if (selector === "heatzone-pilot-panel") {
            panel = new componentClass();
            return panel;
          }
          if (selector === "#theme") return { addEventListener() {} };
          if (selector === "#startup")
            return {
              remove() {
                startupRemoved = true;
              },
            };
          throw new Error(selector);
        },
      },
      crypto: globalThis.crypto,
      FormData: OfflineFormData,
      structuredClone,
      setInterval: () => 0,
      clearInterval() {},
      setTimeout: () => 0,
      clearTimeout() {},
      requestAnimationFrame() {},
      fetch() {
        throw new Error("Network request attempted");
      },
    });
    vm.runInContext(scripts[0][1], context);
    await new Promise((resolve) => setImmediate(resolve));
    assert.ok(startupRemoved);
    assert.ok(shadow.innerHTML.includes("Your first heating zone"));
    assert.ok(shadow.innerHTML.includes("<style>"));
    assert.equal(panel._state.zones.length, 0);
    assert.equal(panel._state.simulation, true);
    await panel._request("save_zone", {
      id: "a",
      name: "Browser Test",
      smoothing: 0,
    });
    await panel._request("simulation_input", {
      zone_id: "a",
      values: { wall: 19 },
    });
    assert.equal(panel._state.zones[0].state.opened, true);
    for (const page of [
      "overview",
      "zones",
      "live",
      "history",
      "notifications",
      "help",
    ]) {
      panel._page = page;
      panel._render();
      assert.ok(shadow.innerHTML.includes("HeatZone"));
      const logo = readFileSync(
        new URL("../browser/icon.svg", import.meta.url),
        "utf8",
      ).trim();
      assert.ok(
        shadow.innerHTML.includes(
          `<span class="brand-icon" aria-hidden="true">${logo}</span>`,
        ),
      );
      assert.ok(!shadow.innerHTML.includes('href="panel.css"'));
    }
    const click = async (action) =>
      panel._click({ target: { closest: () => ({ dataset: { action } }) } });
    await click("add");
    formValues = [
      ["name", "My virtual zone"],
      ["group", "Test"],
    ];
    await click("wizard:next");
    assert.equal(panel._dialog.step, 1);
    formValues = [["polarity", "NO"]];
    await click("wizard:next");
    formValues = [
      ["temperature_mode", "references"],
      ["refCount", "2"],
      ["fallback_offset", "-1.5"],
    ];
    await click("wizard:next");
    formValues = [
      ["smoothing", "0"],
      ["min_on", "0"],
      ["min_off", "0"],
    ];
    await click("wizard:next");
    assert.equal(panel._dialog.step, 4);
    formValues = [];
    await click("wizard:save");
    assert.equal(panel._dialog, null);
    const created = panel._state.zones.at(-1);
    assert.equal(created.config.name, "My virtual zone");
    assert.equal(created.config.references.length, 2);
    assert.equal(created.config.polarity, "NO");
    panel._selected = created.config.id;
    await click("sim");
    formValues = [
      ["wall", "23"],
      ["target", "21"],
      ["humidity", "45"],
      ["wall_online", "on"],
      ["actuator_online", "on"],
      ["fail_0", "on"],
      ["fail_1", "on"],
    ];
    await click("sim:save");
    assert.equal(panel._dialog, null);
    assert.equal(panel.zone.state.temperature.value, 21.5);
    assert.equal(panel.zone.state.temperature.severity, "info");
    // The same wizard supports a sensor without a physical wall setpoint.
    await click("add");
    formValues = [["name", "Sensor only"]];
    await click("wizard:next");
    formValues = [
      ["source_kind", "sensor"],
      ["contacts", "binary_sensor.virtual"],
      ["contact_delay", "1"],
      ["polarity", "NC"],
    ];
    await click("wizard:next");
    formValues = [
      ["temperature_mode", "manual"],
      ["manual_offset", "0"],
    ];
    await click("wizard:next");
    formValues = [
      ["smoothing", "0"],
      ["min_on", "0"],
      ["min_off", "0"],
      ["source_max_age", "180"],
      ["valve_protection", "on"],
    ];
    await click("wizard:next");
    formValues = [];
    await click("wizard:save");
    const sensor = panel._state.zones.at(-1);
    panel._selected = sensor.config.id;
    assert.equal(sensor.config.source_kind, "sensor");
    assert.equal(sensor.config.sync_target, false);
    assert.equal(sensor.config.source_max_age, 10800);
    await panel._request("target", { zone_id: sensor.config.id, value: 24 });
    await click("sim");
    assert.ok(!shadow.innerHTML.includes('name="target"'));
    formValues = [
      ["wall", "20"],
      ["humidity", "45"],
      ["wall_online", "on"],
      ["actuator_online", "on"],
    ];
    await click("sim:save");
    assert.equal(panel.zone.state.target, 24);
    assert.equal(panel.zone.state.opened, true);
    await click("ventilation:" + sensor.config.id);
    assert.equal(panel._dialog.kind, "ventilation");
    assert.ok(shadow.innerHTML.includes('name="vent_notify_after"'));
    assert.ok(!/name="vent_auto_pause"[^>]*checked/.test(shadow.innerHTML));
    formValues = [
      ["vent_enabled", "on"],
      ["vent_notifications", "on"],
      ["vent_reminder_enabled", "on"],
      ["vent_use_humidity", "on"],
      ["vent_notify_after", "5"],
      ["vent_remind_after", "15"],
    ];
    await click("ventilation:save");
    assert.equal(panel._dialog, null);
    assert.equal(panel.zone.config.ventilation.notify_after, 300);
    assert.equal(panel.zone.config.ventilation.remind_after, 900);
    assert.equal(panel.zone.config.ventilation.auto_pause, false);
    assert.equal(panel.zone.state.opened, true);
    await click("ventilation:" + sensor.config.id);
    await click("ventilation:defaults");
    assert.equal(panel._dialog.config.notify_after, 600);
    assert.equal(panel._dialog.config.enabled, false);
    assert.equal(panel.zone.config.ventilation.notify_after, 300); // Draft only until Save.
    formValues = [
      ["vent_notifications", "on"],
      ["vent_reminder_enabled", "on"],
      ["vent_use_humidity", "on"],
    ];
    await click("ventilation:save");
    assert.equal(panel.zone.config.ventilation.enabled, false);
    assert.equal(panel.zone.config.ventilation.notify_after, 600);
    await panel._request("advance", { seconds: 600 });
    await panel._request("simulation_input", {
      zone_id: sensor.config.id,
      values: { wall: 21 },
    });
    panel._page = "history";
    panel._historyPeriod = "1h";
    panel._render();
    assert.ok(shadow.innerHTML.includes('viewBox="0 0 820 420"'));
    await click("history:zoom-in");
    assert.equal(panel._plot.end - panel._plot.start, 1800);
    listeners.get("change")({
      target: { name: "smoothCurves", checked: false },
    });
    assert.equal(panel._smoothCurves, false);
    assert.ok(!shadow.innerHTML.match(/data-series="temperature" d="[^\"]*C/));
    await click("history:zoom-reset");
    assert.equal(panel._plot.end - panel._plot.start, 3600);
    assert.equal(panel.zone.state.target, 24);
    await click("page:overview");
    assert.equal(panel.zone.config.contacts[0], "binary_sensor.virtual");
    assert.equal(panel.zone.config.contact_delay, 60);
    assert.equal(panel.zone.config.valve_protection, true);
    await click("vacation");
    formValues = [
      ["enabled", "on"],
      ["target", "16"],
      ["group", ""],
    ];
    await click("mode:save");
    assert.equal(panel.zone.effective_target, 16);
    assert.equal(panel.zone.state.target, 24);
    await click("frost:" + sensor.config.id);
    formValues = [
      ["enabled", "on"],
      ["target", "8"],
    ];
    await click("mode:save");
    assert.equal(panel.zone.effective_target, 8);
    await click("diagnose:" + sensor.config.id);
    assert.ok(shadow.innerHTML.includes("8.0 °C"));
    await click("cancel");
    await click("live:" + sensor.config.id);
    await click("sim");
    assert.ok(shadow.innerHTML.includes('name="contact_open"'));
    formValues = [
      ["wall", "6"],
      ["humidity", "45"],
      ["wall_online", "on"],
      ["actuator_online", "on"],
      ["contact_open", "on"],
    ];
    await click("sim:save");
    await click("advance:60");
    assert.equal(panel.zone.state.opened, true);
    assert.ok(panel._state.events.some((e) => e.message === "window_open"));
    await click("page:overview");
    await click("up:" + sensor.config.id);
    assert.equal(panel.zone.state.target, 24.5);
    assert.equal(panel.zone.effective_target, 8);
  },
);
