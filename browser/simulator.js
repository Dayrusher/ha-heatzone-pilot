/** Offline browser port of the Python simulation domain. No device or network I/O.
 * Differential fixtures compare command snapshots with tools/simulator.py.
 */
import {
  parseVentilation,
  VentilationDetector,
} from "../custom_components/heatzone_pilot/frontend/ventilation.js";
const simCopy = (value) => JSON.parse(JSON.stringify(value));
const simFail = (code) => {
  throw new Error(code);
};
const simObject = (value) =>
  value !== null && typeof value === "object" && !Array.isArray(value);
const simBool = (value, key) =>
  typeof value === "boolean" ? value : simFail(key);
function simNumber(value, low, high, key) {
  if (
    value === null ||
    typeof value === "boolean" ||
    !["number", "string"].includes(typeof value) ||
    (typeof value === "string" && !value.trim())
  )
    simFail(key);
  const n = Number(value);
  if (!Number.isFinite(n) || n < low || n > high) simFail(key);
  return n;
}
function simText(value, key, limit = 100) {
  if (typeof value !== "string" || !value.trim() || value.length > limit)
    simFail(key);
  return value.trim();
}
const SIM_DEFAULTS = {
  id: "",
  name: "Zone",
  group: "",
  contacts: [],
  contact_pause: false,
  valve_protection: false,
  contact_delay: 600,
  frost: false,
  frost_target: 8,
  thermostat: "",
  source_kind: "st1820",
  temperature_sensor: "",
  humidity_sensor: "",
  source_max_age: 10800,
  sync_target: true,
  ventilation: {},
  actuator: "",
  references: [],
  polarity: "NC",
  temperature_mode: "manual",
  manual_offset: 0,
  fallback_offset: 0,
  min_on: 3600,
  min_off: 1800,
  cold_tolerance: 0.3,
  hot_tolerance: 0.2,
  smoothing: 600,
  max_age: 1800,
  min_target: 5,
  max_target: 30,
  target_step: 0.5,
  lease_seconds: 86400,
  renew_seconds: 300,
};
const SIM_BOUNDS = {
  contact_delay: [0, 86400],
  frost_target: [5, 15],
  manual_offset: [-10, 10],
  fallback_offset: [-10, 10],
  min_on: [0, 86400],
  min_off: [0, 86400],
  cold_tolerance: [0.05, 5],
  hot_tolerance: [0.05, 5],
  smoothing: [0, 3600],
  max_age: [60, 86400],
  min_target: [5, 35],
  max_target: [5, 35],
  target_step: [0.1, 1],
  lease_seconds: [600, 86400],
  renew_seconds: [30, 3600],
  source_max_age: [60, 86400],
};
function simZone(data) {
  if (!simObject(data)) simFail("zone");
  if (Object.keys(data).some((key) => !Object.hasOwn(SIM_DEFAULTS, key)))
    simFail("unknown_zone_field");
  const c = {
    ...simCopy(SIM_DEFAULTS),
    id:
      globalThis.crypto?.randomUUID?.().replaceAll("-", "") ??
      `z${Date.now().toString(36)}${Math.random().toString(36).slice(2)}`,
    ...simCopy(data),
  };
  c.id = simText(c.id, "id", 64);
  if (!/^[a-zA-Z0-9_-]+$/.test(c.id)) simFail("id");
  c.name = simText(c.name, "name");
  if (typeof c.group !== "string" || c.group.length > 100) simFail("group");
  c.group = c.group.trim();
  for (const [key, domain] of [
    ["thermostat", "climate"],
    ["actuator", "switch"],
    ["temperature_sensor", "sensor"],
    ["humidity_sensor", "sensor"],
  ]) {
    if (
      typeof c[key] !== "string" ||
      (c[key] && !new RegExp(`^${domain}\\.[a-z0-9_]+$`).test(c[key]))
    )
      simFail(key);
  }
  if (!["st1820", "climate", "sensor"].includes(c.source_kind))
    simFail("source_kind");
  simBool(c.frost, "frost");
  simBool(c.valve_protection, "valve_protection");
  simBool(c.contact_pause, "contact_pause");
  if (
    !Array.isArray(c.contacts) ||
    c.contacts.length > 20 ||
    new Set(c.contacts).size !== c.contacts.length ||
    c.contacts.some(
      (x) => typeof x !== "string" || !/^binary_sensor\.[a-z0-9_]+$/.test(x),
    )
  )
    simFail("contacts");
  simBool(c.sync_target, "sync_target");
  if (c.source_kind === "sensor") {
    c.thermostat = "";
    c.sync_target = false;
  } else c.temperature_sensor = "";
  if (c.source_kind === "st1820") c.sync_target = true;
  c.ventilation = parseVentilation(c.ventilation);
  if (
    !Array.isArray(c.references) ||
    c.references.length > 20 ||
    c.references.some(
      (r) => typeof r !== "string" || !/^sensor\.[a-z0-9_]+$/.test(r),
    )
  )
    simFail("references");
  if (new Set(c.references).size !== c.references.length)
    simFail("duplicate_reference");
  if (!["NC", "NO"].includes(c.polarity)) simFail("polarity");
  if (!["manual", "references"].includes(c.temperature_mode))
    simFail("temperature_mode");
  if (c.temperature_mode === "references" && !c.references.length)
    simFail("references_required");
  for (const [key, [low, high]] of Object.entries(SIM_BOUNDS))
    c[key] = simNumber(c[key], low, high, key);
  if (c.min_target >= c.max_target) simFail("target_range");
  if (c.renew_seconds >= c.lease_seconds / 2) simFail("renew_interval");
  if (![0.1, 0.5, 1].includes(c.target_step)) simFail("target_step");
  return c;
}
const SIM_ISSUES = [
  "reference_partial",
  "reference_fallback",
  "no_temperature",
  "actuator_unavailable",
  "sync_error",
];
const simDefaultNotifications = () => ({
  enabled: true,
  recovery: true,
  targets: [],
  rules: [
    {
      id: "info",
      name: "Information",
      after: 900,
      issues: ["reference_partial", "reference_fallback"],
      enabled: true,
    },
    {
      id: "warning",
      name: "Störung",
      after: 900,
      issues: ["no_temperature", "actuator_unavailable", "sync_error"],
      enabled: true,
    },
    {
      id: "reminder",
      name: "Erinnerung",
      after: 21600,
      issues: ["no_temperature", "actuator_unavailable"],
      enabled: true,
    },
    {
      id: "critical",
      name: "Heizfreigabe läuft bald ab",
      after: 82800,
      issues: ["no_temperature", "actuator_unavailable"],
      enabled: true,
      clock: "lease",
    },
    {
      id: "expiry",
      name: "Heizfreigabe abgelaufen",
      after: 86400,
      issues: ["no_temperature", "actuator_unavailable"],
      enabled: true,
      clock: "lease",
    },
  ],
});
function simNotifications(data) {
  if (
    !simObject(data) ||
    Object.keys(data).some(
      (k) => !["enabled", "recovery", "targets", "rules"].includes(k),
    )
  )
    simFail("notification_config");
  const n = { ...simDefaultNotifications(), ...simCopy(data) };
  simBool(n.enabled, "enabled");
  simBool(n.recovery, "recovery");
  if (
    !Array.isArray(n.targets) ||
    n.targets.length > 20 ||
    n.targets.some(
      (t) => typeof t !== "string" || !/^notify\.[a-z0-9_]+$/.test(t),
    ) ||
    new Set(n.targets).size !== n.targets.length
  )
    simFail("targets");
  if (!Array.isArray(n.rules) || n.rules.length > 30) simFail("rules");
  const seen = new Set();
  n.rules = n.rules.map((r) => {
    const required = ["id", "name", "after", "issues", "enabled"];
    if (
      !simObject(r) ||
      required.some((k) => !Object.hasOwn(r, k)) ||
      Object.keys(r).some((k) => ![...required, "zones", "clock"].includes(k))
    )
      simFail("rule");
    const id = simText(r.id, "rule_id", 64);
    if (seen.has(id)) simFail("duplicate_rule");
    seen.add(id);
    if (
      !Array.isArray(r.issues) ||
      !r.issues.length ||
      r.issues.some((i) => !SIM_ISSUES.includes(i))
    )
      simFail("rule_issues");
    const zones = Object.hasOwn(r, "zones") ? r.zones : [],
      clock = Object.hasOwn(r, "clock") ? r.clock : "fault";
    if (
      !Array.isArray(zones) ||
      zones.length > 100 ||
      zones.some((z) => typeof z !== "string")
    )
      simFail("rule_zones");
    if (!["fault", "lease"].includes(clock)) simFail("rule_clock");
    return {
      id,
      name: simText(r.name, "rule_name"),
      after: simNumber(r.after, 0, 604800, "rule_after"),
      issues: [...new Set(r.issues)],
      enabled: simBool(r.enabled, "rule_enabled"),
      zones: [...new Set(zones)],
      clock,
    };
  });
  return n;
}
class SimSync {
  constructor(target) {
    Object.assign(this, {
      target,
      pending: null,
      pending_since: null,
      old_wall: null,
      failed_target: null,
      status: "initializing",
      timeout: 15,
    });
  }
  fail(reason) {
    this.failed_target = reason === "not_confirmed" ? this.pending : null;
    this.pending = this.pending_since = null;
    this.status = reason;
  }
  request(value, wall, now, online) {
    if (!online) {
      this.status = "offline";
      simFail("thermostat_offline");
    }
    value = simNumber(value, 5, 35, "target");
    if (this.pending !== null) simFail("synchronization_pending");
    this.old_wall = wall;
    this.failed_target = null;
    this.pending = value;
    this.pending_since = now;
    this.status = "pending";
  }
  observe(wall, now, online) {
    if (!online) {
      this.fail("offline");
      return this.target;
    }
    if (wall === null || !Number.isFinite(wall) || wall < 5 || wall > 35) {
      this.fail("invalid_wall_target");
      return this.target;
    }
    if (this.pending !== null) {
      if (Math.abs(wall - this.pending) < 0.049) {
        this.target = wall;
        this.pending = this.pending_since = null;
        this.failed_target = null;
        this.status = "synchronized";
      } else if (
        this.old_wall !== null &&
        Math.abs(wall - this.old_wall) >= 0.049
      ) {
        this.target = wall;
        this.pending = this.pending_since = null;
        this.failed_target = null;
        this.status = "device_changed";
      } else if (
        this.pending_since !== null &&
        now - this.pending_since >= this.timeout
      ) {
        this.target = wall;
        this.fail("not_confirmed");
      }
    } else {
      this.target = wall;
      if (
        this.status !== "not_confirmed" ||
        this.old_wall === null ||
        Math.abs(wall - this.old_wall) >= 0.049
      ) {
        this.status = "synchronized";
        this.failed_target = null;
      }
    }
    return this.target;
  }
}
const simValid = (value, age, available, maxAge) =>
  available &&
  typeof value === "number" &&
  Number.isFinite(value) &&
  value >= -40 &&
  value <= 85 &&
  Number.isFinite(age) &&
  age >= -60 &&
  age <= maxAge;
