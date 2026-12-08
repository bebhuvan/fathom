import { test } from "node:test";
import assert from "node:assert/strict";
import { buildCollection } from "../../src/data/collection.ts";
import { connectionsMap, questionChains, RING_SIZE, topicCrossings } from "../../src/data/map.ts";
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

test("chains: linked questions in a row from an end, today's first, the rest alone", () => {
  const five = [...threads, thread({ slug: "e", guide_slug: "g2" })];
  const ok = [receipt("item-ok")];
  const network = {
    ...emptyNetwork,
    edges: [
      { ...edge, thread_a: "a", thread_b: "b", last_crossed_at: "2026-11-20", receipts: ok },
      {
        ...edge,
        thread_a: "b",
        thread_b: "c",
        verb_label: "Shared actor",
        last_crossed_at: "2026-11-21",
        receipts: ok,
      },
      { ...edge, thread_a: "d", thread_b: "e", last_crossed_at: "2026-12-08", receipts: ok },
    ],
  };
  const map = connectionsMap(buildCollection(input({ threads: five, guides, network })));
  const { chains, alone } = questionChains(map, "2026-12-08");
  assert.deepEqual(
    chains.map((c) => [c.isNew, c.stations.map((d) => d.question.thread.slug).sort()]),
    [
      [true, ["d", "e"]],
      [false, ["a", "b", "c"]],
    ],
  );
  assert.equal(chains[1]?.stations[1]?.question.thread.slug, "b");
  assert.deepEqual(
    chains[1]?.links.map((l) => l.verb),
    ["Policy spillover", "Shared actor"],
  );
  assert.deepEqual(alone, []);
});

test("chains: a fork keeps every question and lists the extra connection", () => {
  const ok = [receipt("item-ok")];
  const network = {
    ...emptyNetwork,
    edges: [
      { ...edge, thread_a: "a", thread_b: "b", receipts: ok },
      { ...edge, thread_a: "a", thread_b: "c", receipts: ok },
      { ...edge, thread_a: "a", thread_b: "d", receipts: ok },
    ],
  };
  const map = connectionsMap(buildCollection(input({ threads, guides, network })));
  const { chains, alone } = questionChains(map, "2026-12-08");
  const ends = chains.flatMap((c) => [
    ...c.stations.map((d) => d.question.thread.slug),
    ...c.others.flatMap((l) => [l.a.question.thread.slug, l.b.question.thread.slug]),
  ]);
  assert.deepEqual([...new Set(ends)].sort(), ["a", "b", "c", "d"]);
  assert.deepEqual(alone, []);
  const drawn = chains.reduce((n, c) => n + c.links.length + c.others.length, 0);
  assert.equal(drawn, 3);
});

test("chains: a question with no connection stands alone", () => {
  const map = connectionsMap(buildCollection(input({ threads, guides })));
  const { chains, alone } = questionChains(map, "2026-12-08");
  assert.equal(chains.length, 0);
  assert.deepEqual(
    alone.map((q) => q.thread.slug),
    ["a", "b", "c", "d"],
  );
});

test("chains: a cycle draws every question once and lists the closing connection", () => {
  const ok = [receipt("item-ok")];
  const network = {
    ...emptyNetwork,
    edges: [
      { ...edge, thread_a: "a", thread_b: "b", receipts: ok },
      { ...edge, thread_a: "b", thread_b: "c", receipts: ok },
      { ...edge, thread_a: "a", thread_b: "c", receipts: ok },
    ],
  };
  const map = connectionsMap(buildCollection(input({ threads, guides, network })));
  const { chains } = questionChains(map, "2026-12-08");
  assert.equal(chains.length, 1);
  assert.equal(chains[0]?.stations.length, 3);
  assert.equal(chains[0]?.links.length, 2);
  assert.equal(chains[0]?.others.length, 1);
});

