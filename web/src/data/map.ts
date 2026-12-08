// Lays out the connections ring: every ongoing question as a dot on a ring, grouped by topic (an
// arc in the topic's subject colour behind each group), and every connection that held up as a curve
// across the ring. Pure: values in, coordinates out. Drawn once in a fixed 520-unit square and scaled
// by the SVG viewBox, so the same layout serves the home page, the questions index and the map page.
// Nothing is invented: the dots are the questions we follow, the lines are the pipeline's verified
// connections, and a sparse map is shown sparse.
import type { Collection, Question } from "./collection.ts";
import type { ClassCode } from "./schema.ts";

export const RING_SIZE = 520;
const CENTRE = RING_SIZE / 2;
const RADIUS = RING_SIZE * 0.404;
/** Empty slots between topics, so the groups read as groups. */
const GAP = 1;
/** The SVG viewBox: room around the ring for the topic labels. */
export const RING_VIEWBOX = `-160 -10 ${RING_SIZE + 320} ${RING_SIZE + 20}`;

export interface RingDot {
  question: Question;
  subject: ClassCode;
  x: number;
  y: number;
}

export interface RingGroup {
  title: string;
  /** A short label for the ring: the topic's first words, in capitals. */
  label: string;
  slug: string | null;
  subject: ClassCode;
  dots: RingDot[];
  /** SVG path of the arc behind this topic's dots. */
  arc: string;
  labelX: number;
  labelY: number;
  anchor: "start" | "middle" | "end";
}

export interface RingLine {
  a: RingDot;
  b: RingDot;
  path: string;
  weight: number;
  verb: string;
  reason: string;
  lastCrossed: string;
  sources: number;
}

export interface ConnectionsMap {
  groups: RingGroup[];
  dots: RingDot[];
  lines: RingLine[];
}

const round = (n: number) => Math.round(n * 10) / 10;
const point = (angle: number, r = RADIUS) => ({
  x: round(CENTRE + r * Math.sin(angle)),
  y: round(CENTRE - r * Math.cos(angle)),
});

/** "Sovereign Debt, Credit & Growth" → "SOVEREIGN DEBT"; "Demography in the Long Run" → "DEMOGRAPHY". */
export function shortTopic(title: string): string {
  const first = title.split(" & ")[0] ?? title;
  return (first.split(",")[0] ?? first).split(" in the ")[0]!.trim().toUpperCase();
}

/** The subject most of a topic's questions belong to; "Other" when none has one. */
function topicSubject(questions: Question[]): ClassCode {
  const counts = new Map<ClassCode, number>();
  for (const q of questions) if (q.subject !== null) counts.set(q.subject, (counts.get(q.subject) ?? 0) + 1);
  return [...counts.entries()].sort((a, b) => b[1] - a[1])[0]?.[0] ?? "VA";
}

export function connectionsMap(collection: Collection): ConnectionsMap {
  const groupsIn: Array<{ title: string; slug: string | null; questions: Question[] }> = [
    ...collection.topics.map((t) => ({
      title: t.title,
      slug: t.slug as string | null,
      questions: collection.questions.filter((q) => q.topic?.slug === t.slug),
    })),
    {
      title: "Not yet in a topic",
      slug: null,
      questions: collection.questions.filter((q) => q.topic === null),
    },
  ].filter((g) => g.questions.length > 0);

  const slots = collection.questions.length + GAP * groupsIn.length;
  const step = (2 * Math.PI) / Math.max(slots, 1);
  let slot = 0;
  const groups: RingGroup[] = groupsIn.map((g) => {
    const first = slot;
    const dots = g.questions.map((question) => {
      const p = point(slot * step);
      slot += 1;
      return { question, subject: question.subject ?? "VA", ...p };
    });
    const arcR = RADIUS + 26;
    const from = point((first - 0.4) * step, arcR);
    const to = point((slot - 1 + 0.4) * step, arcR);
    const large = (slot - 1 - first + 0.8) * step > Math.PI ? 1 : 0;
    const mid = ((first + slot - 1) / 2) * step;
    const at = point(mid, RADIUS + 44);
    const sin = Math.sin(mid);
    slot += GAP;
    return {
      title: g.title,
      label: shortTopic(g.title),
      slug: g.slug,
      subject: topicSubject(g.questions),
      dots,
      arc: `M${from.x} ${from.y} A${round(arcR)} ${round(arcR)} 0 ${large} 1 ${to.x} ${to.y}`,
      labelX: at.x,
      labelY: round(at.y + 4),
      anchor: sin > 0.2 ? "start" : sin < -0.2 ? "end" : "middle",
    };
  });

  const dots = groups.flatMap((g) => g.dots);
  const bySlug = new Map(dots.map((d) => [d.question.thread.slug, d]));
  const lines: RingLine[] = [];
  const seen = new Set<string>();
  for (const a of dots) {
    for (const c of a.question.connections) {
      const b = bySlug.get(c.otherSlug);
      // Every edge is listed on both of its questions; draw it once.
      const key = [a.question.thread.slug, c.otherSlug].sort().join(" ");
      if (b === undefined || seen.has(key)) continue;
      seen.add(key);
      // A curve bowed towards the centre, so lines between neighbours don't hug the ring.
      const cx = round(CENTRE + ((a.x + b.x) / 2 - CENTRE) * 0.25);
      const cy = round(CENTRE + ((a.y + b.y) / 2 - CENTRE) * 0.25);
      lines.push({
        a,
        b,
        path: `M${a.x} ${a.y} Q${cx} ${cy} ${b.x} ${b.y}`,
        weight: c.weight,
        verb: c.verb,
        reason: c.reason,
        lastCrossed: c.lastCrossed,
        sources: c.receipts.length,
      });
    }
  }
  lines.sort((x, y) => y.lastCrossed.localeCompare(x.lastCrossed));
  return { groups, dots, lines };
}

