/** Shared GUI defaults and offline port; compare against the Python detector. */
export const VENTILATION_DEFAULTS = {
  enabled: false,
  auto_pause: false,
  notifications: true,
  reminder_enabled: true,
  use_humidity: true,
  window_seconds: 600,
  temperature_drop: 0.8,
  humidity_drop: 0.5,
  temperature_only_drop: 1.5,
  confirm_seconds: 60,
  recovery_rise: 0.4,
  recovery_seconds: 300,
  notify_after: 600,
  remind_after: 1200,
  repeat_seconds: 0,
  max_sample_age: 1800,
  pair_skew: 120,
  max_pause: 3600,
};
export const VENTILATION_FIELDS = {
  window_seconds: [120, 3600, 60],
  temperature_drop: [0.1, 10, 1],
  humidity_drop: [0.1, 10, 1],
  temperature_only_drop: [0.1, 10, 1],
  confirm_seconds: [0, 900, 60],
  recovery_rise: [0.1, 5, 1],
  recovery_seconds: [0, 1800, 60],
  notify_after: [0, 86400, 60],
  remind_after: [0, 86400, 60],
  repeat_seconds: [0, 86400, 60],
  max_sample_age: [60, 14400, 60],
  pair_skew: [0, 3600, 60],
  max_pause: [60, 14400, 60],
};
export function parseVentilation(data) {
  const fail = (code) => {
    throw Error(code);
  };
  if (
    !data ||
    typeof data !== "object" ||
    Array.isArray(data) ||
    Object.keys(data).some((k) => !(k in VENTILATION_DEFAULTS))
  )
    fail("ventilation_config");
  const c = { ...VENTILATION_DEFAULTS, ...data };
  for (const [key, value] of Object.entries(c)) {
    if (typeof VENTILATION_DEFAULTS[key] === "boolean") {
      if (typeof value !== "boolean") fail(key);
    } else {
      const [low, high] = VENTILATION_FIELDS[key];
      if (
        typeof value === "boolean" ||
        value === null ||
        typeof value === "object" ||
        (typeof value === "string" && !value.trim()) ||
        !Number.isFinite(Number(value)) ||
        Number(value) < low ||
        Number(value) > high
      )
        fail(key);
      c[key] = Number(value);
    }
  }
  if (c.temperature_only_drop < c.temperature_drop)
    fail("ventilation_temperature_thresholds");
  if (c.reminder_enabled && c.remind_after < c.notify_after)
    fail("ventilation_notification_times");
  return c;
}
const valid = (v, lo, hi) =>
  typeof v === "number" && Number.isFinite(v) && v >= lo && v <= hi;