function simTemperature(c, input) {
  const result = {
    value: null,
    source: "none",
    severity: null,
    issue: null,
    reference_mean: null,
    valid_references: 0,
  };
  const wall = simValid(
    input.wall,
    input.ages.wall ?? 0,
    input.wall_online,
    c.source_kind === "sensor" ? c.source_max_age : c.max_age,
  );
  if (c.temperature_mode === "references") {
    const values = c.references
      .filter((r) =>
        simValid(input.references[r], input.ages[r] ?? 0, true, c.max_age),
      )
      .map((r) => input.references[r]);
    if (values.length) {
      const mean = values.reduce((a, b) => a + b, 0) / values.length,
        missing = values.length < c.references.length;
      return {
        ...result,
        value: mean,
        source: "references",
        severity: missing ? "info" : null,
        issue: missing ? "reference_partial" : null,
        reference_mean: mean,
        valid_references: values.length,
      };
    }
    if (wall)
      return {
        ...result,
        value: input.wall + c.fallback_offset,
        source: "fallback",
        severity: "info",
        issue: "reference_fallback",
      };
  } else if (wall)
    return {
      ...result,
      value: input.wall + c.manual_offset,
      source: { st1820: "st1820", climate: "thermostat", sensor: "sensor" }[
        c.source_kind
      ],
    };
  return { ...result, severity: "alarm", issue: "no_temperature" };
}
class SimController {
  constructor(config) {
    this.config = config;
    this.state = {
      target: 21,
      enabled: true,
      opened: false,
      manual_reopen_pending: false,
      relay: config.polarity !== "NC",
      last_transition: null,
      lease_deadline: null,
      last_renewed: null,
      filtered: null,
      filter_source: "none",
      last_evaluated: null,
      temperature: {
        value: null,
        source: "none",
        severity: null,
        issue: null,
        reference_mean: null,
        valid_references: 0,
      },
      reason: "initializing",
      blocked_seconds: 0,
      exercise_until: null,
      heating_seconds: 0,
      cycles: 0,
    };
    this.state.target = this.normalize(
      Math.max(config.min_target, Math.min(config.max_target, 21)),
    );
  }
  normalize(value) {
    const c = this.config,
      n = simNumber(value, c.min_target, c.max_target, "target");
    return Math.min(
      c.max_target,
      Math.max(
        c.min_target,
        Number(
          (Math.floor(n / c.target_step + 0.5 + 1e-9) * c.target_step).toFixed(
            2,
          ),
        ),
      ),
    );
  }
  switch(opened, now) {
    const s = this.state;
    if (s.opened !== opened) {
      s.last_transition = now;
      if (opened) s.cycles++;
    }
    s.opened = opened;
    if (opened) s.manual_reopen_pending = false;
    s.relay = this.config.polarity === "NC" ? opened : !opened;
    if (!opened) s.lease_deadline = s.last_renewed = null;
  }
  setEnabled(value) {
    const enabled = simBool(value, "enabled");
    if (!enabled) this.state.manual_reopen_pending = false;
    else if (!this.state.enabled)
      this.state.manual_reopen_pending = this.state.opened !== true;
    this.state.enabled = enabled;
  }
  evaluate(
    now,
    input,
    summer,
    paused,
    ventilationHold = false,
    windowHold = false,
    effective = this.state.target,
    exerciseDue = false,
  ) {
    const c = this.config,
      s = this.state,
      elapsed =
        s.last_evaluated !== null ? Math.max(0, now - s.last_evaluated) : 0;
    if (s.opened)
      s.heating_seconds += Math.max(
        0,
        Math.min(now, s.lease_deadline ?? now) - (s.last_evaluated ?? now),
      );
    s.last_evaluated = now;
    s.blocked_seconds = 0;
    const expired =
      s.opened && s.lease_deadline !== null && now >= s.lease_deadline;
    if (expired) {
      this.switch(false, s.lease_deadline);
      s.reason = "lease_expired";
    }
    const resetFilter = () => {
      s.filtered = null;
      s.filter_source = "none";
    };
    if (paused) {
      s.manual_reopen_pending = false;
      resetFilter();
      s.reason =
        expired || s.reason === "lease_expired"
          ? "lease_expired"
          : "controller_paused";
      return;
    }
    s.temperature = simTemperature(c, input);
    const exercising = s.exercise_until !== null;
    const hold = !s.enabled || ventilationHold || windowHold;
    const valid = input.actuator_online && s.temperature.value != null;
    if (!summer && !hold && valid) {
      if (
        s.filtered === null ||
        s.filter_source !== s.temperature.source ||
        !c.smoothing
      )
        s.filtered = s.temperature.value;
      else if (elapsed)
        s.filtered +=
          (1 - Math.exp(-elapsed / c.smoothing)) *
          (s.temperature.value - s.filtered);
      s.filter_source = s.temperature.source;
    } else resetFilter();
    const demand =
      s.filtered !== null && s.filtered <= effective - c.cold_tolerance;
    const eligible =
      !hold &&
      valid &&
      c.valve_protection &&
      !demand &&
      (!c.contacts.length || input.contact_open === false);
    if (
      eligible &&
      ((exercising && s.opened && now < s.exercise_until) ||
        (!exercising && exerciseDue && s.opened === false))
    ) {
      if (!exercising) {
        s.manual_reopen_pending = false;
        s.exercise_until = now + 300;
        this.switch(true, now);
        s.last_renewed = now;
        s.lease_deadline = s.exercise_until;
      }
      s.reason = "valve_exercise";
      return;
    }
    if (exercising) {
      s.exercise_until = null;
      if (!demand) {
        this.switch(false, now);
        if (!summer && !hold && valid) {
          s.reason = "exercise_ended";
          return;
        }
      } else {
        s.last_renewed = null;
        if (s.opened) s.last_transition = now;
      }
    }
    if (summer || !s.enabled || ventilationHold || windowHold) {
      s.manual_reopen_pending = false;
      resetFilter();
      this.switch(false, now);
      s.reason = summer
        ? "summer"
        : !s.enabled
          ? "disabled"
          : windowHold
            ? "window_open"
            : "ventilation";
      return;
    }
    if (s.temperature.value === null || !input.actuator_online) {
      resetFilter();
      s.reason =
        expired || s.reason === "lease_expired"
          ? "lease_expired"
          : s.temperature.value === null
            ? "no_temperature"
            : "actuator_unavailable";
      return;
    }
    let desired = s.opened;
    if (s.filtered <= effective - c.cold_tolerance) desired = true;
    else if (s.filtered >= effective + c.hot_tolerance) desired = false;
    if (desired !== s.opened && s.last_transition !== null) {
      const remaining = Math.max(
        0,
        (s.opened ? c.min_on : s.manual_reopen_pending ? 0 : c.min_off) -
          (now - s.last_transition),
      );
      if (remaining) {
        s.blocked_seconds = remaining;
        s.reason = s.opened ? "minimum_on" : "minimum_off";
        desired = s.opened;
      } else s.reason = desired ? "heating" : "satisfied";
    } else s.reason = desired ? "heating" : "satisfied";
    this.switch(desired, now);
    if (
      s.opened &&
      (s.last_renewed === null || now - s.last_renewed >= c.renew_seconds)
    ) {
      s.last_renewed = now;
      s.lease_deadline = now + c.lease_seconds;
    }
  }
}
export class BrowserSimulator {
  constructor(version = "0.5.0b1") {
    this.version = version;
    this.zones = new Map();
    this.summer = false;
    this.vacation = { enabled: false, target: 16, group: "" };
    this.paused = false;
    this.now = 0;
    this.revision = 0;
    this.notifications = simDefaultNotifications();
    this.events = [];
    this.activeIssues = new Map();
    this.sent = new Set();
    this.faultLease = new Map();
  }
  event(zone, message, severity = "info") {
    this.events.unshift({
      at: new Date().toISOString(),
      simulation_seconds: this.now,
      zone_id: zone,
      message,
      severity,
    });
    this.events.length = Math.min(300, this.events.length);
  }
  zone(id) {
    return this.zones.get(id) ?? simFail("unknown_zone");
  }
  putZone(data) {
    const c = simZone(data),
      old = this.zones.get(c.id);
    const candidates = [...this.zones.values()]
      .filter((z) => z.config.id !== c.id)
      .map((z) => z.config)
      .concat(c);
    if (candidates.length > 100) simFail("too_many_zones");
    for (const key of ["id", "thermostat", "actuator"]) {
      const values = candidates.map((z) => z[key]).filter(Boolean);
      if (new Set(values).size !== values.length) simFail(`duplicate_${key}`);
    }
    const changed = old && JSON.stringify(old.config) !== JSON.stringify(c);
    if (old && old.controller.state.opened !== false && changed)
      simFail("disable_zone_before_edit");
    if (old) {
      if (
        old.config.valve_protection !== c.valve_protection ||
        old.config.actuator !== c.actuator ||
        old.config.polarity !== c.polarity
      )
        old.exerciseDue = null;
      if (JSON.stringify(old.config.contacts) !== JSON.stringify(c.contacts)) {
        delete old.inputs.contact_open;
        old.contactSince = null;
        old.contactSent = false;
      }
      old.config = c;
      old.controller.config = c;
      const s = old.controller.state;
      s.target = old.controller.normalize(
        Math.max(c.min_target, Math.min(c.max_target, s.target)),
      );
      if (changed) {
        s.filtered = null;
        s.filter_source = "none";
        old.sync = new SimSync(s.target);
        old.inputs.target = s.target;
        old.ventilation = new VentilationDetector();
      }
    } else {
      const controller = new SimController(c);
      this.zones.set(c.id, {
        config: c,
        controller,
        sync: new SimSync(controller.state.target),
        ventilation: new VentilationDetector(),
        inputs: {
          wall: 21,
          target: controller.state.target,
          humidity: 45,
          wall_online: true,
          actuator_online: true,
          references: {},
          ages: {},
        },
        history: [],
        lastReason: null,
      });
    }
    const zone = this.zones.get(c.id);
    if (c.contacts.length) zone.inputs.contact_open ??= false;
    if (c.source_kind === "sensor" || !c.sync_target)
      zone.sync.status = "local";
    for (const ref of c.references)
      if (!Object.hasOwn(zone.inputs.references, ref))
        zone.inputs.references[ref] = 21;
    this.revision++;
    this.event(c.id, "zone_saved");
  }
  removeZone(id) {
    if (this.zone(id).controller.state.opened !== false)
      simFail("disable_zone_before_delete");
    this.zones.delete(id);
    this.faultLease.delete(id);
    for (const key of this.activeIssues.keys())
      if (JSON.parse(key)[0] === id) this.activeIssues.delete(key);
    for (const key of this.sent)
      if (JSON.parse(key)[0] === id) this.sent.delete(key);
    for (const rule of this.notifications.rules)
      if ((rule.zones ?? []).includes(id)) {
        rule.zones = rule.zones.filter((z) => z !== id);
        if (!rule.zones.length) rule.enabled = false;
      }
    this.revision++;
    this.event(null, "zone_removed");
  }
  input(id, data) {
    const z = this.zone(id);
    if (
      !simObject(data) ||
      Object.keys(data).some(
        (k) =>
          ![
            "wall",
            "target",
            "humidity",
            "contact_open",
            "wall_online",
            "actuator_online",
            "references",
          ].includes(k),
      )
    )
      simFail("simulation_input");
    const clean = simCopy(data);
    for (const key of ["wall", "target", "humidity"])
      if (Object.hasOwn(data, key))
        clean[key] =
          data[key] === null
            ? null
            : key === "target"
              ? z.controller.normalize(data[key])
              : simNumber(
                  data[key],
                  key === "humidity" ? 0 : -40,
                  key === "humidity" ? 100 : 85,
                  key,
                );
    for (const key of ["wall_online", "actuator_online", "contact_open"])
      if (Object.hasOwn(data, key)) simBool(data[key], key);
    if (Object.hasOwn(data, "references")) {
      if (
        !simObject(data.references) ||
        Object.keys(data.references).some(
          (r) => !z.config.references.includes(r),
        )
      )
        simFail("references");
      clean.references = { ...z.inputs.references };
      for (const [key, value] of Object.entries(data.references))
        clean.references[key] =
          value === null ? null : simNumber(value, -40, 85, "reference");
    }
    Object.assign(z.inputs, clean);
    if (
      Object.keys(data).some((k) =>
        ["wall", "humidity", "wall_online"].includes(k),
      )
    )
      Object.assign(z.inputs, {
        sample_id: this.now,
        sample_age: 0,
        humidity_age: 0,
      });
    if (Object.hasOwn(data, "target")) this.event(id, "wall_setpoint_changed");
  }
  notify(id, zone, lastRenewed) {
    const state = zone.controller.state,
      issues = new Set();
    if (state.temperature.issue) issues.add(state.temperature.issue);
    if (!zone.inputs.actuator_online) issues.add("actuator_unavailable");
    if (
      ![
        "initializing",
        "synchronized",
        "device_changed",
        "pending",
        "local",
      ].includes(zone.sync.status)
    )
      issues.add("sync_error");
    if (issues.has("no_temperature") || issues.has("actuator_unavailable")) {
      if (!this.faultLease.has(id) && lastRenewed !== null)
        this.faultLease.set(id, lastRenewed);
    } else this.faultLease.delete(id);
    const emitted = [];
    for (const key of this.activeIssues.keys()) {
      const [zid, issue] = JSON.parse(key);
      if (zid !== id || issues.has(issue)) continue;
      this.activeIssues.delete(key);
      let wasSent = false;
      for (const token of this.sent) {
        const [sz, si] = JSON.parse(token);
        if (sz === id && si === issue) {
          wasSent = true;
          this.sent.delete(token);
        }
      }
      if (this.notifications.enabled && this.notifications.recovery && wasSent)
        emitted.push({ issue, rule: "recovery", severity: "info" });
    }
    for (const issue of [...issues].sort()) {
      const key = JSON.stringify([id, issue]);
      if (!this.activeIssues.has(key)) this.activeIssues.set(key, this.now);
      if (!this.notifications.enabled) continue;
      for (const rule of this.notifications.rules) {
        const token = JSON.stringify([id, issue, rule.id]),
          start =
            rule.clock === "lease"
              ? this.faultLease.get(id)
              : this.activeIssues.get(key);
        if (
          rule.enabled &&
          rule.issues.includes(issue) &&
          (!rule.zones?.length || rule.zones.includes(id)) &&
          start != null &&
          !this.sent.has(token) &&
          this.now - start >=
            (rule.clock === "lease" &&
            rule.id === "expiry" &&
            rule.after === 86400
              ? zone.config.lease_seconds
              : rule.clock === "lease" &&
                  rule.id === "critical" &&
                  rule.after === 82800
                ? this.now - start >= zone.config.lease_seconds
                  ? Infinity
                  : zone.config.lease_seconds -
                    Math.min(3600, zone.config.lease_seconds / 10)
                : rule.after)
        ) {
          this.sent.add(token);
          emitted.push({
            issue,
            rule: rule.name,
            severity: issue.startsWith("reference_") ? "info" : "alarm",
          });
        }
      }
    }
    for (const message of emitted) {
      this.event(id, "notification", message.severity);
      this.events[0].notification = message;
    }
  }
  effective(z) {
    const v = this.vacation,
      t = z.controller.state.target;
    return z.config.frost
      ? z.config.frost_target
      : v.enabled && (!v.group || v.group === z.config.group)
        ? Math.min(t, v.target)
        : t;
  }
  tick(now) {
    if (now < this.now) simFail("time_must_be_monotonic");
    this.now = now;
    let busy = [...this.zones.values()].some(
      (z) => z.controller.state.exercise_until != null,
    );
    for (const [id, z] of this.zones) {
      const s = z.controller.state,
        lastRenewed = s.last_renewed;
      if (
        !this.paused &&
        (z.config.source_kind === "st1820" ||
          (z.config.source_kind === "climate" && z.config.sync_target))
      )
        s.target = z.sync.observe(z.inputs.target, now, z.inputs.wall_online);
      if (z.config.source_kind === "sensor" || !z.config.sync_target) {
        z.sync.status = "local";
        z.inputs.target = s.target;
      }
      const ended = z.ventilation.update(now, z.inputs, z.config.ventilation, {
        running: !this.paused,
      });
      if (!this.paused && this.notifications.enabled) {
        if (
          ended !== null &&
          z.config.ventilation.notifications &&
          this.notifications.recovery
        )
          this.ventilationNotice(id, {
            issue: "ventilation_ended",
            elapsed: ended,
            severity: "info",
            rule: "Lüftungssignal abgeklungen",
          });
        for (const notice of z.ventilation.notices(now, z.config.ventilation))
          this.ventilationNotice(id, notice);
      }
      const contact =
        z.config.contacts.length && z.inputs.contact_open === true;
      if (contact) {
        z.contactSince ??= now;
        const elapsed = now - z.contactSince;
        if (
          !z.contactSent &&
          elapsed >= z.config.contact_delay &&
          this.notifications.enabled &&
          !this.paused
        ) {
          z.contactSent = true;
          this.ventilationNotice(id, {
            issue: "window_open",
            rule: "window_open",
            elapsed,
            severity: "info",
          });
        }
      } else {
        z.contactSince = null;
        z.contactSent = false;
      }
      const track =
        z.config.valve_protection && s.enabled && z.inputs.actuator_online;
      if (!track || s.opened !== false) z.exerciseDue = null;
      else z.exerciseDue ??= now + 14 * 86400;
      z.controller.evaluate(
        now,
        z.inputs,
        this.summer,
        this.paused,
        z.ventilation.snapshot(now, z.config.ventilation).heating_paused,
        contact && z.config.contact_pause,
        this.effective(z),
        !busy && z.exerciseDue != null && now >= z.exerciseDue,
      );
      if (s.exercise_until != null) busy = true;
      if (s.opened !== false) z.exerciseDue = null;
      else if (track) z.exerciseDue ??= now + 14 * 86400;
      if (s.reason !== z.lastReason) {
        this.event(id, s.reason);
        z.lastReason = s.reason;
      }
      if (!this.paused) this.notify(id, z, lastRenewed);
      const sample = {
        time: now,
        temperature: s.temperature.value,
        target: this.effective(z),
        filtered: s.filtered,
        blocked: s.blocked_seconds,
        airing: z.config.ventilation.enabled ? z.ventilation.active : null,
        fault: s.temperature.value == null || !z.inputs.actuator_online,
        wall: z.inputs.wall,
        humidity:
          z.config.humidity_sensor || z.inputs.wall_online
            ? z.inputs.humidity
            : null,
        opened: z.inputs.actuator_online
          ? s.opened && s.exercise_until === null
          : null,
      };
      if (z.history.at(-1)?.time === now)
        z.history[z.history.length - 1] = sample;
      else {
        z.history.push(sample);
        if (z.history.length > 2880) z.history.shift();
      }
    }
  }
  export() {
    return {
      schema: 1,
      vacation: this.vacation,
      calibrations: {},
      zones: [...this.zones.values()].map((z) => z.config),
      summer: this.summer,
      notifications: this.notifications,
      preferences: Object.fromEntries(
        [...this.zones].map(([id, z]) => [
          id,
          {
            target: z.controller.state.target,
            enabled: z.controller.state.enabled,
          },
        ]),
      ),
    };
  }
  ventilationNotice(id, notice) {
    this.event(id, notice.issue, "info");
    this.events[0].notification = notice;
  }
  snapshot() {
    return simCopy({
      version: this.version,
      simulation: true,
      hardware_writes: false,
      heat_demand:
        !this.summer &&
        !this.paused &&
        [...this.zones.values()].some((z) => {
          const s = z.controller.state;
          return (
            s.enabled &&
            s.opened &&
            ["heating", "minimum_on"].includes(s.reason) &&
            z.inputs.actuator_online
          );
        }),
      controls_allowed: true,
      mode: "simulation",
      configuration: this.export(),
      summer: this.summer,
      paused: this.paused,
      now: this.now,
      revision: this.revision,
      notifications: this.notifications,
      zones: [...this.zones.values()].map((z) => ({
        config: z.config,
        effective_target: this.effective(z),
        exercise_in:
          z.exerciseDue == null ? null : Math.max(0, z.exerciseDue - this.now),
        state: {
          ...z.controller.state,
          lease_remaining: z.controller.state.lease_deadline
            ? Math.max(0, z.controller.state.lease_deadline - this.now)
            : null,
        },
        sync: z.sync,
        execution: null,
        calibration: null,
        ventilation: {
          ...z.ventilation.snapshot(this.now, z.config.ventilation),
          pause_requested: z.ventilation.snapshot(
            this.now,
            z.config.ventilation,
          ).heating_paused,
          heating_paused:
            z.ventilation.snapshot(this.now, z.config.ventilation)
              .heating_paused && z.controller.state.opened === false,
        },
        inputs: z.inputs,
        history: z.history.slice(-1441),
      })),
      events: this.events,
      hardware_checks: {
        timer_24h: "user_confirmed",
        timer_renewal: "bench_verified",
        st1820_offset_display: "user_confirmed",
        restart: "bench_verified",
      },
      catalog: {
        thermostats: [],
        actuators: [],
        sensors: [],
        humidity_sensors: [],
        notify_targets: [],
      },
    });
  }
  command(msg) {
    const { action, payload = {} } = msg;
    if (action === "get") return this.snapshot();
    if (msg.revision !== this.revision) simFail("configuration_changed_reload");
    if (!simObject(payload)) simFail("payload");
    switch (action) {
      case "save_zone":
        this.putZone(payload);
        break;
      case "delete_zone":
        this.removeZone(payload.zone_id);
        break;
      case "simulation_input":
        this.input(payload.zone_id, payload.values);
        break;
      case "target": {
        const z = this.zone(payload.zone_id);
        if (this.paused) simFail("controller_paused");
        const value = z.controller.normalize(payload.value);
        if (z.config.source_kind === "sensor" || !z.config.sync_target) {
          z.controller.state.target = z.sync.target = z.inputs.target = value;
          z.sync.status = "local";
          this.event(payload.zone_id, "setpoint_local");
          break;
        }
        z.sync.request(value, z.inputs.target, this.now, z.inputs.wall_online);
        z.inputs.target = value;
        this.event(payload.zone_id, "setpoint_requested");
        break;
      }
      case "ventilation": {
        const z = this.zone(payload.zone_id),
          settings = parseVentilation(payload.settings);
        if (JSON.stringify(settings) !== JSON.stringify(z.config.ventilation))
          z.ventilation = new VentilationDetector();
        z.config.ventilation = settings;
        z.controller.config = z.config;
        this.revision++;
        this.event(payload.zone_id, "ventilation_settings_saved");
        break;
      }
      case "enable": {
        const z = this.zone(payload.zone_id);
        if (this.paused) simFail("controller_paused");
        z.controller.setEnabled(payload.value);
        this.event(
          payload.zone_id,
          payload.value ? "zone_enabled" : "zone_disabled",
        );
        break;
      }
      case "frost": {
        const c = this.zone(payload.zone_id).config;
        const temp = simNumber(payload.target, 5, 15, "frost_target");
        c.frost = simBool(payload.enabled, "enabled");
        c.frost_target = temp;
        break;
      }
      case "vacation": {
        if (typeof payload.group !== "string") simFail("vacation");
        this.vacation = {
          group: payload.group,
          enabled: simBool(payload.enabled, "enabled"),
          target: simNumber(payload.target, 5, 30, "target"),
        };
        break;
      }
      case "import_config": {
        if (
          this.zones.size ||
          payload.schema !== 1 ||
          !Array.isArray(payload.zones) ||
          !payload.zones.length
        )
          simFail("import_empty");
        const staged = new BrowserSimulator(this.version);
        staged.notifications = simNotifications(payload.notifications ?? {});
        if (staged.notifications.targets.length)
          simFail("simulator_has_no_real_notification_targets");
        staged.summer = simBool(payload.summer ?? false, "summer");
        if (payload.vacation)
          staged.command({
            action: "vacation",
            payload: payload.vacation,
            revision: 0,
          });
        for (const c of payload.zones) {
          if (staged.zones.has(c.id)) simFail("duplicate_id");
          staged.putZone(c);
          const z = staged.zone(c.id);
          z.controller.setEnabled(false);
          z.inputs.target =
            z.sync.target =
            z.controller.state.target =
              z.controller.normalize(
                payload.preferences?.[c.id]?.target ??
                  z.controller.state.target,
              );
        }
        Object.assign(this, {
          events: staged.events,
          zones: staged.zones,
          vacation: staged.vacation,
          summer: staged.summer,
          notifications: staged.notifications,
        });
        break;
      }
      case "summer":
        if (this.paused) simFail("controller_paused");
        this.summer = simBool(payload.value, "summer");
        break;
      case "pause":
        this.paused = simBool(payload.value, "paused");
        break;
      case "advance": {
        const seconds = simNumber(payload.seconds, 0, 604800, "seconds"),
          end = this.now + seconds;
        while (this.now < end) this.tick(Math.min(end, this.now + 60));
        if (seconds === 0) this.tick(this.now);
        break;
      }
      case "notifications": {
        const n = simNotifications(payload);
        if (n.targets.length)
          simFail("simulator_has_no_real_notification_targets");
        this.notifications = n;
        break;
      }
      case "test_notification":
        this.event(null, "test_notification");
        break;
      default:
        simFail("unknown_action");
    }
    this.revision++;
    this.tick(this.now);
    return this.snapshot();
  }
}
