// Turns the validated pipeline files into what the pages show: editions, stories, ongoing
// questions and their connections. Pure: values in, values out, no file access.
//
// Words: schema.ts keeps the pipeline's own field names (sounding, thread, tripwire, drawer,
// unheard, opening_lines) because they describe its files. From here on the site uses the words
// readers see (docs/plain-language.md): edition, story, ongoing question, test, overlooked research,
// long read, pulled, today's log.
//
// Two kinds of bad data are handled differently:
// - Breaks a promise we make to readers (an unverified quote, a story that was not passed as READY,
//   a figure we cannot draw honestly, a link to a question that does not exist): stop the build.
// - Material from a story the pipeline itself held back or pulled, which leaked into an ongoing
//   question: leave it out and record it in `quarantine`, which the build prints.
import type {
  ClassCode,
  DeskNote,
  EditionFile,
  FieldGuidesFile,
  GuideVisual,
  NeedsEyeFile,
  NetworkFile,
  NotesFile,
  OpeningLine,
  Sounding,
  StreamEntry,
  StreamFile,
  Thread,
  ThreadNode,
  Unheard,
} from "./schema.ts";

export interface EditionInput {
  file: EditionFile;
  /** `latest` is data/site_cache/latest_edition.json; it wins over an archived copy of the same edition. */
  origin: "latest" | "archive";
  path: string;
}

export interface CollectionInput {
  editions: EditionInput[];
  threads: Thread[];
  network: NetworkFile;
  guides: FieldGuidesFile;
  needsEye: NeedsEyeFile;
  /** Today's log for one edition (the pipeline keeps only the latest edition's). */
  stream: StreamFile;
  /** Running archive of dated Desk Notes written after full editions. */
  notes?: NotesFile;
}

export interface EditionRef {
  /** 1, 2, 3 … */
  number: number;
  /** Three digits, as in addresses: 001. */
  code: string;
  slug: string;
  /** When the pipeline generated the edition (ISO). */
  date: string;
}

export interface Story {
  /** URL segment, from the permanent reference: GP·001·01 → gp-001-01. */
  id: string;
  sounding: Sounding;
  edition: EditionRef;
  questionSlug: string | null;
  /**
   * When the pipeline published the same story again in a later issue (same headline and claim),
   * the earliest copy. The repeat keeps its page, so links to it work, but points search engines at
   * the first one and stays out of the sitemap and feed.
   */
  repeatOf: Story | null;
  /**
   * Browser/SEO page title for this story. Normally its headline; if an earlier distinct story
   * already used the same headline, qualified with the issue number (or reference) so every
   * indexable page keeps a unique title.
   */
  pageTitle: string;
}

export interface Pulled {
  reference: string;
  headline: string;
  reason: string;
}

/** An ongoing question that moved in an edition, with the timeline entry that moved it. */
export interface Moved {
  question: Question;
  /** The entry, when it is still on the question's timeline. */
  entry: ThreadNode | null;
  headline: string;
}

export interface Edition extends EditionRef {
  stories: Story[];
  /** Questions that moved in this edition; empty for editions the pipeline wrote before it tracked this. */
  moved: Moved[];
  research: Unheard[];
  longReads: OpeningLine[];
  pulled: Pulled[];
  counts: EditionFile["telemetry"];
  /** Everything that came in for this edition, one line each; null when the pipeline no longer has it. */
  log: StreamEntry[] | null;
}

export interface Connection {
  otherSlug: string;
  verb: string;
  reason: string;
  weight: number;
  lastCrossed: string;
  receipts: NetworkFile["edges"][number]["receipts"];
}

export interface Topic {
  slug: string;
  title: string;
  subtitle: string;
  /** What we watch in this topic, in one paragraph. */
  lens: string;
  visuals: GuideVisual[];
}

export interface Question {
  thread: Thread;
  subject: ClassCode | null;
  topic: Topic | null;
  stories: Story[];
  connections: Connection[];
}

export interface QuarantineNote {
  where: string;
  what: string;
  why: string;
}

export interface Collection {
  /** Problems worth fixing in the pipeline that do not stop publishing (printed by the build). */
  warnings: string[];
  /** Newest first. */
  editions: Edition[];
  latest: Edition;
  /** When the pipeline last wrote the latest edition's log (ISO). */
  logUpdated: string;
  /** Link-grounded Editor's Note at the top of What's new (two concise paragraphs). */
  editorNote: NonNullable<StreamFile["editor_note"]>;
  /** Running archive of dated Desk Notes, newest first. */
  notes: DeskNote[];
  stories: Story[];
  questions: Question[];
  topics: Topic[];
  quarantine: QuarantineNote[];
}

