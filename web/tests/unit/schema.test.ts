import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { editionFile, threadsFile } from "../../src/data/schema.ts";
import { loadCollection } from "../../src/data/load.ts";
import { edition, sounding } from "./fixtures.ts";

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
