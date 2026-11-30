// What search can find: everything the site publishes, and nothing it doesn't. Built once at
// build time into /search-index.json, which public/search.js reads in the browser.
//
// The pipeline also writes its own search_index.json (600 raw feed items). The site does not use
// it: those items were never reviewed for publishing, and their excerpts are other people's words
// beyond what we quote (DECISIONS.md #20).
import { storyIdFromReference, type Collection } from "./collection.ts";
import type { ClassCode } from "./schema.ts";
import { editionName, logKinds, stripCitations } from "../components/vocabulary.ts";

export type SearchKind = "story" | "question" | "log" | "research" | "longread";

export interface SearchDoc {
  kind: SearchKind;
  title: string;
  /** Text matched by search, shown as the snippet. Plain text, never HTML. */
  text: string;
  /** Who said it or where it came from, shown small. */
  meta: string;
  /** A page on this site. */
  url: string;
  /** ISO date, newest first among equal matches. */
  date: string;
  subject: ClassCode | null;
}

/** Anchor on an edition or log page for an item with this reference: 001·R1 → r-001-r1. */
export function itemAnchor(prefix: string, reference: string): string {
  return `${prefix}-${storyIdFromReference(reference)}`;
}

export function searchDocuments(collection: Collection): SearchDoc[] {
  const docs: SearchDoc[] = [];
  for (const story of collection.stories) {
    const s = story.sounding;
    docs.push({
      kind: "story",
      title: s.headline,
      text: [stripCitations(s.claim), stripCitations(s.mechanism)].filter(Boolean).join(" "),
      meta: [editionName(story.edition.number), ...new Set(s.sources.map((src) => src.source_name))].join(
        " · ",
      ),
      url: `/stories/${story.id}/`,
      date: story.edition.date,
      subject: s.catalogue_class,
    });
  }
  for (const q of collection.questions) {
    docs.push({
      kind: "question",
      title: q.thread.question,
      text: q.thread.story_so_far,
      meta: q.topic?.title ?? "",
      url: `/questions/${q.thread.slug}/`,
      date: q.thread.updated_at,
      subject: q.subject,
    });
  }
  for (const edition of collection.editions) {
    for (const r of edition.research) {
      docs.push({
        kind: "research",
        title: r.title,
        text: r.finding,
        meta: `${r.source_name} · ${editionName(edition.number)}`,
        url: `/editions/${edition.code}/#${itemAnchor("r", r.accession_id)}`,
        date: r.published_at,
        subject: r.catalogue_class,
      });
    }
    for (const l of edition.longReads) {
      docs.push({
        kind: "longread",
        title: l.title,
        text: l.opening_line,
        meta: `${l.source_name} · ${editionName(edition.number)}`,
        url: `/editions/${edition.code}/#${itemAnchor("l", l.accession_id)}`,
        date: l.published_at,
        subject: l.catalogue_class,
      });
    }
    for (const e of edition.log ?? []) {
      docs.push({
        kind: "log",
        title: e.delta_line,
        text: e.lead_link.title,
        meta: `${e.lead_link.source_name} · ${logKinds[e.cluster_badge]}`,
        url: `/editions/${edition.code}/log/#${itemAnchor("e", e.accession_id)}`,
        date: e.published_at,
        subject: e.catalogue_class,
      });
    }
  }
  return docs;
}