/** Text that was decoded twice (UTF-8 read as Latin-1) shows up as â€™ or Ã©. */
const GARBLED = /â€|Ã[\u0080-\u00bf]|Â[\u00a0-\u00bf]/;

export function findGarbledText(stream: StreamFile, editions: EditionFile[]): string[] {
  const found: string[] = [];
  const check = (where: string, text: string) => {
    if (GARBLED.test(text)) found.push(`garbled characters in ${where}: "${text.slice(0, 80)}"`);
  };
  for (const para of stream.editor_note ?? []) {
    for (const seg of para) check("editor note", seg.text);
  }
  for (const e of stream.entries) {
    check(`log ${e.accession_id} line`, e.delta_line);
    check(`log ${e.accession_id} source title`, e.lead_link.title);
    for (const r of e.related_links) check(`log ${e.accession_id} source title`, r.title);
  }
  for (const file of editions) {
    for (const s of file.soundings) {
      for (const [field, text] of [
        ["headline", s.headline],
        ["claim", s.claim],
        ["mechanism", s.mechanism],
        ...s.receipts.map((r) => ["quote", r.quote] as const),
        ...s.sources.map((src) => ["source title", src.title] as const),
      ] as const) {
        check(`story ${s.accession_id} ${field}`, text);
      }
    }
  }
  return found;
}

export class CollectionError extends Error {
  override name = "CollectionError";
}

/** The permanent reference GP·001·01 becomes the address segment gp-001-01. */
export function storyIdFromReference(reference: string): string {
  return reference.toLowerCase().replaceAll("·", "-");
}

function pickEditions(inputs: EditionInput[]): EditionInput[] {
  const bySlug = new Map<string, EditionInput>();
  for (const input of inputs) {
    const slug = input.file.edition_slug;
    const existing = bySlug.get(slug);
    if (existing === undefined || (existing.origin === "archive" && input.origin === "latest")) {
      bySlug.set(slug, input);
    } else if (existing.origin === input.origin) {
      throw new CollectionError(`Edition ${slug} appears twice: ${existing.path} and ${input.path}`);
    }
  }
  return [...bySlug.values()];
}

function checkStory(sounding: Sounding, edition: EditionFile, path: string): void {
  const where = `${path}: ${sounding.accession_id}`;
  if (sounding.editorial_status !== "READY") {
    throw new CollectionError(
      `${where} is ${sounding.editorial_status}; only READY stories may be published`,
    );
  }
  const unverified = sounding.receipts.filter((receipt) => !receipt.verified);
  if (unverified.length > 0) {
    throw new CollectionError(
      `${where} has unverified quotes: ${unverified.map((r) => r.locator).join(", ")}`,
    );
  }
  const figures = sounding.figures;
  if (figures !== null) {
    const receiptIdxs = new Set(sounding.receipts.map((r) => r.idx));
    for (const fig of [figures.left, figures.right]) {
      if (fig !== null && !receiptIdxs.has(fig.source_idx)) {
        throw new CollectionError(
          `${where} carries a figure citing source [${fig.source_idx}], which has no verified quote.`,
        );
      }
    }
  }
  const [subject, editionCode] = sounding.accession_id.split("·");
  if (subject !== sounding.catalogue_class || editionCode !== edition.catalogue.drawer_code) {
    throw new CollectionError(
      `${where} does not match its subject ${sounding.catalogue_class} and edition ${edition.catalogue.drawer_code}`,
    );
  }
  if (sounding.drawer_no !== edition.catalogue.drawer_no) {
    throw new CollectionError(
      `${where} says edition ${sounding.drawer_no}, but it is in edition ${edition.catalogue.drawer_no}`,
    );
  }
}

function heldMaterial(editions: EditionInput[], needsEye: NeedsEyeFile) {
  const packetIds = new Set<string>();
  const itemIds = new Set<string>();
  for (const held of needsEye.held_soundings) {
    packetIds.add(held.packet_id);
    for (const src of held.sources) itemIds.add(src.item_id);
  }
  for (const { file } of editions) {
    for (const gone of file.catalogue.deaccessioned) packetIds.add(gone.packet_id);
  }
  return { packetIds, itemIds };
}

