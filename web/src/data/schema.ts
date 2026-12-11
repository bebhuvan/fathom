// The shape of the pipeline's output in ../data/site_cache, checked once where it enters the site.
// Only the fields the site uses are listed; anything else in the files is ignored. If a file
// changes shape, the build stops with the path of the field that broke, instead of rendering a guess.
// Field meanings are documented in ../docs/ui-data-contracts.md.
import { z } from "astro/zod";

/** Links we render must be plain web links; anything else (javascript:, data:, relative) stops the build. */
const webUrl = z
  .string()
  .refine((value) => URL.canParse(value) && ["http:", "https:"].includes(new URL(value).protocol), {
    message: "expected an http(s) URL",
  });

/** An optional link: the pipeline writes "" when there is none. */
const optionalWebUrl = z.union([z.literal(""), webUrl]);

const isoDateTime = z.string().refine((value) => !Number.isNaN(Date.parse(value)), {
  message: "expected an ISO date",
});

export const classCode = z.enum(["EC", "GP", "AI", "EN", "SC", "HI", "SO", "VA"]);
export type ClassCode = z.infer<typeof classCode>;

export const provenanceKind = z.enum(["institution", "research", "analyst", "writer", "essayist"]);
export type ProvenanceKind = z.infer<typeof provenanceKind>;

export const tripwireStatus = z.enum(["HOLDING", "STRAINED", "TRIPPED"]);
export type TripwireStatus = z.infer<typeof tripwireStatus>;

/** Object accession numbers: class · drawer · object, e.g. GP·001·01. */
export const objectAccession = z
  .string()
  .regex(/^[A-Z]{2}·\d{3}·\d{2}$/, "expected an accession like GP·001·01");

const receipt = z.object({
  idx: z.number().int().positive(),
  quote: z.string().min(1),
  source_name: z.string().min(1),
  url: webUrl,
  has_paywall: z.boolean(),
  verified: z.boolean(),
  locator: z.string(),
  provenance_kind: provenanceKind,
});
export type Receipt = z.infer<typeof receipt>;

const source = z.object({
  idx: z.number().int().positive(),
  item_id: z.string(),
  source_name: z.string(),
  title: z.string(),
  url: webUrl,
  published_at: isoDateTime,
  access_state: z.string(),
  provenance_kind: provenanceKind,
  /** FULL_DOCUMENT when the pipeline read the whole source. */
  evidence_depth: z.string().optional(),
});
export type Source = z.infer<typeof source>;

const tripwire = z.object({
  condition: z.string().min(1),
  watching: z.string(),
  status: tripwireStatus,
  status_reason: z.string(),
  locator: z.string(),
});
export type Tripwire = z.infer<typeof tripwire>;

const figurePoint = z.object({
  label: z.string(),
  value: z.number().finite(),
  high: z.number().finite().nullable().optional(),
});

const figureItem = z.object({
  side: z.enum(["left", "right"]),
  kind: z.enum(["trend", "bar_compare", "range"]),
  caption: z.string().min(1),
  source_idx: z.number().int().positive(),
  title: z.string().optional(),
  unit: z.string().optional(),
  points: z.array(figurePoint).optional(),
  unknown_note: z.string().optional(),
});
export type FigureItem = z.infer<typeof figureItem>;

const sounding = z.object({
  packet_id: z.string(),
  editorial_status: z.string(),
  headline: z.string().min(1),
  claim: z.string().min(1),
  mechanism: z.string(),
  /** The story's text, paragraphs separated by blank lines, with [n] citation marks. */
  body_markdown: z.string().default(""),
  contrast_pair: z
    .object({
      labels: z.tuple([z.string().nullable(), z.string().nullable()]),
      left_points: z.array(z.string()),
      right_points: z.array(z.string()),
      open_note: z.string().optional(),
    })
    .nullable(),
  figures: z.object({ left: figureItem.nullable(), right: figureItem.nullable() }).nullable(),
  tripwire: tripwire,
  /** One line on what would prove the story wrong, for cards. */
  what_changes_the_story: z.string().default(""),
  receipts: z.array(receipt),
  /** Background from Wikipedia, for readers new to the subject. */
  origin_context: z
    .array(z.object({ title: z.string().min(1), extract: z.string().min(1), url: webUrl }))
    .default([]),
  sources: z.array(source),
  accession_id: objectAccession,
  drawer_no: z.number().int().positive(),
  catalogue_class: classCode,
  themes: z.array(z.string()),
  region_lens: z.string(),
  running_thread: z.looseObject({ slug: z.string() }).nullable(),
  audit: z.object({
    writer_model: z.string(),
    critic_model: z.string(),
    critic_verdict: z.string(),
    revised: z.boolean(),
    coherence_kept_count: z.number().int().nonnegative().optional(),
    coherence_dropped_count: z.number().int().nonnegative().optional(),
  }),
});
export type Sounding = z.infer<typeof sounding>;

