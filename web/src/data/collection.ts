// Turns the validated pipeline files into the collection the pages render: drawers (editions),
// objects (stories), threads and their connections. Pure: values in, values out, no file access.
//
// Two kinds of bad data are handled differently:
// - Breaks a promise we make to readers (an unverified quote, a story that was not passed as READY,
//   a figure we cannot draw honestly, a link to a thread that does not exist): stop the build.
// - Material that came from a story the pipeline itself held back or withdrew, but leaked into a
//   thread: leave it out and record it in `quarantine`, which the build prints.
import type {
  ClassCode,
  EditionFile,
  FieldGuidesFile,
  NeedsEyeFile,
  NetworkFile,
  OpeningLine,
  Sounding,
  StreamEntry,
  StreamFile,
  Thread,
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
  /** The wire for one edition (the pipeline keeps only the latest edition's). */
  stream: StreamFile;
}

export interface DrawerRef {
  no: number;
  code: string;
  slug: string;
  /** When the pipeline generated the edition (ISO). */
  date: string;
}

export interface CatalogueObject {
  /** URL segment, from the permanent accession number: GP·001·01 → gp-001-01. */
  id: string;
  sounding: Sounding;
  drawer: DrawerRef;
  threadSlug: string | null;
}

export interface Withdrawn {
  accessionId: string;
  headline: string;
  reason: string;
}

export interface Drawer extends DrawerRef {
  objects: CatalogueObject[];
  rare: Unheard[];
  lines: OpeningLine[];
  withdrawn: Withdrawn[];
  telemetry: EditionFile["telemetry"];
  /** Every item that moved for this edition; null when the pipeline no longer has it. */
  wire: StreamEntry[] | null;
}

export interface Connection {
  otherSlug: string;
  verb: string;
  reason: string;
  weight: number;
  lastCrossed: string;
  receipts: NetworkFile["edges"][number]["receipts"];
}

export interface ThreadEntry {
  thread: Thread;
  classCode: ClassCode | null;
  guide: { slug: string; title: string; subtitle: string } | null;
  objects: CatalogueObject[];
  connections: Connection[];
}

export interface ClassInfo {
  code: ClassCode;
  slug: string;
  name: string;
  description: string;
}

export interface QuarantineNote {
  where: string;
  what: string;
  why: string;
}

export interface Collection {
  /** Newest first. */
  drawers: Drawer[];
  latest: Drawer;
  objects: CatalogueObject[];
  threads: ThreadEntry[];
  classes: ClassInfo[];
  guides: FieldGuidesFile["field_guides"];
  quarantine: QuarantineNote[];
}

export class CollectionError extends Error {
  override name = "CollectionError";
}

