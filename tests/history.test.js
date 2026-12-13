import test from "node:test";
import assert from "node:assert/strict";
import {
  historyRange,
  mergeHistory,
  nearestSample,
  reduceHistory,
  heatingIntervals,
  clipHistory,
  zoomHistory,
  panHistory,
  curvePath,
} from "../custom_components/heatzone_pilot/frontend/history.js";
import { chart } from "../custom_components/heatzone_pilot/frontend/model.js";

test("zoom keeps a hovered timestamp in place and clamps time bounds and minimum span", () => {
  const bounds = { start: 0, end: 3600 };
  assert.deepEqual(zoomHistory(bounds, bounds, 0.5), { start: 900, end: 2700 });
  assert.deepEqual(zoomHistory(bounds, bounds, 0.5, 900), {
    start: 450,
    end: 2250,
  });
  assert.deepEqual(zoomHistory({ start: 0, end: 120 }, bounds, 0.5, 0), {
    start: 0,
    end: 60,
  });
  assert.deepEqual(zoomHistory({ start: 3540, end: 3600 }, bounds, 0.5, 3600), {
    start: 3540,
    end: 3600,
  });
  assert.deepEqual(zoomHistory({ start: 100, end: 200 }, bounds, 100), bounds);
  assert.deepEqual(
    zoomHistory({ start: 0, end: 30 }, { start: 0, end: 30 }, 0.5),
    { start: 0, end: 30 },
  );
  for (const factor of [NaN, 0, -1])
    assert.equal(zoomHistory(bounds, bounds, factor), null);
});

test("time panning never leaves the loaded rolling or calendar range", () => {
  const bounds = { start: 100, end: 1000 };
  assert.deepEqual(panHistory({ start: 300, end: 600 }, bounds, -1), {
    start: 100,
    end: 400,
  });
  assert.deepEqual(panHistory({ start: 600, end: 900 }, bounds, 1), {
    start: 700,
    end: 1000,
  });
  assert.deepEqual(panHistory({ start: 0, end: 1800 }, bounds, 0), bounds);
  assert.equal(panHistory(bounds, bounds, NaN), null);
});

test("soft curves pass through measured spikes without overshooting adjacent readings", () => {
  const points = [
    { x: 0, y: 20 },
    { x: 0.1, y: 22 },
    { x: 30, y: 20 },
    { x: 70, y: 20 },
    { x: 71, y: 21 },
    { x: 100, y: 19 },
  ];
  const path = curvePath(points);
  const segments = [
    ...path.matchAll(
      /C([-\d.]+),([-\d.]+) ([-\d.]+),([-\d.]+) ([-\d.]+),([-\d.]+)/g,
    ),
  ];
  assert.equal(segments.length, points.length - 1);
  segments.forEach((match, i) => {
    const [, x1, y1, x2, y2, x, y] = match.map(Number);
    assert.equal(x, points[i + 1].x);
    assert.equal(y, points[i + 1].y);
    for (let j = 0; j <= 100; j++) {
      const t = j / 100,
        u = 1 - t;
      const value =
        u ** 3 * points[i].y +
        3 * u * u * t * y1 +
        3 * u * t * t * y2 +
        t ** 3 * y;
      assert.ok(
        value >= Math.min(points[i].y, y) - 0.002 &&
          value <= Math.max(points[i].y, y) + 0.002,
      );
      assert.ok(x1 >= points[i].x - 0.001 && x2 <= x + 0.001);
    }
  });
  assert.doesNotMatch(curvePath(points, false), /C/);
  assert.deepEqual(points[1], { x: 0.1, y: 22 });
});

test("soft curves split at missing and unordered points and show isolated observations", () => {
  const path = curvePath([
    { x: 0, y: 20 },
    { x: 1, y: 21 },
    null,
    { x: 2, y: 22 },
    { x: 3, y: 20 },
    { x: 4, y: 21 },
    null,
    { x: 5, y: 19 },
  ]);
  assert.equal((path.match(/M/g) || []).length, 3);
  assert.match(path, /M5,19 l0.001,0$/);
  assert.doesNotMatch(
    curvePath([
      { x: 1, y: 20 },
      { x: 1, y: 21 },
      { x: 0, y: 22 },
      { x: 2, y: NaN },
    ]),
    /NaN|Infinity|undefined/,
  );
});