const unheard = z.object({
  item_id: z.string(),
  source_name: z.string(),
  doc_kind: z.string(),
  title: z.string(),
  url: webUrl,
  pdf_url: optionalWebUrl,
  pdf_page_count: z.number().int().nonnegative(),
  published_at: isoDateTime,
  access_state: z.string(),
  max_blog_overlap: z.number().min(0).max(1),
  verbatim_excerpt: z.string().min(1),
  question: z.string(),
  finding: z.string(),
  why_it_matters: z.string(),
  accession_id: z.string().regex(/^\d{3}·R\d+$/),
  catalogue_class: classCode,
  provenance_kind: provenanceKind,
});
export type Unheard = z.infer<typeof unheard>;

const openingLine = z.object({
  item_id: z.string(),
  source_name: z.string(),
  title: z.string(),
  url: webUrl,
  published_at: isoDateTime,
  read_minutes: z.number().int().nonnegative(),
  has_paywall: z.boolean(),
  opening_line: z.string().min(1),
  accession_id: z.string().regex(/^\d{3}·L\d+$/),
  catalogue_class: classCode,
  provenance_kind: provenanceKind,
});
export type OpeningLine = z.infer<typeof openingLine>;

const deaccessioned = z.object({
  accession_id: z.string(),
  packet_id: z.string(),
  headline: z.string(),
  reason: z.string(),
});

export const editionFile = z.object({
  edition_slug: z.string().regex(/^edition-\d{4}-\d{2}-\d{2}(?:-(?:am|pm))?$/),
  generated_at: isoDateTime,
  telemetry: z.object({
    feeds_checked: z.number().int().nonnegative(),
    items_kept: z.number().int().nonnegative(),
    noise_filtered: z.number().int().nonnegative(),
    stories_drafted: z.number().int().nonnegative(),
    cross_family_challenged: z.number().int().nonnegative(),
    quotes_verified: z.number().int().nonnegative(),
  }),
  soundings: z.array(sounding),
  unheard: z.array(unheard),
  opening_lines: z.array(openingLine),
  catalogue: z.object({
    drawer_no: z.number().int().positive(),
    drawer_code: z.string().regex(/^\d{3}$/),
    deaccessioned: z.array(deaccessioned),
  }),
  /** Ongoing questions that moved in this edition, and the timeline entry that moved them. */
  thread_updates: z
    .array(
      z.object({
        thread_slug: z.string(),
        node_id: z.string().optional(),
        node_headline: z.string().default(""),
      }),
    )
    .default([]),
});
export type EditionFile = z.infer<typeof editionFile>;

const threadNode = z.object({
  id: z.string(),
  event_date: z.string(),
  transition_type: z.string(),
  headline: z.string(),
  body_note: z.string(),
  prior_view: z.string(),
  revised_view: z.string(),
  source_item_ids: z.array(z.string()),
});
export type ThreadNode = z.infer<typeof threadNode>;

const threadTripwire = z.object({
  id: z.string(),
  packet_id: z.string(),
  claim_headline: z.string(),
  condition: z.string(),
  watching: z.string(),
  status: tripwireStatus,
  status_reason: z.string(),
  last_checked_at: isoDateTime,
});
export type ThreadTripwire = z.infer<typeof threadTripwire>;

const scoreboardRow = z.object({
  label: z.string(),
  baseline: z.string(),
  latest: z.string(),
  delta: z.number().finite().optional(),
});

const thread = z.object({
  slug: z
    .string()
    .regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/, "thread slugs become URLs: lowercase words and hyphens"),
  guide_slug: z.string(),
  question: z.string().min(1),
  story_so_far: z.string(),
  status: z.string(),
  started_at: z.string(),
  updated_at: isoDateTime,
  corroborating_count: z.number().int().nonnegative(),
  visual: z
    .object({
      title: z.string(),
      unit: z.string(),
      provider: z.string(),
      source_url: webUrl,
      scoreboard: z.array(scoreboardRow),
    })
    .nullable(),
  tripwires: z.array(threadTripwire),
  nodes: z.array(threadNode),
});
export type Thread = z.infer<typeof thread>;