function cleanQuestion(
  thread: Thread,
  held: { packetIds: Set<string>; itemIds: Set<string> },
  quarantine: QuarantineNote[],
): Thread {
  const where = `question ${thread.slug}`;
  const nodes = thread.nodes.filter((node) => {
    const leaked = node.source_item_ids.some((id) => held.itemIds.has(id));
    if (leaked) {
      quarantine.push({
        where,
        what: `timeline entry ${node.id} (${node.transition_type}: ${node.headline})`,
        why: "its sources belong to a story the pipeline held back",
      });
    }
    return !leaked;
  });
  const tests = thread.tripwires.filter((wire) => {
    const leaked = held.packetIds.has(wire.packet_id);
    if (leaked) {
      quarantine.push({
        where,
        what: `test ${wire.id} (${wire.claim_headline})`,
        why: "it was set by a story the pipeline held back or pulled",
      });
    }
    return !leaked;
  });
  const lostNodes = nodes.length < thread.nodes.length;
  let storySoFar = thread.story_so_far;
  if (lostNodes && storySoFar !== "") {
    quarantine.push({
      where,
      what: "story so far",
      why: "it was written from a timeline entry that was left out, so it cannot be trusted",
    });
    storySoFar = "";
  }
  return { ...thread, nodes, tripwires: tests, story_so_far: storySoFar };
}