test("history reduction retains every data gap and setpoint edge", () => {
  const samples = Array.from({ length: 10000 }, (_, time) => ({
    time,
    temperature: 20,
    target: 21,
    humidity: 50,
  }));
  for (const time of [502, 512, 522, 532]) samples[time].temperature = null;
  samples[503].temperature = 24;
  samples[515].target = 23;
  const reduced = reduceHistory(samples, 10);
  for (const time of [502, 503, 512, 513, 522, 523, 532, 533, 515, 516])
    assert.ok(reduced.includes(samples[time]), String(time));
  const svg = chart(reduced);
  assert.equal(
    (svg.match(/data-series="temperature" d="([^"]*)"/)[1].match(/M/g) || [])
      .length,
    5,
  );
  assert.match(svg, /data-series="target" d="[^\"]*H/);
});

test("rolling periods and navigation use exact bounds", () => {
  for (const [period, span] of [
    ["1h", 3600],
    ["12h", 43200],
    ["24h", 86400],
    ["7d", 604800],
    ["30d", 2592000],
  ]) {
    assert.deepEqual(historyRange(period, -1, 10000000), {
      start: 10000000 - 2 * span,
      end: 10000000 - span,
    });
  }
});
test("calendar weeks start on Monday and months preserve their actual length", () => {
  const now = new Date(2026, 10, 30, 12).getTime() / 1000;
  const week = historyRange("week", 0, now),
    month = historyRange("month", -1, now);
  assert.equal(new Date(week.start * 1000).getDay(), 1);
  assert.equal(week.end, now);
  assert.equal(new Date(month.start * 1000).getMonth(), 9);
  assert.equal(new Date(month.end * 1000).getMonth(), 10);
  assert.equal(new Date(month.start * 1000).getDate(), 1);
});
test("invalid, reversed, future and oversized custom periods are rejected", () => {
  for (const bounds of [
    { start: "bad", end: "bad" },
    { start: "2026-11-30", end: "2026-11-01" },
    { start: "2026-01-01", end: "2026-12-01" },
    { start: "2026-11-29", end: "2026-12-30" },
  ])
    assert.equal(
      historyRange("custom", 0, Date.parse("2026-12-01") / 1000, bounds),
      null,
    );
  assert.ok(
    historyRange("custom", 0, Date.parse("2026-12-01") / 1000, {
      start: "2026-11-29T12:00",
      end: "2026-11-30T12:00",
    }),
  );
});
test("Recorder rows merge by time, normalize Fahrenheit, and retain unavailable gaps", () => {
  const entities = {
    temperature: { entity_id: "sensor.renamed", unit: "°C" },
    target: { entity_id: "sensor.target", unit: "°C" },
    wall: { entity_id: "sensor.wall", unit: "°C" },
  };
  const samples = mergeHistory(
    {
      "sensor.renamed": [
        { s: "68", lu: 10, a: { unit_of_measurement: "°F" } },
        { s: "unavailable", lu: 20, a: {} },
        { s: "21", lu: 30, a: { unit_of_measurement: "°C" } },
      ],
      "sensor.target": [{ s: "22", lu: 5, a: {} }],
    },
    entities,
    0,
    40,
  );
  assert.equal(samples[0].temperature, null);
  assert.equal(samples.find((s) => s.time === 10).temperature, 20);
  assert.equal(samples.find((s) => s.time === 20).temperature, null);
  assert.equal(samples.at(-1).time, 40);
  assert.equal(samples.at(-1).target, 22);
  assert.equal(samples.at(-1).wall, null);
  assert.equal(samples.at(-1).temperature, 21);
  assert.deepEqual(mergeHistory({}, entities, 0, 40), []);
});
test("nearest-point lookup handles both edges and exact data points", () => {
  const samples = [0, 10, 20].map((time) => ({ time }));
  assert.equal(nearestSample(samples, -1), 0);
  assert.equal(nearestSample(samples, 99), 2);
  assert.equal(nearestSample(samples, 11), 1);
  assert.equal(nearestSample([], 0), -1);
});

test("humidity history retains percentages, zero and outages without temperature conversion", () => {
  const entities = { humidity: { entity_id: "sensor.rh", unit: "%" } };
  const samples = mergeHistory(
    {
      "sensor.rh": [
        { s: "0", lu: 1 },
        { s: "100", lu: 2 },
        { s: "unavailable", lu: 3 },
        { s: "55.5", lu: 4 },
        { s: "101", lu: 5 },
        { s: "-1", lu: 6 },
        { s: "50", lu: 7, a: { unit_of_measurement: "°F" } },
      ],
    },
    entities,
    0,
    8,
  );
  assert.deepEqual(
    samples.map((s) => s.humidity),
    [null, 0, 100, null, 55.5, null, null, null, null],
  );
});

test("humidity uses a separate fixed percent axis and preserves gaps", () => {
  const svg = chart([
    { time: 0, temperature: 20, humidity: 0 },
    { time: 1, temperature: 21, humidity: 100 },
    { time: 2, temperature: 20, humidity: null },
    { time: 3, temperature: 21, humidity: 50 },
  ]);
  assert.match(svg, /data-low="19" data-high="22"/);
  assert.match(svg, />0 %<\/text>/);
  assert.match(svg, />100 %<\/text>/);
  const path = svg.match(/data-series="humidity" d="([^"]*)"/)[1];
  assert.match(path, /^M45,345 L281.667,30\s+M755,187.5 l0.001,0$/);
});

