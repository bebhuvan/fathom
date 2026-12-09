import { test } from "node:test";
import assert from "node:assert/strict";
import {
  byDay,
  byPartOfDay,
  partOfDay,
  ticks,
  indiaDay,
  indiaTime,
  mostCarried,
  pulse,
  PULSE,
  singleSource,
} from "../../src/data/whatsnew.ts";
import { wireEntry } from "./fixtures.ts";

test("days and times are India time", () => {
  assert.equal(indiaDay("2026-11-28T20:00:00Z"), "2026-11-29");
  assert.equal(indiaTime("2026-11-28T20:00:00Z"), "01:30");
});

test("items are grouped by their day in India, newest first", () => {
  const days = byDay([
    wireEntry({ accession_id: "EC·001·S01", published_at: "2026-11-28T05:00:00Z" }),
    wireEntry({ accession_id: "EC·001·S02", published_at: "2026-11-28T20:00:00Z" }),
    wireEntry({ accession_id: "EC·001·S03", published_at: "2026-11-28T10:00:00Z" }),
  ]);
  assert.deepEqual(
    days.map((d) => [d.day, d.entries.map((e) => e.accession_id)]),
    [
      ["2026-11-29", ["EC·001·S02"]],
      ["2026-11-28", ["EC·001·S03", "EC·001·S01"]],
    ],
  );
});

test("the strip draws only the last 84 hours, stacks items in one slot, and counts the rest", () => {
  const now = "2026-11-30T12:00:00Z";
  const p = pulse(
    [
      wireEntry({ published_at: "2026-11-30T10:00:00Z" }),
      wireEntry({ published_at: "2026-11-30T10:30:00Z" }),
      wireEntry({ published_at: "2026-11-20T10:00:00Z" }),
    ],
    now,
  );
  assert.equal(p.marks.length, 2);
  assert.equal(p.left, 1);
  assert.equal(p.marks[0]?.x, p.marks[1]?.x);
  assert.ok((p.marks[1]?.y ?? 0) < (p.marks[0]?.y ?? 0));
  for (const m of p.marks) assert.ok(m.x >= 0 && m.x <= PULSE.width && m.y >= 0);
  assert.equal(p.days.length, 3);
});

test("most carried: by how many sources had it, only items two or more had", () => {
  const items = [
    wireEntry({ accession_id: "a", source_count: 3, published_at: "2026-11-28T01:00:00Z" }),
    wireEntry({ accession_id: "b", source_count: 1 }),
    wireEntry({ accession_id: "c", source_count: 7 }),
    wireEntry({ accession_id: "d", source_count: 3, published_at: "2026-11-28T09:00:00Z" }),
  ];
  assert.deepEqual(
    mostCarried(items, 3).map((e) => e.accession_id),
    ["c", "d", "a"],
  );
  assert.deepEqual(mostCarried([wireEntry({ source_count: 1 })], 3), []);
});

test("only one source: items with no other source, newest first", () => {
  const related = wireEntry().lead_link;
  const items = [
    wireEntry({ accession_id: "old", published_at: "2026-11-27T01:00:00Z" }),
    wireEntry({ accession_id: "many", source_count: 4 }),
    wireEntry({ accession_id: "linked", related_links: [related] }),
    wireEntry({ accession_id: "new", published_at: "2026-11-28T09:00:00Z" }),
  ];
  assert.deepEqual(
    singleSource(items, 3).map((e) => e.accession_id),
    ["new", "old"],
  );
});

test("parts of the day are said relative to now, in India time", () => {
  const now = "2026-12-09T06:00:00Z"; // 11:30 IST, Wednesday
  assert.equal(partOfDay("2026-12-09T04:45:00Z", now), "This morning"); // 10:15
  assert.equal(partOfDay("2026-12-08T20:00:00Z", now), "Overnight"); // 01:30 Wed
  assert.equal(partOfDay("2026-12-08T14:00:00Z", now), "Yesterday evening"); // 19:30 Tue
  assert.equal(partOfDay("2026-12-08T04:00:00Z", now), "Yesterday"); // 09:30 Tue
  assert.equal(partOfDay("2026-12-07T04:00:00Z", now), "Monday");
});

test("items group by part of day, newest first", () => {
  const now = "2026-12-09T06:00:00Z";
  const parts = byPartOfDay(
    [
      wireEntry({ accession_id: "a", published_at: "2026-12-08T20:00:00Z" }),
      wireEntry({ accession_id: "b", published_at: "2026-12-09T04:45:00Z" }),
      wireEntry({ accession_id: "c", published_at: "2026-12-08T21:00:00Z" }),
    ],
    now,
  );
  assert.deepEqual(
    parts.map((p) => [p.label, p.entries.map((e) => e.accession_id)]),
    [
      ["This morning", ["b"]],
      ["Overnight", ["c", "a"]],
    ],
  );
});

test("the three-day strip keeps only its window, grows with sources and marks midnights", () => {
  const now = "2026-12-09T04:45:00Z";
  const t = ticks(
    [
      wireEntry({ published_at: "2026-12-09T04:45:00Z", source_count: 10 }),
      wireEntry({ published_at: "2026-12-06T04:45:00Z", source_count: 1 }),
      wireEntry({ published_at: "2026-12-01T00:00:00Z" }),
    ],
    now,
  );
  assert.equal(t.ticks.length, 2);
  assert.deepEqual(
    t.ticks.map((k) => [k.x, k.h]),
    [
      [99.7, 60],
      [0, 15],
    ],
  );
  assert.deepEqual(
    t.days.map((d) => d.label),
    ["Mon", "Tue", "Wed"],
  );
  assert.equal(t.days[0]?.x, 19.1);
  assert.equal(t.start, "Sun");
});
