import { test } from "node:test";
import assert from "node:assert/strict";
import { buildCollection, CollectionError, objectIdFromAccession } from "../../src/data/collection.ts";
import { edition, input, sounding, thread, wireEntry } from "./fixtures.ts";

test("accession numbers become stable URL segments", () => {
  assert.equal(objectIdFromAccession("GP·001·01"), "gp-001-01");
});

test("a valid edition becomes one drawer with its object", () => {
  const c = buildCollection(input());
  assert.equal(c.drawers.length, 1);
  assert.equal(c.latest.code, "001");
  assert.equal(c.objects[0]?.id, "gp-001-01");
  assert.equal(c.latest.withdrawn[0]?.headline, "Gone");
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

test("a figure stops the build until there is an honest figure renderer", () => {
  const bad = sounding({ figures: { left: { values: [1, 2] }, right: null } });
  assert.throws(
    () => buildCollection(input({ editions: [{ file: edition({}, [bad]), origin: "latest", path: "x" }] })),
    /figure/,
  );
});

test("an accession that does not match its class or drawer stops the build", () => {
  const bad = sounding({ accession_id: "EC·001·01" });
  assert.throws(() =>
    buildCollection(input({ editions: [{ file: edition({}, [bad]), origin: "latest", path: "x" }] })),
  );
});

test("the same accession in two drawers stops the build", () => {
  const second = edition(
    {
      edition_slug: "edition-2026-11-29",
      catalogue: { drawer_no: 2, drawer_code: "002", classes: {}, deaccessioned: [] },
    },
    [sounding({ drawer_no: 2, accession_id: "GP·002·01" })],
  );
  const dup = edition({
    edition_slug: "edition-2026-11-30",
    catalogue: { drawer_no: 2, drawer_code: "002", classes: {}, deaccessioned: [] },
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

test("a link to a thread that does not exist stops the build", () => {
  const bad = sounding({ running_thread: { slug: "nowhere" } });
  assert.throws(
    () => buildCollection(input({ editions: [{ file: edition({}, [bad]), origin: "latest", path: "x" }] })),
    /unknown thread/,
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
  assert.equal(c.objects.length, 1);
  assert.equal(c.objects[0]?.sounding.headline, "A headline");
});

test("drawers are newest first", () => {
  const second = edition(
    {
      edition_slug: "edition-2026-11-29",
      catalogue: { drawer_no: 2, drawer_code: "002", classes: {}, deaccessioned: [] },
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
    c.drawers.map((d) => d.code),
    ["002", "001"],
  );
  assert.equal(c.latest.code, "002");
});

// The bug this guards against was found in the real data on 29 Nov 2026: a thread carried a node,
// a tripwire and a "story so far" written from a story the pipeline itself had held back.
test("material from held-back or withdrawn stories is left out of threads", () => {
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
  const t = c.threads[0]?.thread;
  assert.deepEqual(
    t?.nodes.map((n) => n.id),
    ["n-ok"],
  );
  assert.equal(t?.tripwires.length, 0);
  assert.equal(t?.story_so_far, "");
  assert.equal(c.quarantine.length, 3);
});

test("connections to unknown threads stop the build", () => {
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

test("the wire is attached to its own drawer", () => {
  const c = buildCollection(input());
  assert.equal(c.latest.wire?.length, 1);
});

test("a wire for an unknown edition stops the build", () => {
  assert.throws(
    () =>
      buildCollection(
        input({ stream: { edition_slug: "edition-2026-12-01", updated_at: "2026-12-01T00:00:00Z", entries: [] } }),
      ),
    /not a known edition/,
  );
});

test("a wire entry from another drawer, or pointing to an unknown thread, stops the build", () => {
  const stream = (entry: ReturnType<typeof wireEntry>) => ({
    edition_slug: "edition-2026-11-28",
    updated_at: "2026-11-29T00:00:00Z",
    entries: [entry],
  });
  assert.throws(() => buildCollection(input({ stream: stream(wireEntry({ accession_id: "EC·002·S01" })) })));
  assert.throws(() => buildCollection(input({ stream: stream(wireEntry({ thread_hook: { slug: "nowhere" } })) })));
});
