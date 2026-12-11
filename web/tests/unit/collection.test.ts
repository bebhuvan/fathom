import { test } from "node:test";
import assert from "node:assert/strict";
import { buildCollection, CollectionError, storyIdFromReference } from "../../src/data/collection.ts";
import { edition, input, sounding, thread, wireEntry } from "./fixtures.ts";

test("references become stable URL segments", () => {
  assert.equal(storyIdFromReference("GP·001·01"), "gp-001-01");
});

test("a valid edition becomes one edition with its story", () => {
  const c = buildCollection(input());
  assert.equal(c.editions.length, 1);
  assert.equal(c.latest.code, "001");
  assert.equal(c.stories[0]?.id, "gp-001-01");
  assert.equal(c.latest.pulled[0]?.headline, "Gone");
});

test("a story that did not pass review stops the build", () => {
  const bad = input({
    editions: [
      { file: edition({}, [sounding({ editorial_status: "NEEDS_EYE" })]), origin: "latest", path: "x" },
    ],
  });
  assert.throws(() => buildCollection(bad), CollectionError);
});

test("an unverified quote stops the build", () => {
  const s = sounding();
  const receipt = s.receipts[0];
  assert.ok(receipt);
  const bad = sounding({ receipts: [{ ...receipt, verified: false }] });
  assert.throws(
    () => buildCollection(input({ editions: [{ file: edition({}, [bad]), origin: "latest", path: "x" }] })),
    /unverified quotes/,
  );
});

test("a figure citing a source without a verified quote stops the build", () => {
  const bad = sounding({
    figures: {
      left: { side: "left", kind: "range", caption: "Test figure", source_idx: 99 },
      right: null,
    },
  });
  assert.throws(
    () => buildCollection(input({ editions: [{ file: edition({}, [bad]), origin: "latest", path: "x" }] })),
    /figure/,
  );
});

test("a figure backed by a verified quote is accepted", () => {
  const good = sounding({
    figures: {
      left: {
        side: "left",
        kind: "range",
        caption: "Verified range",
        source_idx: 1,
        points: [{ label: "2026", value: 3.2 }],
      },
      right: null,
    },
  });
  const c = buildCollection(
    input({ editions: [{ file: edition({}, [good]), origin: "latest", path: "x" }] }),
  );
  assert.equal(c.stories[0]?.sounding.figures?.left?.caption, "Verified range");
});

test("a reference that does not match its subject or edition stops the build", () => {
  const bad = sounding({ accession_id: "EC·001·01" });
  assert.throws(() =>
    buildCollection(input({ editions: [{ file: edition({}, [bad]), origin: "latest", path: "x" }] })),
  );
});

test("the same reference in two editions stops the build", () => {
  const second = edition(
    {
      edition_slug: "edition-2026-11-29",
      catalogue: { drawer_no: 2, drawer_code: "002", deaccessioned: [] },
    },
    [sounding({ drawer_no: 2, accession_id: "GP·002·01" })],
  );
  const dup = edition({
    edition_slug: "edition-2026-11-30",
    catalogue: { drawer_no: 2, drawer_code: "002", deaccessioned: [] },
  });
  assert.throws(() =>
    buildCollection(
      input({
        editions: [
          { file: edition(), origin: "latest", path: "a" },
          { file: second, origin: "archive", path: "b" },
          { file: dup, origin: "archive", path: "c" },
        ],
      }),
    ),
  );
});

test("a link to a question that does not exist stops the build", () => {
  const bad = sounding({ running_thread: { slug: "nowhere" } });
  assert.throws(
    () => buildCollection(input({ editions: [{ file: edition({}, [bad]), origin: "latest", path: "x" }] })),
    /unknown question/,
  );
});

test("the latest file wins over an archived copy of the same edition", () => {
  const old = edition({}, [sounding({ headline: "Old wording" })]);
  const c = buildCollection(
    input({
      editions: [
        { file: old, origin: "archive", path: "old" },
        { file: edition(), origin: "latest", path: "new" },
      ],
    }),
  );
  assert.equal(c.stories.length, 1);
  assert.equal(c.stories[0]?.sounding.headline, "A headline");
});

test("editions are newest first", () => {
  const second = edition(
    {
      edition_slug: "edition-2026-11-29",
      catalogue: { drawer_no: 2, drawer_code: "002", deaccessioned: [] },
    },
    [sounding({ drawer_no: 2, accession_id: "GP·002·01" })],
  );
  const c = buildCollection(
    input({
      editions: [
        { file: edition(), origin: "archive", path: "a" },
        { file: second, origin: "latest", path: "b" },
      ],
    }),
  );
  assert.deepEqual(
    c.editions.map((e) => e.code),
    ["002", "001"],
  );
  assert.equal(c.latest.code, "002");
});

// The bug this guards against was found in the real data on 29 Nov 2026: a thread carried a node,
// a tripwire and a "story so far" written from a story the pipeline itself had held back.
test("material from held-back or pulled stories is left out of ongoing questions", () => {
  const leaky = thread({
    story_so_far: "Written from the held story.",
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
      {
        id: "n-ok",
        event_date: "2026-11-28",
        transition_type: "TWIST",
        headline: "Fine",
        body_note: "",
        prior_view: "",
        revised_view: "",
        source_item_ids: ["item-ok"],
      },
    ],
    tripwires: [
      {
        id: "t-gone",
        packet_id: "pkt-gone",
        claim_headline: "Gone",
        condition: "x",
        watching: "y",
        status: "HOLDING",
        status_reason: "",
        last_checked_at: "2026-11-28T00:00:00Z",
      },
    ],
  });
  const c = buildCollection(input({ threads: [leaky] }));
  const t = c.questions[0]?.thread;
  assert.deepEqual(
    t?.nodes.map((n) => n.id),
    ["n-ok"],
  );
  assert.equal(t?.tripwires.length, 0);
  assert.equal(t?.story_so_far, "");
  assert.equal(c.quarantine.length, 3);
});

