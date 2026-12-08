import { test } from "node:test";
import assert from "node:assert/strict";
import { buildCollection } from "../../src/data/collection.ts";
import { byActivity } from "../../src/data/questions.ts";
import { input, thread } from "./fixtures.ts";

const node = (id: string, event_date: string) => ({
  id,
  event_date,
  transition_type: "OPENED",
  headline: `Entry ${id}`,
  body_note: "",
  prior_view: "",
  revised_view: "",
  source_item_ids: [],
});

test("questions with entries come first, newest entry first; the rest wait, newest opened first", () => {
  const c = buildCollection(
    input({
      threads: [
        thread({ slug: "old-entry", nodes: [node("a", "2026-12-01")] }),
        thread({ slug: "waiting-old", started_at: "2026-11-20" }),
        thread({ slug: "new-entry", nodes: [node("b", "2026-12-08")] }),
        thread({ slug: "waiting-new", started_at: "2026-12-04" }),
      ],
    }),
  );
  const { moved, waiting } = byActivity(c.questions);
  assert.deepEqual(
    moved.map((q) => q.thread.slug),
    ["new-entry", "old-entry"],
  );
  assert.deepEqual(
    waiting.map((q) => q.thread.slug),
    ["waiting-new", "waiting-old"],
  );
});