test("humidity-only history renders while missing and out-of-range values remain empty", () => {
  const svg = chart([
    { time: 0, humidity: 40 },
    { time: 1, humidity: 50 },
  ]);
  assert.match(svg, /data-series="humidity" d="M45,219 L755,187.5"/);
  assert.doesNotMatch(svg, /text-anchor="end">[\d.]+°/);
  assert.equal(
    chart([
      { time: 0, humidity: null },
      { time: 1, humidity: 101 },
    ]),
    "",
  );
});
test("render reduction preserves spikes, gaps and end points", () => {
  const samples = Array.from({ length: 10000 }, (_, time) => ({
    time,
    temperature: 20,
    target: 21,
    wall: 22,
    humidity: 50,
  }));
  samples[501].temperature = 99;
  samples[502].temperature = null;
  samples[511].humidity = 100;
  samples[512].humidity = null;
  const reduced = reduceHistory(samples, 100);
  assert.ok(reduced.length < 2000);
  assert.ok(reduced.includes(samples[501]));
  assert.ok(reduced.includes(samples[502]));
  assert.ok(reduced.includes(samples[511]));
  assert.ok(reduced.includes(samples[512]));
  assert.equal(reduced[0].time, 0);
  assert.equal(reduced.at(-1).time, 9999);
  assert.match(chart(reduced, "de", { start: 0, end: 10000 }), /data-low=/);
});

test("valve Recorder history keeps initial state, exact edges and unknown gaps", () => {
  const samples = mergeHistory(
    {
      "binary_sensor.renamed": [
        { s: "on", lu: -10 },
        { s: "off", lu: 10 },
        { s: "unavailable", lu: 20 },
        { s: "unknown", lu: 25 },
        { s: "on", lu: 30 },
        { s: "0", lu: 35 },
        { s: "off", lu: 40 },
        { s: "on", lu: 60 },
      ],
    },
    { opened: { entity_id: "binary_sensor.renamed", unit: null } },
    0,
    50,
  );
  assert.deepEqual(heatingIntervals(samples, 0, 50), [
    { start: 0, end: 10, opened: true },
    { start: 10, end: 20, opened: false },
    { start: 20, end: 30, opened: null },
    { start: 30, end: 35, opened: true },
    { start: 35, end: 40, opened: null },
    { start: 40, end: 50, opened: false },
  ]);
});

test("heating intervals clip to bounds and do not invent states before observations", () => {
  const samples = [
    { time: 15, opened: true },
    { time: 25, opened: false },
    { time: 30, opened: false },
  ];
  assert.deepEqual(heatingIntervals(samples, 10, 40), [
    { start: 10, end: 15, opened: null },
    { start: 15, end: 25, opened: true },
    { start: 25, end: 40, opened: false },
  ]);
  assert.deepEqual(heatingIntervals(samples, 20, 23), [
    { start: 20, end: 23, opened: true },
  ]);
  assert.deepEqual(heatingIntervals([], 0, 10), [
    { start: 0, end: 10, opened: null },
  ]);
  assert.deepEqual(heatingIntervals(samples, 10, 10), []);
});

test("binary edges and one-second heating phases survive large history reduction", () => {
  const samples = Array.from({ length: 10000 }, (_, time) => ({
    time,
    temperature: 20,
    opened: false,
  }));
  for (const [time, opened] of [
    [501, true],
    [502, false],
    [511, null],
    [512, false],
    [9000, true],
    [9001, false],
  ])
    samples[time].opened = opened;
  const reduced = reduceHistory(samples, 10);
  assert.deepEqual(
    heatingIntervals(reduced, 0, 9999),
    heatingIntervals(samples, 0, 9999),
  );
  assert.ok(reduced.length < 500);
});

test("heating-only charts render colored, closed and unknown timeline sections", () => {
  const svg = chart(
    [
      { time: 0, opened: true },
      { time: 10, opened: false },
      { time: 20, opened: null },
      { time: 30, opened: true },
    ],
    "en",
    { start: 0, end: 40 },
  );
  assert.match(svg, /data-series="heating"/);
  assert.equal((svg.match(/data-heating-state="on"/g) || []).length, 2);
  assert.match(svg, /data-heating-state="off"/);
  assert.match(svg, /data-heating-state="unknown"[^>]+fill="none"/);
  assert.doesNotMatch(svg, /NaN|undefined/);
});