/** Where two topics meet: one row per pair of topics joined by at least one connection, newest first. */
export function topicCrossings(map: ConnectionsMap): Array<{ a: string; b: string; reason: string }> {
  const topicOf = new Map(map.groups.flatMap((g) => g.dots.map((d) => [d, g.title] as const)));
  const out = new Map<string, { a: string; b: string; reason: string }>();
  for (const line of map.lines) {
    const a = topicOf.get(line.a);
    const b = topicOf.get(line.b);
    if (a === undefined || b === undefined || a === b) continue;
    const key = [a, b].sort().join(" ");
    if (!out.has(key)) out.set(key, { a, b, reason: line.reason });
  }
  return [...out.values()];
}

/** A run of linked questions, read left to right: `links[i]` joins `stations[i]` and `stations[i + 1]`. */
export interface Chain {
  stations: RingDot[];
  links: RingLine[];
  /** Connections between questions of this chain that are not next to each other in it. */
  others: RingLine[];
  /** The connections (in links or others) made on the edition's day. */
  fresh: Set<RingLine>;
  /** True when one of its connections was made on the edition's day. */
  isNew: boolean;
}

/** The day (UTC) an edition was made: the pipeline dates connections in UTC, so "new" compares UTC days. */
export function editionDay(generatedAt: string): string {
  return new Date(generatedAt).toISOString().slice(0, 10);
}

/**
 * The questions we follow as chains: each connected group walked from an end, along the newest
 * connection first, so each run reads question, link, question. A group that branches gives more
 * than one run; its runs stay together, and the connections no run can draw are listed with the
 * first. Groups with a connection made on the edition's day come first, then by newest connection.
 * `generatedAt` is the edition's timestamp (or a YYYY-MM-DD day).
 */
export function questionChains(
  map: ConnectionsMap,
  generatedAt: string,
): { chains: Chain[]; alone: Question[] } {
  const today = editionDay(generatedAt);
  const isFresh = (l: RingLine) => l.lastCrossed.slice(0, 10) === today;
  const slug = (d: RingDot) => d.question.thread.slug;
  const edges = new Map<string, RingLine[]>();
  for (const line of map.lines) {
    for (const end of [slug(line.a), slug(line.b)]) edges.set(end, [...(edges.get(end) ?? []), line]);
  }
  const other = (line: RingLine, from: string) => (slug(line.a) === from ? line.b : line.a);
  const newest = (xs: RingLine[]) => xs.slice().sort((x, y) => y.lastCrossed.localeCompare(x.lastCrossed));
  const seen = new Set<string>();
  const groups: { runs: Chain[]; isNew: boolean; last: string }[] = [];

  for (const dot of map.dots) {
    if (seen.has(slug(dot)) || !edges.has(slug(dot))) continue;
    // The whole group this question belongs to.
    const group: RingDot[] = [];
    const queue = [dot];
    const inGroup = new Set([slug(dot)]);
    while (queue.length > 0) {
      const d = queue.shift()!;
      group.push(d);
      for (const line of edges.get(slug(d)) ?? []) {
        const o = other(line, slug(d));
        if (!inGroup.has(slug(o))) {
          inGroup.add(slug(o));
          queue.push(o);
        }
      }
    }
    const groupLines = [...new Set(group.flatMap((d) => edges.get(slug(d)) ?? []))];
    const used = new Set<RingLine>();
    const runs: Chain[] = [];
    while (group.some((d) => !seen.has(slug(d)))) {
      const left = group.filter((d) => !seen.has(slug(d)));
      const free = (d: RingDot) =>
        (edges.get(slug(d)) ?? []).filter((l) => !seen.has(slug(other(l, slug(d)))));
      const start = left.find((d) => free(d).length <= 1) ?? left[0]!;
      const stations = [start];
      const links: RingLine[] = [];
      seen.add(slug(start));
      for (;;) {
        const here = stations.at(-1)!;
        const step = newest(free(here))[0];
        if (step === undefined) break;
        const next = other(step, slug(here));
        seen.add(slug(next));
        stations.push(next);
        links.push(step);
        used.add(step);
      }
      runs.push({ stations, links, others: [], fresh: new Set(links.filter(isFresh)), isNew: false });
    }
    const others = groupLines.filter((l) => !used.has(l));
    if (runs[0] !== undefined) {
      runs[0].others = others;
      for (const l of others.filter(isFresh)) runs[0].fresh.add(l);
    }
    const kept = runs.filter((r) => r.links.length > 0 || r.others.length > 0);
    for (const r of kept) r.isNew = r.fresh.size > 0;
    groups.push({
      runs: kept,
      isNew: groupLines.some(isFresh),
      last: newest(groupLines)[0]?.lastCrossed ?? "",
    });
  }

  groups.sort((x, y) => Number(y.isNew) - Number(x.isNew) || y.last.localeCompare(x.last));
  const chains = groups.flatMap((g) => g.runs);
  const linked = new Set(map.lines.flatMap((l) => [slug(l.a), slug(l.b)]));
  const alone = map.dots.filter((d) => !linked.has(slug(d))).map((d) => d.question);
  return { chains, alone };
}
