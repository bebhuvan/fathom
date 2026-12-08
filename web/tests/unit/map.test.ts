import { test } from "node:test";
import assert from "node:assert/strict";
import { buildCollection } from "../../src/data/collection.ts";
import { connectionsMap, RING_SIZE, topicCrossings } from "../../src/data/map.ts";
import { emptyNetwork, input, thread } from "./fixtures.ts";

const threads = [
  thread({ slug: "a", guide_slug: "g1" }),
  thread({ slug: "b", guide_slug: "g1" }),
  thread({ slug: "c", guide_slug: "g2" }),
  thread({ slug: "d", guide_slug: "none" }),
];
const guides = {
  field_guides: [
    { slug: "g1", title: "One", subtitle: "", lens_summary: "", visuals: [] },
    { slug: "g2", title: "Two", subtitle: "", lens_summary: "", visuals: [] },
  ],
};
const edge = {
  thread_a: "a",
  thread_b: "c",
  verb_label: "Policy spillover",
  reason_sentence: "Because.",
  weight: 2,
  last_crossed_at: "2026-11-29",
  receipts: [],
};

test("every question is one dot, grouped by topic, inside the picture", () => {
  const map = connectionsMap(buildCollection(input({ threads, guides })));
  assert.deepEqual(
    map.groups.map((g) => [g.title, g.dots.map((d) => d.question.thread.slug)]),
    [
      ["One", ["a", "b"]],
      ["Two", ["c"]],
      ["Not yet in a topic", ["d"]],
    ],
  );
  assert.equal(map.dots.length, 4);
  for (const d of map.dots) {
    assert.ok(d.x > 0 && d.x < RING_SIZE && d.y > 0 && d.y < RING_SIZE);
  }
});

test("a connection is drawn once, between the right dots", () => {
  const network = { ...emptyNetwork, edges: [{ ...edge, receipts: [receipt("item-ok")] }] };
  const map = connectionsMap(buildCollection(input({ threads, guides, network })));
  assert.equal(map.lines.length, 1);
  const [line] = map.lines;
  assert.equal(line?.a.question.thread.slug, "a");
  assert.equal(line?.b.question.thread.slug, "c");
  assert.equal(line?.weight, 2);
  assert.deepEqual(
    topicCrossings(map).map((c) => [c.a, c.b]),
    [["One", "Two"]],
  );
});

test("no connections means no lines, not invented ones", () => {
  const map = connectionsMap(buildCollection(input({ threads, guides })));
  assert.equal(map.lines.length, 0);
});

const receipt = (item_id: string) => ({
  item_id,
  title: "A report",
  url: "https://example.org/r",
  source_name: "Example",
  published_at: "2026-11-28T00:00:00Z",
  provenance_kind: "research" as const,
});

test("a connection is drawn only with evidence we can show", () => {
  const withEvidence = { ...edge, receipts: [receipt("item-ok"), receipt("item-held")] };
  const onlyHeld = { ...edge, thread_a: "b", thread_b: "d", receipts: [receipt("item-held")] };
  const none = { ...edge, thread_a: "a", thread_b: "d", receipts: [] };
  const c = buildCollection(
    input({ threads, guides, network: { ...emptyNetwork, edges: [withEvidence, onlyHeld, none] } }),
  );
  const map = connectionsMap(c);
  assert.equal(map.lines.length, 1);
  const kept = c.questions.find((q) => q.thread.slug === "a")?.connections;
  assert.deepEqual(
    kept?.map((k) => k.receipts.map((r) => r.item_id)),
    [["item-ok"]],
  );
  assert.ok(c.quarantine.some((n) => n.what === "the whole connection"));
});
