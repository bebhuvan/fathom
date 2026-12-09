import { test } from "node:test";
import assert from "node:assert/strict";
import { placeQuotes, isAcknowledgement } from "../../src/data/quotes.ts";

const q = (idx: number) => ({ idx });

test("the pull quote follows the paragraph that first cites it; others sit beside theirs", () => {
  const paras = ["First, citing nothing.", "Second [2].", "Third [1][3]."];
  const placed = placeQuotes(paras, [q(1), q(2), q(3), q(4)]);
  assert.equal(placed.pull?.idx, 1);
  assert.equal(placed.pullAfter, 2);
  assert.deepEqual(
    placed.beside.map((b) => b.map((x) => x.idx)),
    [[], [2], [3]],
  );
  assert.deepEqual(
    placed.loose.map((x) => x.idx),
    [4],
  );
});

test("an uncited pull quote follows the first paragraph", () => {
  assert.equal(placeQuotes(["One.", "Two."], [q(5)]).pullAfter, 0);
});

test("a story with no paragraphs besides its claim still shows its pull quote, after the head", () => {
  const placed = placeQuotes([], [q(1), q(2)]);
  assert.equal(placed.pull?.idx, 1);
  assert.equal(placed.pullAfter, -1);
  assert.deepEqual(
    placed.loose.map((x) => x.idx),
    [2],
  );
});

test("no quotes, nothing placed", () => {
  const placed = placeQuotes(["One."], []);
  assert.equal(placed.pull, undefined);
  assert.deepEqual(placed.loose, []);
});

test("a thank-you note is not taken for a writer's opening line", () => {
  assert.equal(isAcknowledgement("Many thanks to Max Farrens for pairing with me."), true);
  assert.equal(isAcknowledgement("“Thanks to everyone who read drafts.”"), true);
  assert.equal(isAcknowledgement("I’m grateful to my editors."), true);
  assert.equal(isAcknowledgement("In the middle of Norway’s Hardangerfjord, I steady myself."), false);
  assert.equal(isAcknowledgement("Thankfully, the grid held."), false);
});
