import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { editionFile, streamFile, threadsFile } from "../../src/data/schema.ts";
import { buildCollection } from "../../src/data/collection.ts";
import { loadCollection } from "../../src/data/load.ts";
import { edition, input, sounding, wireEntry } from "./fixtures.ts";

test("only http(s) links are accepted from the pipeline", () => {
  const s = sounding();
  const src = s.sources[0];
  assert.ok(src);
  const bad = edition({}, [sounding({ sources: [{ ...src, url: "javascript:alert(1)" }] })]);
  assert.equal(editionFile.safeParse(bad).success, false);
  assert.equal(editionFile.safeParse(edition()).success, true);
});

test("thread slugs must be URL-safe", () => {
  const result = threadsFile.safeParse({
    updated_at: "2026-11-28T00:00:00Z",
    threads: [{ slug: "Bad Slug!" }],
  });
  assert.equal(result.success, false);
});

// Contract check against the pipeline's real output in ../data/site_cache (read from disk, no network).
test("the pipeline's current output loads into a collection", async () => {
  const dir = new URL("../../../data/site_cache/", import.meta.url).pathname;
  const raw = JSON.parse(await readFile(`${dir}latest_edition.json`, "utf8")) as { edition_slug: string };
  const collection = await loadCollection(dir);
  assert.equal(collection.latest.slug, raw.edition_slug);
  assert.ok(collection.stories.length > 0, "the latest edition has stories");
  assert.ok(collection.questions.length > 0, "there are ongoing questions");
  assert.ok((collection.latest.log ?? []).length > 0, "the latest edition has a log");
});

test("stream entries carry edition cross-links and multi-source related links", () => {
  const lead = wireEntry().lead_link;
  const rel = { ...lead, item_id: "w2", source_name: "CNBC", url: "https://example.org/cnbc" };
  const parsed = streamFile.safeParse({
    edition_slug: "edition-2026-12-08",
    updated_at: "2026-12-08T00:00:00Z",
    entries: [
      wireEntry({
        cluster_badge: "CONVERGED",
        source_count: 2,
        related_links: [rel],
        edition_accession_id: "GP·004·01",
      }),
    ],
  });
  assert.equal(parsed.success, true);
  assert.equal(parsed.data.entries[0]?.edition_accession_id, "GP·004·01");
  assert.equal(parsed.data.entries[0]?.related_links.length, 1);
});

test("twice-daily edition slugs (-am / -pm) are accepted", () => {
  assert.equal(editionFile.safeParse(edition({ edition_slug: "edition-2026-12-09-am" })).success, true);
  assert.equal(editionFile.safeParse(edition({ edition_slug: "edition-2026-12-09-pm" })).success, true);
  assert.equal(editionFile.safeParse(edition({ edition_slug: "edition-2026-12-09-noon" })).success, false);
  assert.equal(
    streamFile.safeParse({
      edition_slug: "edition-2026-12-09-pm",
      updated_at: "2026-12-09T12:30:00Z",
      entries: [],
    }).success,
    true,
  );
});

test("stream editor_note validates links and strips links to unknown stories", () => {
  const validNote = [
    [
      { text: "Central banks diverged as " },
      { text: "the ECB cut rates", url: "https://example.org/ecb" },
      { text: "." },
    ],
    [
      { text: "See also " },
      { text: "our story", url: "/stories/gp-001-01/" },
      { text: " and " },
      { text: "an unknown story", url: "/stories/gp-999-99/" },
      { text: "." },
    ],
  ];
  const parsed = streamFile.safeParse({
    edition_slug: "edition-2026-11-28",
    updated_at: "2026-11-29T00:00:00Z",
    editor_note: validNote,
    entries: [wireEntry()],
  });
  assert.equal(parsed.success, true);

  const built = buildCollection(
    input({
      stream: {
        edition_slug: "edition-2026-11-28",
        updated_at: "2026-11-29T00:00:00Z",
        editor_note: validNote,
        entries: [wireEntry()],
      },
    }),
  );
  assert.equal(built.editorNote[0]?.[1]?.url, "https://example.org/ecb");
  assert.equal(built.editorNote[1]?.[1]?.url, "/stories/gp-001-01/");
  assert.equal(built.editorNote[1]?.[3]?.text, "an unknown story");
  assert.equal(built.editorNote[1]?.[3]?.url, undefined);
});
