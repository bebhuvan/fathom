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

test("writers whose names do not look like names are still credited", () => {
  assert.equal(sourceParts("Latent Space (swyx)").byline, "swyx");
  assert.equal(sourceParts("AI Snake Oil (Narayanan & Kapoor)").byline, "Narayanan & Kapoor");
  assert.equal(sourceParts("Phillips's Newsletter (Phillips O'Brien)").byline, "Phillips O’Brien");
});

test("a bracketed desk or beat is dropped, not shown as a writer", () => {
  assert.deepEqual(sourceParts("Carbon Brief (Global Energy, Grid & Climate Data)"), {
    name: "Carbon Brief",
    byline: "",
  });
  assert.deepEqual(sourceParts("Noema Magazine (Science Desk)"), { name: "Noema Magazine", byline: "" });
  assert.deepEqual(sourceParts("AER: Insights (American Economic Association)"), {
    name: "AER: Insights",
    byline: "",
  });
  assert.deepEqual(sourceParts("Verfassungsblog (Constitutional Matters)"), {
    name: "Verfassungsblog",
    byline: "",
  });
});

test("a name with no bracket is kept whole", () => {
  assert.deepEqual(sourceParts("Wired"), { name: "Wired", byline: "" });
  assert.deepEqual(sourceParts("  STAT  "), { name: "STAT", byline: "" });
});
