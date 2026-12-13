// Calculations use recorded changes, never the number of samples as a weight.
export function periodStats(samples) {
  let min = Infinity,
    max = -Infinity,
    total = 0,
    coverage = 0,
    comfort = 0,
    paired = 0,
    heat = 0,
    known = 0,
    starts = 0,
    air = 0,
    airKnown = 0,
    airStarts = 0;
  for (let i = 0; i < samples.length; i++) {
    const a = samples[i],
      b = samples[i + 1],
      dt = b ? Math.max(0, b.time - a.time) : 0;
    if (Number.isFinite(a.temperature)) {
      min = Math.min(min, a.temperature);
      max = Math.max(max, a.temperature);
      coverage += dt;
      total += dt * a.temperature;
      if (Number.isFinite(a.target)) {
        paired += dt;
        if (Math.abs(a.temperature - a.target) <= 0.5) comfort += dt;
      }
    }
    if (typeof a.opened === "boolean") {
      known += dt;
      if (a.opened) heat += dt;
      else if (b?.opened === true) starts++;
    }
    if (typeof a.airing === "boolean") {
      airKnown += dt;
      if (a.airing) air += dt;
      else if (b?.airing === true) airStarts++;
    }
  }
  return {
    min: Number.isFinite(min) ? min : null,
    max: Number.isFinite(max) ? max : null,
    avg: coverage ? total / coverage : null,
    coverage,
    comfort: paired ? Math.round((100 * comfort) / paired) : null,
    heat: known ? heat : null,
    known,
    starts: known ? starts : null,
    air: airKnown ? air : null,
    airStarts: airKnown ? airStarts : null,
  };
}
export function historyCsv(samples) {
  const keys = [
    "temperature",
    "target",
    "filtered",
    "wall",
    "humidity",
    "opened",
    "fault",
    "blocked",
    "airing",
    "compare",
  ];
  return (
    [
      "time_utc,temperature_c,target_c,filtered_c,source_c,humidity_pct,heating,fault,lock_seconds,airing,comparison_c",
      ...samples.map((s) =>
        [
          new Date(s.time * 1000).toISOString(),
          ...keys.map((k) =>
            Number.isFinite(s[k]) || typeof s[k] === "boolean"
              ? Number(s[k])
              : "",
          ),
        ].join(","),
      ),
    ].join("\r\n") + "\r\n"
  );
}
export function miniPath(samples, start, end) {
  let low = Infinity,
    high = -Infinity,
    pen = false;
  for (const { temperature: t } of samples)
    if (Number.isFinite(t)) {
      low = Math.min(low, t);
      high = Math.max(high, t);
    }
  if (!(end > start)) return "";
  return samples
    .map(({ time, temperature: t }) => {
      if (!Number.isFinite(t)) {
        pen = false;
        return "";
      }
      const x = (240 * (time - start)) / (end - start),
        y = 18 - (28 * (t - (low + high) / 2)) / Math.max(1, high - low);
      const part = (pen ? "L" : "M") + x.toFixed(2) + "," + y.toFixed(2);
      pen = true;
      return part;
    })
    .join("");
}
export function withComparison(samples, other) {
  const times = new Map(samples.map((s) => [s.time, s]));
  for (const s of other) if (!times.has(s.time)) times.set(s.time, null);
  let a = {},
    j = 0,
    compare = null;
  return [...times.keys()]
    .sort((x, y) => x - y)
    .map((time) => {
      a = times.get(time) ?? a;
      while (j < other.length && other[j].time <= time)
        compare = other[j++].temperature;
      return { ...a, time, compare };
    });
}
export function copyZone(c, id, name) {
  return {
    ...structuredClone(c),
    id,
    name,
    actuator: "",
    thermostat: "",
    temperature_sensor: "",
    humidity_sensor: "",
    contacts: [],
    references: [],
    temperature_mode: "manual",
    frost: false,
    valve_protection: false,
  };
}
export function bindZoom(root, handler) {
  let pinch = null;
  const distance = (t) =>
    Math.hypot(t[0].clientX - t[1].clientX, t[0].clientY - t[1].clientY);
  root.addEventListener(
    "wheel",
    (e) => {
      const plot = e.target.closest?.(".history-chart");
      const delta = e.deltaY || (e.shiftKey ? e.deltaX : 0);
      if (!plot || !delta || e.ctrlKey) return;
      const r = plot.getBoundingClientRect();
      if (handler(delta < 0 ? 0.8 : 1.25, (e.clientX - r.left) / r.width))
        e.preventDefault();
    },
    { passive: false },
  );
  root.addEventListener("touchstart", (e) => {
    if (e.touches.length === 2 && e.target.closest?.(".history-chart"))
      pinch = { start: distance(e.touches), factor: 1 };
  });
  root.addEventListener(
    "touchmove",
    (e) => {
      if (pinch && e.touches.length === 2) {
        e.preventDefault();
        pinch.factor = pinch.start / Math.max(1, distance(e.touches));
      }
    },
    { passive: false },
  );
  root.addEventListener("touchend", () => {
    if (pinch) handler(pinch.factor, 0.5);
    pinch = null;
  });
  root.addEventListener("touchcancel", () => {
    pinch = null;
  });
}