export function buildCollection(input: CollectionInput): Collection {
  const files = pickEditions(input.editions);
  if (files.length === 0) throw new CollectionError("No editions found");

  const quarantine: QuarantineNote[] = [];
  const held = heldMaterial(files, input.needsEye);
  const questionSlugs = new Set(input.threads.map((t) => t.slug));
  if (questionSlugs.size !== input.threads.length) throw new CollectionError("Two questions share a slug");

  const numbers = new Map<number, string>();
  const updatesByEdition = new Map(files.map(({ file }) => [file.catalogue.drawer_no, file.thread_updates]));
  const references = new Set<string>();
  const editions: Edition[] = files.map(({ file, path }) => {
    const number = file.catalogue.drawer_no;
    const clash = numbers.get(number);
    if (clash !== undefined) {
      throw new CollectionError(`Edition ${number} is claimed by both ${clash} and ${file.edition_slug}`);
    }
    numbers.set(number, file.edition_slug);
    const ref: EditionRef = {
      number,
      code: file.catalogue.drawer_code,
      slug: file.edition_slug,
      date: file.generated_at,
    };
    const stories = file.soundings.map((sounding): Story => {
      checkStory(sounding, file, path);
      if (references.has(sounding.accession_id)) {
        throw new CollectionError(
          `Reference ${sounding.accession_id} is used twice; references are permanent`,
        );
      }
      references.add(sounding.accession_id);
      const questionSlug = sounding.running_thread?.slug ?? null;
      if (questionSlug !== null && !questionSlugs.has(questionSlug)) {
        throw new CollectionError(`${sounding.accession_id} points to unknown question ${questionSlug}`);
      }
      return {
        id: storyIdFromReference(sounding.accession_id),
        sounding,
        edition: ref,
        questionSlug,
        repeatOf: null,
        pageTitle: sounding.headline.trim(),
      };
    });
    return {
      ...ref,
      stories,
      research: file.unheard,
      longReads: file.opening_lines,
      pulled: file.catalogue.deaccessioned.map((gone) => ({
        reference: gone.accession_id,
        headline: gone.headline,
        reason: gone.reason,
      })),
      counts: file.telemetry,
      log: null as StreamEntry[] | null,
      moved: [] as Moved[],
    };
  });
  editions.sort((a, b) => b.number - a.number);

  const logEdition = editions.find((e) => e.slug === input.stream.edition_slug);
  if (logEdition === undefined) {
    throw new CollectionError(
      `stream.json is for ${input.stream.edition_slug}, which is not a known edition`,
    );
  }
  const logIds = new Set<string>();
  for (const entry of input.stream.entries) {
    if (logIds.has(entry.accession_id)) {
      throw new CollectionError(`Log entry ${entry.accession_id} appears twice`);
    }
    logIds.add(entry.accession_id);
    if (entry.accession_id.split("·")[1] !== logEdition.code) {
      throw new CollectionError(`Log entry ${entry.accession_id} is not from edition ${logEdition.code}`);
    }
    const hook = entry.thread_hook?.slug;
    if (hook !== undefined && !questionSlugs.has(hook)) {
      throw new CollectionError(`Log entry ${entry.accession_id} points to unknown question ${hook}`);
    }
  }
  logEdition.log = input.stream.entries;
  const latest = editions[0];
  if (latest === undefined) throw new CollectionError("No editions");

  const stories = editions.flatMap((e) => e.stories);
  const knownStoryIds = new Set(stories.map((s) => s.id));
  const editorNote: NonNullable<StreamFile["editor_note"]> = (input.stream.editor_note ?? []).map((para) =>
    para.map((seg) => {
      if (seg.url?.startsWith("/stories/")) {
        const sid = seg.url.slice("/stories/".length).replace(/\/$/, "");
        if (!knownStoryIds.has(sid)) return { text: seg.text };
      }
      return seg;
    }),
  );
  const notes: DeskNote[] = (input.notes?.notes ?? []).map((note) => ({
    ...note,
    paragraphs: note.paragraphs.map((para) =>
      para.map((seg) => {
        if (seg.url?.startsWith("/stories/")) {
          const sid = seg.url.slice("/stories/".length).replace(/\/$/, "");
          if (!knownStoryIds.has(sid)) return { text: seg.text };
        }
        return seg;
      }),
    ),
  }));
  const firstCopy = new Map<string, Story>();
  const repeats: string[] = [];
  for (const story of stories.slice().sort((a, b) => a.edition.number - b.edition.number)) {
    const key = `${story.sounding.headline.trim()}\n${story.sounding.claim.trim()}`;
    const first = firstCopy.get(key);
    if (first === undefined) firstCopy.set(key, story);
    else {
      story.repeatOf = first;
      repeats.push(`${story.sounding.accession_id} repeats ${first.sounding.accession_id}`);
    }
  }
  const seenTitles = new Set<string>();
  for (const story of stories
    .slice()
    .sort((a, b) => a.edition.number - b.edition.number || a.id.localeCompare(b.id))) {
    if (story.repeatOf !== null) continue;
    const base = story.sounding.headline.trim();
    if (!seenTitles.has(base)) {
      story.pageTitle = base;
    } else {
      const withIssue = `${base} (No. ${story.edition.code})`;
      story.pageTitle = seenTitles.has(withIssue) ? `${base} (${story.sounding.accession_id})` : withIssue;
    }
    seenTitles.add(story.pageTitle);
  }
  const subjectBySlug = new Map(input.network.nodes.map((n) => [n.slug, n.catalogue_class]));
  const topics: Topic[] = input.guides.field_guides.map((g) => ({
    slug: g.slug,
    title: g.title,
    subtitle: g.subtitle,
    lens: g.lens_summary,
    visuals: g.visuals,
  }));
  const topicBySlug = new Map(topics.map((t) => [t.slug, t]));

  // A connection is shown only with evidence we can publish: reports from held-back stories are
  // dropped, and a connection left with no evidence is left out.
  const edges = input.network.edges.flatMap((edge) => {
    for (const end of [edge.thread_a, edge.thread_b]) {
      if (!questionSlugs.has(end)) throw new CollectionError(`Connection points to unknown question ${end}`);
    }
    const receipts = edge.receipts.filter((r) => !held.itemIds.has(r.item_id));
    const where = `connection ${edge.thread_a} / ${edge.thread_b}`;
    if (receipts.length < edge.receipts.length) {
      quarantine.push({
        where,
        what: `${edge.receipts.length - receipts.length} piece(s) of evidence`,
        why: "they belong to a story the pipeline held back",
      });
    }
    if (receipts.length === 0) {
      quarantine.push({ where, what: "the whole connection", why: "it has no evidence we can show" });
      return [];
    }
    return [{ ...edge, receipts }];
  });

  const questions: Question[] = input.threads.map((raw) => {
    const thread = cleanQuestion(raw, held, quarantine);
    const connections: Connection[] = edges
      .filter((e) => e.thread_a === thread.slug || e.thread_b === thread.slug)
      .map((e) => ({
        otherSlug: e.thread_a === thread.slug ? e.thread_b : e.thread_a,
        verb: e.verb_label,
        reason: e.reason_sentence,
        weight: e.weight,
        lastCrossed: e.last_crossed_at,
        receipts: e.receipts,
      }));
    return {
      thread,
      subject: subjectBySlug.get(thread.slug) ?? null,
      topic: topicBySlug.get(thread.guide_slug) ?? null,
      stories: stories.filter((s) => s.questionSlug === thread.slug),
      connections,
    };
  });

  // A question that moved is shown only if its timeline entry survived the checks above.
  const questionBySlug = new Map(questions.map((q) => [q.thread.slug, q]));
  for (const edition of editions) {
    edition.moved = (updatesByEdition.get(edition.number) ?? []).flatMap((u): Moved[] => {
      const question = questionBySlug.get(u.thread_slug);
      if (question === undefined) return [];
      const entry =
        u.node_id === undefined ? null : (question.thread.nodes.find((n) => n.id === u.node_id) ?? null);
      if (u.node_id !== undefined && entry === null) {
        quarantine.push({
          where: `edition ${edition.code}`,
          what: `"moved today" for ${u.thread_slug}`,
          why: "its timeline entry was left out",
        });
        return [];
      }
      return [{ question, entry, headline: entry?.headline ?? u.node_headline }];
    });
  }

  const warnings = [
    ...findGarbledText(
      input.stream,
      files.map((f) => f.file),
    ),
    ...repeats,
  ];
  return {
    editions,
    latest,
    logUpdated: input.stream.updated_at,
    editorNote,
    notes,
    stories,
    questions,
    topics,
    quarantine,
    warnings,
  };
}