export const threadsFile = z.object({ updated_at: isoDateTime, threads: z.array(thread) });

const edgeReceipt = z.object({
  item_id: z.string(),
  title: z.string(),
  url: webUrl,
  source_name: z.string(),
  published_at: isoDateTime,
  provenance_kind: provenanceKind,
});

export const networkFile = z.object({
  updated_at: isoDateTime,
  nodes: z.array(z.object({ slug: z.string(), catalogue_class: classCode })),
  edges: z.array(
    z.object({
      thread_a: z.string(),
      thread_b: z.string(),
      verb_label: z.string(),
      reason_sentence: z.string(),
      weight: z.number().int().positive(),
      last_crossed_at: z.string(),
      receipts: z.array(edgeReceipt),
    }),
  ),
});
export type NetworkFile = z.infer<typeof networkFile>;

/** A public indicator drawn by the pipeline for a topic. `svg` is read only for its line coordinates. */
const guideVisual = z.object({
  title: z.string(),
  unit: z.string(),
  provider: z.string(),
  source_url: webUrl,
  scoreboard: z.array(scoreboardRow),
  svg: z.string().default(""),
});
export type GuideVisual = z.infer<typeof guideVisual>;

export const fieldGuidesFile = z.object({
  field_guides: z.array(
    z.object({
      slug: z.string().regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/, "topic slugs become URLs"),
      title: z.string(),
      subtitle: z.string(),
      lens_summary: z.string().default(""),
      visuals: z.array(guideVisual).default([]),
    }),
  ),
});
export type FieldGuidesFile = z.infer<typeof fieldGuidesFile>;

export const needsEyeFile = z.object({
  held_soundings: z.array(
    z.object({
      packet_id: z.string(),
      sources: z.array(z.object({ item_id: z.string() })),
    }),
  ),
});
export type NeedsEyeFile = z.infer<typeof needsEyeFile>;

const streamLink = z.object({
  item_id: z.string(),
  title: z.string(),
  url: webUrl,
  pdf_url: optionalWebUrl,
  source_name: z.string(),
  provenance_kind: provenanceKind,
  access_state: z.string(),
  has_paywall: z.boolean(),
  published_at: isoDateTime,
});

const noteSegment = z.object({
  text: z.string().min(1),
  url: z.union([webUrl, z.string().regex(/^\/stories\/[a-z0-9-]+\/$/)]).optional(),
});
export type NoteSegment = z.infer<typeof noteSegment>;

/** The day's wire: every item that moved, one machine-written line each, linked to its source. */
export const streamFile = z.object({
  edition_slug: z.string().regex(/^edition-\d{4}-\d{2}-\d{2}(?:-(?:am|pm))?$/),
  updated_at: isoDateTime,
  editor_note: z.array(z.array(noteSegment)).optional(),
  entries: z.array(
    z.object({
      accession_id: z.string().regex(/^[A-Z]{2}·\d{3}·S\d+$/, "expected a wire accession like EC·001·S05"),
      catalogue_class: classCode,
      /** Topic slugs the item bears on. */
      themes: z.array(z.string()).default([]),
      cluster_badge: z.enum(["CONVERGED", "SILENT_PRIMARY", "SIGNAL_DISPATCH"]),
      region_lens: z.string(),
      delta_line: z.string().min(1),
      published_at: isoDateTime,
      source_count: z.number().int().positive(),
      lead_link: streamLink,
      related_links: z.array(streamLink),
      edition_accession_id: z.string().default(""),
      thread_hook: z.object({ slug: z.string() }).loose().nullable(),
    }),
  ),
});
export type StreamFile = z.infer<typeof streamFile>;
export type StreamEntry = StreamFile["entries"][number];

const deskNote = z.object({
  id: z.string().min(1),
  edition_slug: z.string().regex(/^edition-\d{4}-\d{2}-\d{2}(?:-(?:am|pm))?$/),
  edition_no: z.number().int().positive(),
  published_at: isoDateTime,
  kicker: z.string().min(1),
  headline: z.string().min(1),
  paragraphs: z.array(z.array(noteSegment)).min(1),
});
export type DeskNote = z.infer<typeof deskNote>;

/** Running editorial notebook: one dated mini-essay per full edition, newest first. */
export const notesFile = z.object({
  updated_at: z.string(),
  notes: z.array(deskNote).default([]),
});
export type NotesFile = z.infer<typeof notesFile>;
