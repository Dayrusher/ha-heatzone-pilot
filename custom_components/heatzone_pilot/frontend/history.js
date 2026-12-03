// History is read through Home Assistant's existing authenticated History API.
export const HISTORY_SERIES = ["temperature", "target", "wall", "humidity"];
export const CHART_LAYOUT = {
  width: 820,
  height: 240,
  left: 45,
  right: 755,
  top: 30,
  bottom: 175,
  heatingTop: 188,
  heatingBottom: 200,
  timeY: 224,
};
export const HISTORY_PERIODS = [
  "1h",
  "12h",
  "24h",
  "7d",
  "week",
  "30d",
  "month",
  "custom",
];

export function historyRange(
  period = "24h",
  offset = 0,
  now = Date.now() / 1000,
  custom = {},
) {
  let start, end;
  if (period === "custom") {
    start = new Date(custom.start).getTime() / 1000;
    end = new Date(custom.end).getTime() / 1000;
  } else if (period === "week" || period === "month") {
    const date = new Date(now * 1000);
    date.setHours(0, 0, 0, 0);
    if (period === "week") {
      date.setDate(date.getDate() - ((date.getDay() + 6) % 7) + offset * 7);
      start = date.getTime() / 1000;
      date.setDate(date.getDate() + 7);
    } else {
      date.setDate(1);
      date.setMonth(date.getMonth() + offset);
      start = date.getTime() / 1000;
      date.setMonth(date.getMonth() + 1);
    }
    end = Math.min(now, date.getTime() / 1000);
  } else {
    const span = {
      "1h": 3600,
      "12h": 43200,
      "24h": 86400,
      "7d": 604800,
      "30d": 2592000,
    }[period];
    if (!span) return null;
    end = now + offset * span;
    start = end - span;
  }
  if (
    !Number.isFinite(start) ||
    !Number.isFinite(end) ||
    end <= start ||
    end > now + 1 ||
    end - start > 93 * 86400
  )
    return null;
  return { start, end };
}

export function mergeHistory(result, entities, start, end) {
  const events = [];
  for (const [key, entity] of Object.entries(entities)) {
    for (const row of result?.[entity.entity_id] ?? []) {
      const stamp = row.lu ?? row.last_updated ?? row.last_changed;
      const time = typeof stamp === "number" ? stamp : Date.parse(stamp) / 1000;
      const raw = row.s ?? row.state;
      const unit =
        (row.a ?? row.attributes)?.unit_of_measurement ?? entity.unit;
      let value =
        (typeof raw === "string" && raw.trim() !== "") ||
        typeof raw === "number"
          ? Number(raw)
          : NaN;
      if (Number.isFinite(value)) {
        if (key === "humidity") {
          if (unit !== "%" || value < 0 || value > 100) value = null;
        } else if (unit === "°F") value = (value - 32) / 1.8;
        else if (unit === "K") value -= 273.15;
      } else value = null;
      if (key === "opened")
        value = raw === "on" ? true : raw === "off" ? false : null;
      if (Number.isFinite(time) && time <= end)
        events.push({ time, key, value });
    }
  }
  if (!events.length) return [];
  events.sort((a, b) => a.time - b.time);
  const values = Object.fromEntries(
    [...HISTORY_SERIES, "opened"].map((key) => [key, null]),
  );
  const samples = [{ time: start, ...values }];
  for (const event of events) {
    values[event.key] = event.value;
    const sample = { time: Math.max(start, event.time), ...values };
    if (samples.at(-1).time === sample.time)
      samples[samples.length - 1] = sample;
    else samples.push(sample);
  }
  if (samples.at(-1).time < end) samples.push({ time: end, ...values });
  return samples;
}

export function nearestSample(samples, time) {
  if (!samples.length) return -1;
  let low = 0,
    high = samples.length - 1;
  while (low < high) {
    const middle = Math.floor((low + high) / 2);
    if (samples[middle].time < time) low = middle + 1;
    else high = middle;
  }
  return low > 0 &&
    Math.abs(samples[low - 1].time - time) <= Math.abs(samples[low].time - time)
    ? low - 1
    : low;
}

export function reduceHistory(samples, buckets = 600) {
  if (samples.length <= buckets * 2) return samples;
  const selected = new Set([0, samples.length - 1]);
  // Keep every binary edge: a short heating phase must never disappear into
  // the temperature reduction, or move to the edge of a reduction bucket.
  for (let i = 1; i < samples.length; i++) {
    if ((samples[i].opened ?? null) !== (samples[i - 1].opened ?? null)) {
      selected.add(i - 1);
      selected.add(i);
    }
  }
  const stride = Math.ceil(samples.length / buckets);
  for (let begin = 0; begin < samples.length; begin += stride) {
    const end = Math.min(samples.length, begin + stride);
    selected.add(begin);
    selected.add(end - 1);
    for (const key of HISTORY_SERIES) {
      let min = null,
        max = null,
        firstGap = null,
        lastGap = null;
      for (let i = begin; i < end; i++) {
        if (
          typeof samples[i][key] !== "number" ||
          !Number.isFinite(samples[i][key])
        ) {
          firstGap ??= i;
          lastGap = i;
        } else {
          if (min === null || samples[i][key] < samples[min][key]) min = i;
          if (max === null || samples[i][key] > samples[max][key]) max = i;
        }
      }
      for (const index of [min, max, firstGap, lastGap])
        if (index !== null) selected.add(index);
    }
  }
  return [...selected].sort((a, b) => a - b).map((i) => samples[i]);
}

export function heatingIntervals(samples, start, end) {
  if (!Number.isFinite(start) || !Number.isFinite(end) || end <= start)
    return [];
  const result = [];
  let cursor = start,
    opened = null;
  const append = (stop) => {
    if (stop <= cursor) return;
    const last = result.at(-1);
    if (last && last.opened === opened) last.end = stop;
    else result.push({ start: cursor, end: stop, opened });
    cursor = stop;
  };
  for (const sample of samples
    .filter((s) => Number.isFinite(s.time) && s.time <= end)
    .sort((a, b) => a.time - b.time)) {
    if (sample.time > start) append(sample.time);
    opened = typeof sample.opened === "boolean" ? sample.opened : null;
  }
  append(end);
  return result;
}

export function clipHistory(samples, start, end) {
  if (!samples.some((s) => s.time <= end)) return [];
  const result = [
    {
      time: start,
      ...Object.fromEntries(
        [...HISTORY_SERIES, "opened"].map((k) => [k, null]),
      ),
    },
  ];
  for (const sample of samples) {
    if (!Number.isFinite(sample.time) || sample.time > end) continue;
    const point = { ...sample, time: Math.max(start, sample.time) };
    if (result.at(-1).time === point.time) result[result.length - 1] = point;
    else result.push(point);
  }
  if (result.at(-1).time < end) result.push({ ...result.at(-1), time: end });
  return result;
}
