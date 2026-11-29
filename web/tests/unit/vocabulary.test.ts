import { test } from "node:test";
import assert from "node:assert/strict";
import {
  formatDay,
  coverage,
  readableReference,
  testNote,
  splitCitations,
  stripCitations,
} from "../../src/components/vocabulary.ts";
import { escapeXml } from "../../src/data/feeds.ts";

test("citation marks split into text and reference parts", () => {
  assert.deepEqual(splitCitations("A [1] and B [2]."), [
    { text: "A " },
    { ref: 1 },
    { text: " and B " },
    { ref: 2 },
    { text: "." },
  ]);
});

test("citation marks are removed cleanly for descriptions", () => {
  assert.equal(stripCitations("Raises it by 16.9 pp [1][2]."), "Raises it by 16.9 pp.");
});

test("a bare date is that day in India, not the day before", () => {
  assert.equal(formatDay("2026-11-28"), "28 Nov 2026");
  // 20:00 UTC on 28 Nov is already 29 Nov in India.
  assert.equal(formatDay("2026-11-28T20:00:00Z"), "29 Nov 2026");
});

test("a test's note drops the pipeline's own state word", () => {
  assert.equal(testNote("Holding · set today"), "Set today");
  assert.equal(testNote("re-checked 3 Dec"), "Re-checked 3 Dec");
});

test("coverage is said in words, by band", () => {
  assert.equal(coverage(0.2), "Barely covered elsewhere");
  assert.equal(coverage(0.4), "Some coverage elsewhere");
  assert.equal(coverage(0.8), "Widely covered");
});

test("references are written with hyphens for readers", () => {
  assert.equal(readableReference("GP·001·01"), "GP-001-01");
});

test("feed text is XML-escaped", () => {
  assert.equal(escapeXml(`a<b>&"c'`), "a&lt;b&gt;&amp;&quot;c&apos;");
});
