// Small, hand-made pipeline records for the unit tests. Shapes follow src/data/schema.ts.
import type { EditionFile, NetworkFile, Sounding, StreamEntry, Thread } from "../../src/data/schema.ts";
import type { CollectionInput } from "../../src/data/collection.ts";

export function sounding(over: Partial<Sounding> = {}): Sounding {
  return {
    packet_id: "pkt-ok",
    editorial_status: "READY",
    headline: "A headline",
    claim: "A claim [1].",
    mechanism: "How it works [1].",
    body_markdown: "",
    what_changes_the_story: "",
    origin_context: [],
    contrast_pair: null,
    figures: { left: null, right: null },
    tripwire: {
      condition: "Something happens",
      watching: "A dataset",
      status: "HOLDING",
      status_reason: "Holding · set today",
      locator: "GP·001·01·tw",
    },
    receipts: [
      {
        idx: 1,
        quote: "Their exact words.",
        source_name: "A Writer",
        url: "https://example.org/a",
        has_paywall: false,
        verified: true,
        locator: "GP·001·01·q1",
        provenance_kind: "writer",
      },
    ],
    sources: [
      {
        idx: 1,
        item_id: "item-ok",
        source_name: "A Writer",
        title: "A post",
        url: "https://example.org/a",
        published_at: "2026-11-27T10:00:00Z",
        access_state: "OPEN_FULL_TEXT",
        provenance_kind: "writer",
      },
    ],
    accession_id: "GP·001·01",
    drawer_no: 1,
    catalogue_class: "GP",
    themes: [],
    region_lens: "global",
    running_thread: null,
    audit: { writer_model: "w", critic_model: "c", critic_verdict: "PASS", revised: false },
    ...over,
  };
}

export function edition(over: Partial<EditionFile> = {}, soundings: Sounding[] = [sounding()]): EditionFile {
  return {
    edition_slug: "edition-2026-11-28",
    generated_at: "2026-11-28T16:52:27Z",
    telemetry: {
      feeds_checked: 1,
      items_kept: 1,
      noise_filtered: 0,
      stories_drafted: 1,
      cross_family_challenged: 1,
      quotes_verified: 1,
    },
    soundings,
    unheard: [],
    opening_lines: [],
    thread_updates: [],
    catalogue: {
      drawer_no: 1,
      drawer_code: "001",
      deaccessioned: [
        { accession_id: "AI·001·X1", packet_id: "pkt-gone", headline: "Gone", reason: "Forced" },
      ],
    },
    ...over,
  };
}

export function thread(over: Partial<Thread> = {}): Thread {
  return {
    slug: "a-thread",
    guide_slug: "a-guide",
    question: "Will it?",
    story_so_far: "",
    status: "OPEN",
    started_at: "2026-11-28",
    updated_at: "2026-11-28T16:00:00Z",
    corroborating_count: 0,
    visual: null,
    tripwires: [],
    nodes: [],
    ...over,
  };
}

export const emptyNetwork: NetworkFile = { updated_at: "2026-11-29T00:00:00Z", nodes: [], edges: [] };

export function input(over: Partial<CollectionInput> = {}): CollectionInput {
  return {
    editions: [{ file: edition(), origin: "latest", path: "latest.json" }],
    threads: [thread()],
    network: emptyNetwork,
    guides: { field_guides: [] },
    needsEye: { held_soundings: [{ packet_id: "pkt-held", sources: [{ item_id: "item-held" }] }] },
    stream: {
      edition_slug: "edition-2026-11-28",
      updated_at: "2026-11-29T00:00:00Z",
      entries: [wireEntry()],
    },
    ...over,
  };
}

export function wireEntry(over: Partial<StreamEntry> = {}): StreamEntry {
  const link = {
    item_id: "w1",
    title: "A paper",
    url: "https://example.org/paper",
    pdf_url: "",
    source_name: "NBER Working Papers",
    provenance_kind: "research" as const,
    access_state: "OPEN_FULL_PDF",
    has_paywall: false,
    published_at: "2026-11-28T07:00:00Z",
  };
  return {
    accession_id: "EC·001·S01",
    catalogue_class: "EC",
    themes: [],
    cluster_badge: "SILENT_PRIMARY",
    region_lens: "global",
    delta_line: "Something moved.",
    published_at: "2026-11-28T07:00:00Z",
    source_count: 1,
    lead_link: link,
    related_links: [],
    edition_accession_id: "",
    thread_hook: null,
    ...over,
  };
}
