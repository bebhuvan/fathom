import { test } from "node:test";
import assert from "node:assert/strict";
import { sourceParts } from "../../src/data/sources.ts";

test("a bracketed person's name becomes the byline", () => {
  assert.deepEqual(sourceParts("Schneier on Security (Bruce Schneier)"), {
    name: "Schneier on Security",
    byline: "Bruce Schneier",
  });
  assert.deepEqual(sourceParts("The Leap Blog (Ajay Shah & Susan Thomas)"), {
    name: "The Leap Blog",
    byline: "Ajay Shah & Susan Thomas",
  });
});

test("a bracketed desk or beat is dropped, not shown as a writer", () => {
  assert.deepEqual(sourceParts("Carbon Brief (Global Energy, Grid & Climate Data)"), {
    name: "Carbon Brief",
    byline: "",
  });
  assert.deepEqual(sourceParts("Noema Magazine (Science Desk)"), { name: "Noema Magazine", byline: "" });
});

test("a name with no bracket is kept whole", () => {
  assert.deepEqual(sourceParts("Wired"), { name: "Wired", byline: "" });
  assert.deepEqual(sourceParts("  STAT  "), { name: "STAT", byline: "" });
});
