import test from "node:test";
import assert from "node:assert/strict";
import {
  historyRange,
  mergeHistory,
  nearestSample,
  reduceHistory,
  heatingIntervals,
  clipHistory,
} from "../custom_components/heatzone_pilot/frontend/history.js";
import { chart } from "../custom_components/heatzone_pilot/frontend/model.js";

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
  assert.match(path, /^M45.0,175.0 L281.7,30.0\s+M755.0,102.5$/);
});

test("humidity-only history renders while missing and out-of-range values remain empty", () => {
  const svg = chart([
    { time: 0, humidity: 40 },
    { time: 1, humidity: 50 },
  ]);
  assert.match(svg, /data-series="humidity" d="M45.0,117.0 L755.0,102.5"/);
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
