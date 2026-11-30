import test from "node:test";
import assert from "node:assert/strict";
import {
  historyRange,
  mergeHistory,
  nearestSample,
  reduceHistory,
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
test("render reduction preserves spikes, gaps and end points", () => {
  const samples = Array.from({ length: 10000 }, (_, time) => ({
    time,
    temperature: 20,
    target: 21,
    wall: 22,
  }));
  samples[501].temperature = 99;
  samples[502].temperature = null;
  const reduced = reduceHistory(samples, 100);
  assert.ok(reduced.length < 2000);
  assert.ok(reduced.includes(samples[501]));
  assert.ok(reduced.includes(samples[502]));
  assert.equal(reduced[0].time, 0);
  assert.equal(reduced.at(-1).time, 9999);
  assert.match(chart(reduced, "de", { start: 0, end: 10000 }), /data-low=/);
});
