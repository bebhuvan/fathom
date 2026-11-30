import { test } from "node:test";
import assert from "node:assert/strict";
import { buildCollection } from "../../src/data/collection.ts";
import { itemAnchor, searchDocuments, type SearchDoc } from "../../src/data/search.ts";
import { normalise, search, snippet, terms } from "../../public/search.js";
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

test("the index holds published stories, questions and log lines, each pointing at our own pages", () => {
  const docs = searchDocuments(buildCollection(input()));
  assert.deepEqual(docs.map((d) => d.kind).sort(), ["log", "question", "story"]);
  for (const d of docs) assert.match(d.url, /^\/[a-z0-9/#-]*$/, d.url);
  assert.equal(docs.find((d) => d.kind === "log")?.url, "/editions/001/log/#e-ec-001-s01");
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

test("log anchors match the references on the log page", () => {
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

test("snippets centre on the match and mark cuts", () => {
  const long = `${"a ".repeat(200)}needle ${"b ".repeat(200)}`;
  const s = snippet(long, ["needle"]);
  assert.ok(s.includes("needle"));
  assert.ok(s.startsWith("…") && s.endsWith("…"));
  assert.equal(snippet("short", ["x"]), "short");
});
