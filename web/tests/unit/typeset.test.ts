import { test } from "node:test";
import assert from "node:assert/strict";
import { curlyQuotes, typesetStrings } from "../../src/data/typeset.ts";

test("apostrophes and quotation marks are set curly", () => {
  assert.equal(curlyQuotes("China's 'gene' \"deaths\""), "China’s ‘gene’ “deaths”");
  assert.equal(curlyQuotes("the '76 summer"), "the ‘76 summer");
  assert.equal(curlyQuotes("no quotes here"), "no quotes here");
});

test("addresses and identifiers are left exactly as they came", () => {
  const data = {
    headline: "It's here",
    url: "https://example.org/it's",
    lead_link: { source_url: "https://x.org/'a'", title: 'A "b"' },
    thread_slug: "a-b",
    source_item_ids: ["it's"],
    provenance_kind: "writer",
  };
  assert.deepEqual(typesetStrings(data), {
    headline: "It’s here",
    url: "https://example.org/it's",
    lead_link: { source_url: "https://x.org/'a'", title: "A “b”" },
    thread_slug: "a-b",
    source_item_ids: ["it's"],
    provenance_kind: "writer",
  });
});
