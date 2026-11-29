import { test } from "node:test";
import assert from "node:assert/strict";
import {
  formatDay,
  reasonAfterState,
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

test("a status reason does not repeat the state beside it", () => {
  assert.equal(reasonAfterState("Holding · set today", "Holding"), "set today");
  assert.equal(reasonAfterState("re-checked 3 Dec", "Holding"), "re-checked 3 Dec");
});

test("feed text is XML-escaped", () => {
  assert.equal(escapeXml(`a<b>&"c'`), "a&lt;b&gt;&amp;&quot;c&apos;");
});