test("connections to unknown questions stop the build", () => {
  assert.throws(() =>
    buildCollection(
      input({
        network: {
          updated_at: "2026-11-29T00:00:00Z",
          nodes: [],
          edges: [
            {
              thread_a: "a-thread",
              thread_b: "missing",
              verb_label: "v",
              reason_sentence: "r",
              weight: 1,
              last_crossed_at: "2026-11-29",
              receipts: [],
            },
          ],
        },
      }),
    ),
  );
});

test("the log is attached to its own edition", () => {
  const c = buildCollection(input());
  assert.equal(c.latest.log?.length, 1);
});

test("a log for an unknown edition stops the build", () => {
  assert.throws(
    () =>
      buildCollection(
        input({
          stream: { edition_slug: "edition-2026-12-01", updated_at: "2026-12-01T00:00:00Z", entries: [] },
        }),
      ),
    /not a known edition/,
  );
});

test("a log entry from another edition, or pointing to an unknown question, stops the build", () => {
  const stream = (entry: ReturnType<typeof wireEntry>) => ({
    edition_slug: "edition-2026-11-28",
    updated_at: "2026-11-29T00:00:00Z",
    entries: [entry],
  });
  assert.throws(() => buildCollection(input({ stream: stream(wireEntry({ accession_id: "EC·002·S01" })) })));
  assert.throws(() =>
    buildCollection(input({ stream: stream(wireEntry({ thread_hook: { slug: "nowhere" } })) })),
  );
});

// Found in the real data on 29 Nov 2026: a source title decoded twice ("Seekersâ€™").
test("garbled text is reported, not hidden or changed", () => {
  const c = buildCollection(
    input({
      stream: {
        edition_slug: "edition-2026-11-28",
        updated_at: "2026-11-29T00:00:00Z",
        entries: [
          wireEntry({
            lead_link: { ...wireEntry().lead_link, title: "Job Seekers\u00e2\u20ac\u2122 Beliefs" },
          }),
        ],
      },
    }),
  );
  assert.equal(c.warnings.length, 1);
  assert.match(c.warnings[0] ?? "", /EC·001·S01 source title/);
  assert.equal(c.latest.log?.[0]?.lead_link.title, "Job Seekers\u00e2\u20ac\u2122 Beliefs");
});

test("a story published again in a later issue is marked as a repeat of the first", () => {
  const first = edition({}, [sounding()]);
  const again = edition(
    {
      edition_slug: "edition-2026-11-29",
      generated_at: "2026-11-29T16:00:00Z",
      catalogue: { drawer_no: 2, drawer_code: "002", deaccessioned: [] },
    },
    [sounding({ accession_id: "GP·002·01", drawer_no: 2 })],
  );
  const c = buildCollection(
    input({
      editions: [
        { file: first, origin: "archive", path: "a" },
        { file: again, origin: "latest", path: "b" },
      ],
      stream: { edition_slug: "edition-2026-11-29", updated_at: "2026-11-29T00:00:00Z", entries: [] },
    }),
  );
  const byId = new Map(c.stories.map((s) => [s.id, s]));
  assert.equal(byId.get("gp-001-01")?.repeatOf, null);
  assert.equal(byId.get("gp-002-01")?.repeatOf?.id, "gp-001-01");
  assert.ok(c.warnings.some((w) => w.includes("GP·002·01 repeats GP·001·01")));
});

test("distinct stories that share a headline still get unique page titles", () => {
  const first = edition({}, [sounding({ headline: "The Proof No One Can Read", claim: "First claim." })]);
  const second = edition(
    {
      edition_slug: "edition-2026-11-29",
      generated_at: "2026-11-29T16:00:00Z",
      catalogue: { drawer_no: 2, drawer_code: "002", deaccessioned: [] },
    },
    [
      sounding({
        accession_id: "GP·002·01",
        drawer_no: 2,
        headline: "The Proof No One Can Read",
        claim: "Second, different claim.",
      }),
      sounding({
        accession_id: "GP·002·02",
        drawer_no: 2,
        headline: "The Proof No One Can Read",
        claim: "Third claim in the same issue.",
      }),
    ],
  );
  const c = buildCollection(
    input({
      editions: [
        { file: first, origin: "archive", path: "a" },
        { file: second, origin: "latest", path: "b" },
      ],
      stream: { edition_slug: "edition-2026-11-29", updated_at: "2026-11-29T00:00:00Z", entries: [] },
    }),
  );
  const byId = new Map(c.stories.map((s) => [s.id, s]));
  assert.equal(byId.get("gp-001-01")?.repeatOf, null);
  assert.equal(byId.get("gp-002-01")?.repeatOf, null);
  assert.equal(byId.get("gp-002-02")?.repeatOf, null);
  assert.equal(byId.get("gp-001-01")?.pageTitle, "The Proof No One Can Read");
  assert.equal(byId.get("gp-002-01")?.pageTitle, "The Proof No One Can Read (No. 002)");
  assert.equal(byId.get("gp-002-02")?.pageTitle, "The Proof No One Can Read (GP·002·02)");
});