test("chains: runs of one group stay together, even when another group is newer", () => {
  const more = ["e", "f", "g", "h"].map((slug) => thread({ slug, guide_slug: "g2" }));
  const ok = [receipt("item-ok")];
  const network = {
    ...emptyNetwork,
    edges: [
      // A star round a (to b, c, d) and a tail d–e–f with today's link: one group, two runs.
      { ...edge, thread_a: "a", thread_b: "b", last_crossed_at: "2026-11-01", receipts: ok },
      { ...edge, thread_a: "a", thread_b: "c", last_crossed_at: "2026-11-02", receipts: ok },
      { ...edge, thread_a: "a", thread_b: "d", last_crossed_at: "2026-11-03", receipts: ok },
      { ...edge, thread_a: "d", thread_b: "e", last_crossed_at: "2026-12-08", receipts: ok },
      { ...edge, thread_a: "e", thread_b: "f", last_crossed_at: "2026-11-04", receipts: ok },
      // A separate pair, newer than the star's links but not made today.
      { ...edge, thread_a: "g", thread_b: "h", last_crossed_at: "2026-11-30", receipts: ok },
    ],
  };
  const map = connectionsMap(buildCollection(input({ threads: [...threads, ...more], guides, network })));
  const { chains } = questionChains(map, "2026-12-08T05:51:14Z");
  const groupOf = (c: (typeof chains)[number]) =>
    c.stations.some((d) => ["g", "h"].includes(d.question.thread.slug)) ? "pair" : "star";
  assert.ok(chains.length >= 2);
  assert.deepEqual(chains.map(groupOf), [...chains.slice(0, -1).map(() => "star"), "pair"]);
  assert.equal(chains[0]?.isNew, true);
});

test("chains: 'new' compares the connection's day with the edition's UTC day", () => {
  const ok = [receipt("item-ok")];
  const network = {
    ...emptyNetwork,
    edges: [
      { ...edge, thread_a: "a", thread_b: "b", last_crossed_at: "2026-12-08", receipts: ok },
      { ...edge, thread_a: "c", thread_b: "d", last_crossed_at: "2026-12-07", receipts: ok },
    ],
  };
  const map = connectionsMap(buildCollection(input({ threads, guides, network })));
  // 20:00 UTC on 8 Dec is already 9 Dec in India; the pipeline's dates are UTC, so 8 Dec is today.
  const { chains } = questionChains(map, "2026-12-08T20:00:00Z");
  assert.deepEqual(
    chains.map((c) => [c.isNew, c.stations.map((d) => d.question.thread.slug).sort()]),
    [
      [true, ["a", "b"]],
      [false, ["c", "d"]],
    ],
  );
  assert.equal(chains[0]?.fresh.size, 1);
});

test("chains: a link made today that only fits the 'also connected' list still marks the chain new", () => {
  const ok = [receipt("item-ok")];
  const network = {
    ...emptyNetwork,
    edges: [
      { ...edge, thread_a: "a", thread_b: "b", last_crossed_at: "2026-11-05", receipts: ok },
      { ...edge, thread_a: "a", thread_b: "c", last_crossed_at: "2026-11-04", receipts: ok },
      { ...edge, thread_a: "b", thread_b: "c", last_crossed_at: "2026-12-08", receipts: ok },
    ],
  };
  const map = connectionsMap(buildCollection(input({ threads, guides, network })));
  const { chains } = questionChains(map, "2026-12-08");
  const today = [...(chains[0]?.fresh ?? [])];
  assert.equal(chains[0]?.isNew, true);
  assert.equal(today.length, 1);
  assert.ok([...(chains[0]?.links ?? []), ...(chains[0]?.others ?? [])].includes(today[0]!));
});

test("chains: groups with nothing new today come most recent first", () => {
  const ok = [receipt("item-ok")];
  const network = {
    ...emptyNetwork,
    edges: [
      { ...edge, thread_a: "a", thread_b: "b", last_crossed_at: "2026-11-01", receipts: ok },
      { ...edge, thread_a: "c", thread_b: "d", last_crossed_at: "2026-11-20", receipts: ok },
    ],
  };
  const map = connectionsMap(buildCollection(input({ threads, guides, network })));
  const { chains } = questionChains(map, "2026-12-08");
  assert.deepEqual(
    chains.map((c) => c.stations.map((d) => d.question.thread.slug).sort()),
    [
      ["c", "d"],
      ["a", "b"],
    ],
  );
});
