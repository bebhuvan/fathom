// Lays out the connections map: every ongoing question as a dot on a ring, grouped by topic, and
// every connection that held up as a line across the ring. Pure: values in, coordinates out.
// Nothing is invented: the dots are the questions we follow, the lines are the pipeline's verified
// connections, and a sparse map is shown sparse.
import type { Collection, Question } from "./collection.ts";

export const MAP_SIZE = 600;
const CENTRE = MAP_SIZE / 2;
const RADIUS = 240;
/** Empty slots between topics, so the groups read as groups. */
const GAP = 1;

export interface MapDot {
  /** 1, 2, 3 … matching the numbered list under the map. */
  number: number;
  question: Question;
  x: number;
  y: number;
}

export interface MapGroup {
  title: string;
  slug: string | null;
  dots: MapDot[];
  /** SVG path of the arc behind this topic's dots. */
  arc: string;
}

export interface MapLine {
  a: MapDot;
  b: MapDot;
  path: string;
  weight: number;
  verb: string;
  reason: string;
}

export interface ConnectionsMap {
  groups: MapGroup[];
  dots: MapDot[];
  lines: MapLine[];
}

const round = (n: number) => Math.round(n * 10) / 10;
const point = (angle: number, r = RADIUS) => ({
  x: round(CENTRE + r * Math.sin(angle)),
  y: round(CENTRE - r * Math.cos(angle)),
});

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
  let number = 0;
  const groups: MapGroup[] = groupsIn.map((g) => {
    const first = slot;
    const dots = g.questions.map((question) => {
      const p = point(slot * step);
      slot += 1;
      number += 1;
      return { number, question, ...p };
    });
    const from = point((first - 0.35) * step);
    const to = point((slot - 1 + 0.35) * step);
    const large = (slot - 1 - first + 0.7) * step > Math.PI ? 1 : 0;
    slot += GAP;
    return {
      title: g.title,
      slug: g.slug,
      dots,
      arc: `M${from.x} ${from.y} A${RADIUS} ${RADIUS} 0 ${large} 1 ${to.x} ${to.y}`,
    };
  });

  const dots = groups.flatMap((g) => g.dots);
  const bySlug = new Map(dots.map((d) => [d.question.thread.slug, d]));
  const lines: MapLine[] = [];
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
      });
    }
  }
  return { groups, dots, lines };
}
