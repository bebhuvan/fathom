import { test } from "node:test";
import assert from "node:assert/strict";
import { buildCollection } from "../../src/data/collection.ts";
import { itemAnchor, searchDocuments, type SearchDoc } from "../../src/data/search.ts";
import { highlight, normalise, search, shortDay, terms } from "../../public/search.js";
import { input, thread, wireEntry } from "./fixtures.ts";

const doc = (over: Partial<SearchDoc>): SearchDoc => ({
  kind: "story",
  title: "",
  text: "",
  meta: "",
  url: "/x/",
  date: "2026-11-28",
  subject: null,
  ...over,
});

test("the index holds published stories, questions and log lines, each pointing at a page on this site", () => {
  const docs = searchDocuments(buildCollection(input()));
  assert.deepEqual(docs.map((d) => d.kind).sort(), ["log", "question", "story"]);
  for (const d of docs) assert.match(d.url, /^\/[a-z0-9/#-]*$/, d.url);
  assert.equal(docs.find((d) => d.kind === "log")?.url, "/new/#e-ec-001-s01");
});

test("the index leaves out material from held-back stories", () => {
  const leaky = thread({
    story_so_far: "Summary written from the held story.",
    nodes: [
      {
        id: "n-held",
        event_date: "2026-11-28",
        transition_type: "OPENED",
        headline: "Held",
        body_note: "",
        prior_view: "",
        revised_view: "",
        source_item_ids: ["item-held"],
      },
    ],
  });
  const text = JSON.stringify(searchDocuments(buildCollection(input({ threads: [leaky] }))));
  assert.ok(!text.includes("Summary written from the held story"));
});

test("What's new anchors match the references on the What's new page", () => {
  assert.equal(itemAnchor("r", "001·R1"), "r-001-r1");
  const c = buildCollection(
    input({
      stream: {
        edition_slug: "edition-2026-11-28",
        updated_at: "2026-11-29T00:00:00Z",
        entries: [wireEntry({ accession_id: "SO·001·S12" })],
      },
    }),
  );
  assert.ok(searchDocuments(c).some((d) => d.url.endsWith("#e-so-001-s12")));
});

test("search ignores case and accents", () => {
  assert.equal(normalise("Gödel ÉCONOMY"), "godel economy");
  const docs = [doc({ title: "Gödel and the machines" })];
  assert.equal(search(docs, "godel").length, 1);
  assert.equal(search(docs, "GÖDEL").length, 1);
});

test("every word must match, and title matches rank first", () => {
  const inText = doc({ title: "Rupee", text: "The central bank sold dollars", date: "2026-11-29" });
  const inTitle = doc({ title: "Central bank buys gold", date: "2026-11-01" });
  const neither = doc({ title: "Monsoon" });
  assert.deepEqual(search([inText, inTitle, neither], "central bank"), [inTitle, inText]);
  assert.deepEqual(search([inText, inTitle], "central monsoon"), []);
  assert.deepEqual(search([inText], "   "), []);
});

test("query words keep numbers, currency and percentages", () => {
  assert.deepEqual(terms("₹2,000 crore, 4.5% GDP."), ["₹2", "000", "crore", "4.5%", "gdp"]);
});

test("results keep the whole text and mark the words that matched", () => {
  const long = `${"a ".repeat(200)}Needle ${"b ".repeat(200)}`;
  const pieces = highlight(long, ["needle"]);
  assert.equal(pieces.map((p) => p.text).join(""), long);
  assert.deepEqual(
    pieces.filter((p) => p.hit).map((p) => p.text),
    ["Needle"],
  );
  assert.deepEqual(highlight("short", ["x"]), [{ text: "short", hit: false }]);
});

test("result dates are short and in India time", () => {
  assert.equal(shortDay("2026-12-04"), "4 Dec");
  assert.equal(shortDay("2026-12-03T20:00:00Z"), "4 Dec");
  assert.equal(shortDay("not a date"), "");
});