export function absoluteHumidity(t, h) {
  return valid(t, -40, 85) && valid(h, 0, 100)
    ? (216.7 * ((h / 100) * 6.112 * Math.exp((17.62 * t) / (243.12 + t)))) /
        (273.15 + t)
    : null;
}
export class VentilationDetector {
  constructor() {
    this.samples = [];
    this.active = false;
    this.started = this.pending_since = this.recovery_since = null;
    this.low_temperature = this.last_report_at = this.last_id = null;
    this.status = "disabled";
    this.mode = "none";
    this.absolute = null;
    this.drop = this.moisture_drop = 0;
    this.sent_open = false;
    this.last_reminder = null;
  }
  update(now, data, c, { running = true } = {}) {
    if (!c.enabled) {
      this.status = "disabled";
      this.active = false;
      return null;
    }
    const temperature = data.wall,
      age = data.sample_age ?? data.ages?.wall ?? 0;
    const usable =
      running &&
      data.wall_online &&
      valid(temperature, -40, 85) &&
      valid(age, 0, c.max_sample_age);
    if (!usable) {
      this.status = "stale";
      this.pending_since = this.recovery_since = null;
      return null;
    }
    const humidity = data.humidity,
      humidityAge = data.humidity_age ?? age;
    const paired =
      c.use_humidity &&
      valid(humidityAge, 0, c.max_sample_age) &&
      Math.abs(age - humidityAge) <= c.pair_skew;
    const absolute = paired ? absoluteHumidity(temperature, humidity) : null;
    const reportId = data.sample_id ?? JSON.stringify([temperature, humidity]);
    const fresh = reportId !== this.last_id;
    let ended = null;
    if (fresh) {
      const reportAt = now - age;
      if (this.last_report_at !== null && reportAt < this.last_report_at - 1) {
        this.status = "stale";
        this.pending_since = this.recovery_since = null;
        return null;
      }
      if (
        this.last_report_at !== null &&
        reportAt - this.last_report_at > c.max_sample_age
      )
        Object.assign(this, new VentilationDetector());
      this.last_id = reportId;
      this.last_report_at = reportAt;
      this.absolute = absolute;
      while (
        this.samples.length &&
        reportAt - this.samples[0][0] > c.window_seconds
      )
        this.samples.shift();
      let signal = null;
      for (const [oldAt, oldT, oldA] of this.samples) {
        if (!(reportAt - oldAt > 0 && reportAt - oldAt <= c.window_seconds))
          continue;
        const drop = oldT - temperature,
          moistureDrop =
            oldA !== null && absolute !== null ? oldA - absolute : null;
        if (
          drop + 1e-9 >= c.temperature_drop &&
          moistureDrop !== null &&
          moistureDrop + 1e-9 >= c.humidity_drop
        ) {
          signal = ["combined", drop, moistureDrop];
          break;
        }
        if (drop + 1e-9 >= c.temperature_only_drop)
          signal = ["temperature_only", drop, moistureDrop ?? 0];
      }
      this.samples.push([reportAt, temperature, absolute]);
      if (this.samples.length > 4096) this.samples.shift();
      if (this.active) {
        this.low_temperature = Math.min(this.low_temperature, temperature);
        if (temperature + 1e-9 >= this.low_temperature + c.recovery_rise) {
          if (this.recovery_since === null) this.recovery_since = now;
        } else this.recovery_since = null;
      } else if (signal) {
        [this.mode, this.drop, this.moisture_drop] = signal;
        if (this.pending_since === null) this.pending_since = now;
      } else this.pending_since = null;
    }
    if (
      this.last_report_at === null ||
      now - this.last_report_at > c.max_sample_age
    ) {
      this.status = "stale";
      return null;
    }
    if (
      !this.active &&
      this.pending_since !== null &&
      now - this.pending_since >= c.confirm_seconds
    ) {
      this.active = true;
      this.started = this.pending_since;
      this.pending_since = null;
      this.low_temperature = temperature;
      this.sent_open = false;
      this.last_reminder = null;
    }
    if (
      this.active &&
      this.recovery_since !== null &&
      now - this.recovery_since >= c.recovery_seconds
    ) {
      ended = now - this.started;
      this.active = false;
      this.started = this.recovery_since = null;
      this.samples = [[this.last_report_at, temperature, absolute]];
    }
    this.status = this.active
      ? "airing"
      : this.pending_since !== null
        ? "pending"
        : this.samples.length < 2
          ? "learning"
          : "idle";
    return ended;
  }
  snapshot(now, c) {
    const elapsed =
      this.active && this.started !== null
        ? Math.max(0, now - this.started)
        : 0;
    return {
      active: this.active,
      status: this.status,
      mode: this.mode,
      elapsed,
      sample_age:
        this.last_report_at === null
          ? null
          : Math.max(0, now - this.last_report_at),
      absolute_humidity: this.absolute,
      temperature_drop: this.drop,
      humidity_drop: this.moisture_drop,
      heating_paused:
        c.enabled && c.auto_pause && this.active && elapsed < c.max_pause,
      pause_remaining:
        c.auto_pause && this.active ? Math.max(0, c.max_pause - elapsed) : 0,
    };
  }
  notices(now, c) {
    if (!c.notifications || !this.active || this.status === "stale") return [];
    const elapsed = Math.max(0, now - this.started),
      result = [];
    if (!this.sent_open && elapsed >= c.notify_after) {
      result.push("ventilation_open");
      this.sent_open = true;
    }
    if (
      c.reminder_enabled &&
      elapsed >= c.remind_after &&
      (this.last_reminder === null ||
        (c.repeat_seconds > 0 && now - this.last_reminder >= c.repeat_seconds))
    ) {
      result.push("ventilation_reminder");
      this.last_reminder = now;
    }
    return result.map((issue) => ({
      issue,
      elapsed,
      severity: "info",
      rule: issue === "ventilation_open" ? "Lüftungshinweis" : "Fenster prüfen",
    }));
  }
}
