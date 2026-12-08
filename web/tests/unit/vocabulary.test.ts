import { test } from "node:test";
import assert from "node:assert/strict";
import {
  formatDay,
  afterWrongIf,
  carriedWords,
  citedIn,
  closingLine,
  roman,
  glueCitations,
  issueName,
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

test('a test reads on after "We are wrong if", keeping names capitalised', () => {
  assert.equal(afterWrongIf("The rupee falls below 90."), "the rupee falls below 90");
  assert.equal(afterWrongIf("Commerce Ministry data show a rise"), "Commerce Ministry data show a rise");
  assert.equal(afterWrongIf("Singapore cuts rates"), "Singapore cuts rates");
});

test("issues are named by number", () => {
  assert.equal(issueName(3), "No. 003");
  assert.equal(issueName(12), "No. 012");
});

test("references are written with hyphens for readers", () => {
  assert.equal(readableReference("GP·001·01"), "GP-001-01");
});

test("feed text is XML-escaped", () => {
  assert.equal(escapeXml(`a<b>&"c'`), "a&lt;b&gt;&amp;&quot;c&apos;");
});

test("citation marks stay on the line with the word before them and the stop after", () => {
  assert.deepEqual(glueCitations("Cold snaps [1][2]. Then more [3]"), [
    { text: "Cold " },
    { word: "snaps", refs: [1, 2], after: "." },
    { text: " Then " },
    { word: "more", refs: [3], after: "" },
  ]);
  assert.deepEqual(glueCitations("No marks here."), [{ text: "No marks here." }]);
});

test("roman numerals for story numbers", () => {
  assert.deepEqual([1, 4, 7, 9, 12, 40].map(roman), ["i", "iv", "vii", "ix", "xii", "xl"]);
});

test("the closing line names the issue and its day", () => {
  assert.equal(
    closingLine("No. 004", "Tuesday 8 December 2026"),
    "That’s all for No. 004, Tuesday 8 December 2026.",
  );
});

test("which sources a paragraph cites, in order, once each", () => {
  assert.deepEqual(citedIn("Prices rose [2] and then fell [1][2]."), [2, 1]);
  assert.deepEqual(citedIn("No marks here."), []);
});

test("a carried count of 12 says 12 or more, because the pipeline stops counting there", () => {
  assert.equal(carriedWords.carriedCount(2), "2");
  assert.equal(carriedWords.carriedCount(11), "11");
  assert.equal(carriedWords.carriedCount(12), "12+");
});

test("after the lead source, two sources read 'and one other', more read 'and others'", () => {
  assert.equal(carriedWords.others(2), "and one other");
  assert.equal(carriedWords.others(3), "and others");
});