export function objectIdFromAccession(accession: string): string {
  return accession.toLowerCase().replaceAll("·", "-");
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

function checkSounding(sounding: Sounding, edition: EditionFile, path: string): void {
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
  if (figures !== null && (figures.left != null || figures.right != null)) {
    throw new CollectionError(
      `${where} carries a figure, and the site has no figure renderer yet. Build one (numbers only from the quotes) before publishing.`,
    );
  }
  const [cls, drawerCode] = sounding.accession_id.split("·");
  if (cls !== sounding.catalogue_class || drawerCode !== edition.catalogue.drawer_code) {
    throw new CollectionError(
      `${where} does not match its class ${sounding.catalogue_class} and drawer ${edition.catalogue.drawer_code}`,
    );
  }
  if (sounding.drawer_no !== edition.catalogue.drawer_no) {
    throw new CollectionError(
      `${where} says drawer ${sounding.drawer_no}, its edition is ${edition.catalogue.drawer_no}`,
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

function cleanThread(
  thread: Thread,
  held: { packetIds: Set<string>; itemIds: Set<string> },
  quarantine: QuarantineNote[],
): Thread {
  const where = `thread ${thread.slug}`;
  const nodes = thread.nodes.filter((node) => {
    const leaked = node.source_item_ids.some((id) => held.itemIds.has(id));
    if (leaked) {
      quarantine.push({
        where,
        what: `node ${node.id} (${node.transition_type}: ${node.headline})`,
        why: "its sources belong to a story the pipeline held back",
      });
    }
    return !leaked;
  });
  const tripwires = thread.tripwires.filter((wire) => {
    const leaked = held.packetIds.has(wire.packet_id);
    if (leaked) {
      quarantine.push({
        where,
        what: `tripwire ${wire.id} (${wire.claim_headline})`,
        why: "it was set by a story the pipeline held back or withdrew",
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
      why: "it was written from a node that was left out, so it cannot be trusted",
    });
    storySoFar = "";
  }
  return { ...thread, nodes, tripwires, story_so_far: storySoFar };
}

export function buildCollection(input: CollectionInput): Collection {
  const editions = pickEditions(input.editions);
  if (editions.length === 0) throw new CollectionError("No editions found");

  const quarantine: QuarantineNote[] = [];
  const held = heldMaterial(editions, input.needsEye);
  const threadSlugs = new Set(input.threads.map((t) => t.slug));
  if (threadSlugs.size !== input.threads.length) throw new CollectionError("Two threads share a slug");

  const drawerNos = new Map<number, string>();
  const accessions = new Set<string>();
  const drawers: Drawer[] = editions.map(({ file, path }) => {
    const no = file.catalogue.drawer_no;
    const clash = drawerNos.get(no);
    if (clash !== undefined) {
      throw new CollectionError(`Drawer ${no} is claimed by both ${clash} and ${file.edition_slug}`);
    }
    drawerNos.set(no, file.edition_slug);
    const ref: DrawerRef = {
      no,
      code: file.catalogue.drawer_code,
      slug: file.edition_slug,
      date: file.generated_at,
    };
    const objects = file.soundings.map((sounding): CatalogueObject => {
      checkSounding(sounding, file, path);
      if (accessions.has(sounding.accession_id)) {
        throw new CollectionError(
          `Accession ${sounding.accession_id} is used twice; accession numbers are permanent`,
        );
      }
      accessions.add(sounding.accession_id);
      const threadSlug = sounding.running_thread?.slug ?? null;
      if (threadSlug !== null && !threadSlugs.has(threadSlug)) {
        throw new CollectionError(`${sounding.accession_id} points to unknown thread ${threadSlug}`);
      }
      return { id: objectIdFromAccession(sounding.accession_id), sounding, drawer: ref, threadSlug };
    });
    return {
      ...ref,
      objects,
      rare: file.unheard,
      lines: file.opening_lines,
      withdrawn: file.catalogue.deaccessioned.map((gone) => ({
        accessionId: gone.accession_id,
        headline: gone.headline,
        reason: gone.reason,
      })),
      telemetry: file.telemetry,
      wire: null as StreamEntry[] | null,
    };
  });
  drawers.sort((a, b) => b.no - a.no);

  const wireDrawer = drawers.find((d) => d.slug === input.stream.edition_slug);
  if (wireDrawer === undefined) {
    throw new CollectionError(`stream.json is for ${input.stream.edition_slug}, which is not a known edition`);
  }
  const wireIds = new Set<string>();
  for (const entry of input.stream.entries) {
    if (wireIds.has(entry.accession_id)) throw new CollectionError(`Wire entry ${entry.accession_id} appears twice`);
    wireIds.add(entry.accession_id);
    if (entry.accession_id.split("·")[1] !== wireDrawer.code) {
      throw new CollectionError(`Wire entry ${entry.accession_id} is not from drawer ${wireDrawer.code}`);
    }
    const hook = entry.thread_hook?.slug;
    if (hook !== undefined && !threadSlugs.has(hook)) {
      throw new CollectionError(`Wire entry ${entry.accession_id} points to unknown thread ${hook}`);
    }
  }
  wireDrawer.wire = input.stream.entries;
  const latest = drawers[0];
  if (latest === undefined) throw new CollectionError("No drawers");

  const latestEdition = editions.find((e) => e.file.edition_slug === latest.slug);
  const classes: ClassInfo[] = Object.values(latestEdition?.file.catalogue.classes ?? {}).filter(
    (c): c is ClassInfo => c !== undefined,
  );

  const objects = drawers.flatMap((d) => d.objects);
  const classBySlug = new Map(input.network.nodes.map((n) => [n.slug, n.catalogue_class]));
  const guideBySlug = new Map(input.guides.field_guides.map((g) => [g.slug, g]));

  for (const edge of input.network.edges) {
    for (const end of [edge.thread_a, edge.thread_b]) {
      if (!threadSlugs.has(end)) throw new CollectionError(`Connection points to unknown thread ${end}`);
    }
  }

  const threads: ThreadEntry[] = input.threads.map((raw) => {
    const thread = cleanThread(raw, held, quarantine);
    const connections: Connection[] = input.network.edges
      .filter((e) => e.thread_a === thread.slug || e.thread_b === thread.slug)
      .map((e) => ({
        otherSlug: e.thread_a === thread.slug ? e.thread_b : e.thread_a,
        verb: e.verb_label,
        reason: e.reason_sentence,
        weight: e.weight,
        lastCrossed: e.last_crossed_at,
        receipts: e.receipts,
      }));
    const guide = guideBySlug.get(thread.guide_slug);
    return {
      thread,
      classCode: classBySlug.get(thread.slug) ?? null,
      guide: guide ? { slug: guide.slug, title: guide.title, subtitle: guide.subtitle } : null,
      objects: objects.filter((o) => o.threadSlug === thread.slug),
      connections,
    };
  });

  return { drawers, latest, objects, threads, classes, guides: input.guides.field_guides, quarantine };
}