test("simulator period clipping carries the prior valve state and preserves missing prehistory", () => {
  const samples = [
    { time: 10, temperature: 20, opened: true },
    { time: 30, temperature: 21, opened: false },
  ];
  const clipped = clipHistory(samples, 20, 40);
  assert.deepEqual(heatingIntervals(clipped, 20, 40), [
    { start: 20, end: 30, opened: true },
    { start: 30, end: 40, opened: false },
  ]);
  assert.equal(clipped[0].temperature, 20);
  assert.equal(clipHistory(samples, 0, 40)[0].opened, null);
  assert.deepEqual(clipHistory(samples, 0, 5), []);
});

import {
  periodStats,
  historyCsv,
  withComparison,
  miniPath,
} from "../custom_components/heatzone_pilot/frontend/insights.js";

test("time-weighted comfort, heat and air ignore gaps and unknown starts", () => {
  const samples = [
    { time: 0, opened: true, temperature: 21, target: 21, airing: false },
    { time: 10, opened: false, temperature: 19, target: 21, airing: true },
    { time: 40, opened: true, temperature: null, airing: false },
    { time: 45, opened: null },
    { time: 60, opened: true },
  ];
  const stats = periodStats(samples);
  assert.equal(stats.avg, 19.5);
  assert.equal(stats.comfort, 25);
  assert.equal(stats.heat, 15);
  assert.equal(stats.known, 45);
  assert.equal(stats.starts, 1);
  assert.equal(stats.air, 30);
  assert.equal(stats.airStarts, 1);
  assert.equal(periodStats([{ time: 0 }, { time: 30 }]).heat, null);
  assert.equal(historyCsv(samples).trim().split("\n").length, 6);
  assert.ok(!miniPath(samples, 0, 60).includes("NaN"));
});
test("comparison preserves independent transitions without interpolation", () => {
  const joined = withComparison(
    [
      { time: 0, temperature: 18 },
      { time: 20, temperature: 20 },
    ],
    [
      { time: 5, temperature: 22 },
      { time: 20, temperature: 23 },
    ],
  );
  assert.deepEqual(
    joined.map((p) => [p.time, p.temperature, p.compare]),
    [
      [0, 18, null],
      [5, 18, 22],
      [20, 20, 23],
    ],
  );
});
test("archived targets fall back to the original series before upgrade", () => {
  const samples = mergeHistory(
    {
      a: [{ lu: 0, s: "22" }],
      b: [
        { lu: 10, s: "16" },
        { lu: 12, s: "unavailable" },
      ],
      c: [
        { lu: 5, s: "on" },
        { lu: 10, s: "off" },
      ],
    },
    {
      target: { entity_id: "a" },
      effective: { entity_id: "b" },
      airing: { entity_id: "c" },
    },
    0,
    20,
  );
  assert.deepEqual(
    samples.map((p) => p.target),
    [22, 22, 16, null, null],
  );
  assert.equal(periodStats(samples).air, 5);
});
test("calendar days begin at local midnight", () => {
  const now = new Date(2026, 11, 13, 16).getTime() / 1000;
  assert.equal(
    historyRange("today", 0, now).start,
    new Date(2026, 11, 13).getTime() / 1000,
  );
  assert.equal(
    historyRange("today", -1, now).end,
    historyRange("today", 0, now).start,
  );
});

import { bindZoom } from "../custom_components/heatzone_pilot/frontend/insights.js";
test("zoom handles vertical and shift-remapped wheel events and pinch", () => {
  const listeners = {},
    factors = [];
  bindZoom({ addEventListener: (k, cb) => (listeners[k] = cb) }, (factor) => {
    factors.push(factor);
    return true;
  });
  const event = {
    target: {
      closest: () => ({
        getBoundingClientRect: () => ({ left: 0, width: 500 }),
      }),
    },
    clientX: 125,
    preventDefault: () => {},
  };
  listeners.wheel({ ...event, deltaY: -10 });
  listeners.wheel({ ...event, shiftKey: true, deltaX: 20, deltaY: 0 });
  listeners.wheel({ ...event, deltaX: 20, deltaY: 0 });
  const pinch = (x) => ({
    ...event,
    touches: [
      { clientX: 0, clientY: 0 },
      { clientX: x, clientY: 0 },
    ],
  });
  listeners.touchstart(pinch(30));
  listeners.touchmove(pinch(60));
  listeners.touchend({});
  assert.deepEqual(factors, [0.8, 1.25, 0.5]);
});
test("valve exercise is not counted as heat", () => {
  const rows = [
    { lu: 0, s: "off" },
    { lu: 60, s: "on", a: { valve_exercise: true } },
    { lu: 360, s: "off" },
  ];
  const points = mergeHistory(
    { valve: rows },
    { opened: { entity_id: "valve" } },
    0,
    600,
  );
  assert.equal(periodStats(points).heat, 0);
  assert.equal(periodStats(points).starts, 0);
});
