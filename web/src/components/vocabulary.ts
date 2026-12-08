// Every word, glyph and colour class a reader sees, in one place, so every page says things the
// same way. The words follow docs/plain-language.md: change a label here, not in a page.
import { site } from "../site.config.ts";
import type { ClassCode, ProvenanceKind, TripwireStatus } from "../data/schema.ts";

/** Reader names for the pipeline's subject codes. The codes stay in the code and in addresses. */
export const subjects: Record<ClassCode, string> = {
  EC: "Economy",
  GP: "Geopolitics",
  AI: "AI",
  EN: "Energy",
  SC: "Science",
  HI: "History",
  SO: "Society",
  VA: "Other",
};
export const subjectOrder: ClassCode[] = ["EC", "GP", "AI", "EN", "SC", "HI", "SO", "VA"];

export function subjectName(code: ClassCode | null): string {
  return code === null ? "No subject yet" : subjects[code];
}

/** CSS class that sets --c (subject field) and --ci (subject ink). */
export function subjectTone(code: ClassCode | null): string {
  return code === null ? "c-none" : `c-${code.toLowerCase()}`;
}

interface SourceKind {
  glyph: string;
  /** CSS class for the highlight under their words: inst (blue), res (gold), ind (pink). */
  wash: "inst" | "res" | "ind";
  singular: string;
  plural: string;
}

export const sourceKinds: Record<ProvenanceKind, SourceKind> = {
  institution: { glyph: "■", wash: "inst", singular: "institution", plural: "institutions" },
  research: { glyph: "▲", wash: "res", singular: "research", plural: "research" },
  analyst: { glyph: "◆", wash: "ind", singular: "analyst", plural: "analysts" },
  writer: { glyph: "●", wash: "ind", singular: "writer", plural: "independent writers" },
  essayist: { glyph: "○", wash: "ind", singular: "essayist", plural: "essayists" },
};
export const sourceKindOrder: ProvenanceKind[] = ["institution", "research", "analyst", "writer", "essayist"];

interface TestState {
  label: string;
  /** CSS state class: ok, warn or bad. */
  tone: "ok" | "warn" | "bad";
}

/** A test is what would prove a story wrong. */
export const testStates: Record<TripwireStatus, TestState> = {
  HOLDING: { label: "Still holds", tone: "ok" },
  STRAINED: { label: "Under pressure", tone: "warn" },
  TRIPPED: { label: "Proved wrong", tone: "bad" },
};

/** The pipeline's note starts with its own state word ("Holding · set today"); keep only the rest. */
export function testNote(reason: string): string {
  const rest = reason.replace(/^(holding|strained|tripped)\s*·\s*/i, "");
  return rest.charAt(0).toUpperCase() + rest.slice(1);
}

export function questionStatus(status: string): string {
  const known: Record<string, string> = { OPEN: "Active", DORMANT: "Quiet", CLOSED: "Closed" };
  return known[status] ?? status.charAt(0) + status.slice(1).toLowerCase();
}

/** Timeline entry kinds from the pipeline, said plainly. */
export function timelineKind(kind: string): string {
  const known: Record<string, string> = {
    OPENED: "We started following this",
    TWIST: "A twist",
    MIND_CHANGED: "We changed our mind",
    SURPRISE_TRIGGERED: "A test was triggered",
    CORROBORATED: "Supported by new evidence",
  };
  return known[kind] ?? kind.replaceAll("_", " ").toLowerCase();
}

const dayFormat = new Intl.DateTimeFormat(site.locale, {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: site.timeZone,
});
const shortDayFormat = new Intl.DateTimeFormat(site.locale, {
  day: "numeric",
  month: "short",
  timeZone: site.timeZone,
});
const longDayFormat = new Intl.DateTimeFormat(site.locale, {
  weekday: "long",
  day: "numeric",
  month: "long",
  year: "numeric",
  timeZone: site.timeZone,
});

/** 28 Nov 2026, in India time. Accepts a full ISO time or a bare YYYY-MM-DD date. */
export function formatDay(iso: string): string {
  return dayFormat.format(toDate(iso));
}

/** 28 Nov, in India time. */
export function formatShortDay(iso: string): string {
  return shortDayFormat.format(toDate(iso));
}

/** Saturday 28 November 2026, in India time. */
export function formatLongDay(iso: string): string {
  return longDayFormat.format(toDate(iso));
}

function toDate(iso: string): Date {
  // A bare date means that calendar day in India, not midnight UTC (which could show the day before).
  return /^\d{4}-\d{2}-\d{2}$/.test(iso) ? new Date(`${iso}T12:00:00+05:30`) : new Date(iso);
}

/** "No. 001": the daily issue's number, as on the masthead. */
export function issueName(number: number): string {
  return `No. ${String(number).padStart(3, "0")}`;
}

/** The permanent reference, written for readers: GP·001·01 → GP-001-01. */
export function readableReference(reference: string): string {
  return reference.replaceAll("·", "-");
}

/** Story number within its edition: GP·001·02 → 2. */
export function storyNumber(reference: string): number {
  return Number(reference.split("·")[2] ?? "0");
}

/** Splits our prose on its [n] citation marks so a page can render each mark as a reference pill. */
export function splitCitations(text: string): Array<{ text: string } | { ref: number }> {
  const parts: Array<{ text: string } | { ref: number }> = [];
  for (const piece of text.split(/(\[\d+\])/)) {
    const match = /^\[(\d+)\]$/.exec(piece);
    if (match?.[1] !== undefined) parts.push({ ref: Number(match[1]) });
    else if (piece !== "") parts.push({ text: piece });
  }
  return parts;
}

export type CitedPiece = { text: string } | { word: string; refs: number[]; after: string };

/**
 * Our prose with each run of [n] marks glued to the word before it and the punctuation after it,
 * so a citation never wraps onto a line of its own ("snaps [1][2]." stays together).
 */
export function glueCitations(text: string): CitedPiece[] {
  const parts = splitCitations(text);
  const out: CitedPiece[] = [];
  for (let i = 0; i < parts.length; i++) {
    const part = parts[i];
    if (part === undefined || !("ref" in part)) {
      if (part !== undefined) out.push({ text: part.text });
      continue;
    }
    const refs: number[] = [];
    while (i < parts.length) {
      const p = parts[i];
      if (p === undefined || !("ref" in p)) break;
      refs.push(p.ref);
      i++;
    }
    const prev = out.at(-1);
    let word = "";
    if (prev !== undefined && "text" in prev) {
      const m = /(\S+)(\s*)$/.exec(prev.text);
      if (m?.[1] !== undefined) {
        // The space before the marks is dropped: the first mark keeps a small margin instead.
        word = m[1];
        prev.text = prev.text.slice(0, m.index);
        if (prev.text === "") out.pop();
      }
    }
    let after = "";
    const next = parts[i];
    if (next !== undefined && "text" in next) {
      const m = /^[.,;:!?)\u201d\u2019]+/.exec(next.text);
      if (m) {
        after = m[0];
        next.text = next.text.slice(after.length);
      }
    }
    out.push({ word, refs, after });
    i--;
  }
  return out.filter((p) => !("text" in p) || p.text !== "");
}

/** The source numbers a piece of our text cites, in order, each once: "a [2] b [1][2]" → [2, 1]. */
export function citedIn(text: string): number[] {
  return [...new Set(splitCitations(text).flatMap((p) => ("ref" in p ? [p.ref] : [])))];
}

/** Removes the [n] marks, for places like meta descriptions and feeds where pills cannot be drawn. */
export function stripCitations(text: string): string {
  return text
    .replace(/\s*\[\d+\]/g, "")
    .replace(/\s+([.,;:])/g, "$1")
    .trim();
}

/** "1 source", "3 sources" */
export function count(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`;
}

/** The three speeds of the home page, said the same way everywhere. */
export const speeds = {
  fast: { title: "What’s new", pace: "A minute", minutes: 1, mark: "1′", anchor: "new" },
  slow: { title: "Worth the time", pace: "Ten minutes", minutes: 10, mark: "10′", anchor: "slow" },
  deep: { title: "All the way down", pace: "Twenty minutes", minutes: 20, mark: "20′", anchor: "deep" },
} as const;

/** Questions are followed for months, so their mark is a word where the speeds have minutes. */
export const questionsMark = "months";

/** The line in the masthead beside the date. */
export const motto = "Sorted by how long you have.";

/** The cover: the day as one sentence, a headline from each speed after its time. */
export const coverWords = {
  margin: "Today, in three sittings",
  fast: "In a minute,",
  slow: "In ten,",
  deep: "In twenty,",
} as const;

/** Above What's new on the home page: what many outlets carried, and what only one had. */
export const carriedWords = {
  most: "Most carried",
  mostNote: "How many of the sources we read carried each one",
  one: "Only one of our sources had it",
  oneNote: "Reported by just one of the sources we read, newest first",
  /** After the lead source: the rest of the sources that carried an item (n is the total). */
  others: (n: number) => (n === 2 ? "and one other" : "and others"),
  /** The pipeline stops adding sources to an item at 12, so 12 means "12 or more". */
  carriedCount: (n: number) => (n >= 12 ? "12+" : String(n)),
} as const;

/** Questions we follow on the home page. */
export const questionWords = {
  alone: "Standing alone, for now",
  moved: "Moved today",
  newLink: "new",
  others: "Also connected",
} as const;

/** The last line of every page. */
export function closingLine(issue: string, day: string): string {
  return `That is ${issue}, for ${day}.`;
}

/** Story numbers in an issue, as in a book's front matter: 1 → i, 4 → iv. */
export function roman(n: number): string {
  const steps: Array<[number, string]> = [
    [1000, "m"],
    [900, "cm"],
    [500, "d"],
    [400, "cd"],
    [100, "c"],
    [90, "xc"],
    [50, "l"],
    [40, "xl"],
    [10, "x"],
    [9, "ix"],
    [5, "v"],
    [4, "iv"],
    [1, "i"],
  ];
  let out = "";
  let rest = Math.max(0, Math.floor(n));
  for (const [value, letters] of steps) {
    while (rest >= value) {
      out += letters;
      rest -= value;
    }
  }
  return out;
}
export type Speed = keyof typeof speeds;

/** What each section of the home page holds, in one sentence under its title. */
export const speedIntros = {
  fast: "Short items from the last 72 hours, each in a line, each linked to where it came from.",
  slow: "Long pieces worth an evening, opened with the writer’s own first lines, and papers nobody covered.",
  deep: "Our own stories: one claim each, the words it rests on, and the test that would prove it wrong.",
} as const;

/** Under "Questions we follow" on the home page. */
export const questionsIntro =
  "Questions we follow for months, entry by entry. A line joins two when a source shows one bears on the other.";

/** Common first words that read on after "We are wrong if" in lower case. Anything else (a name,
 * "Commerce", "Singapore") keeps its capital, since we cannot tell a proper noun from text alone. */
const LOWER_STARTS = new Set(
  "a an the any no more less fewer either neither if when by within over under after before one two three at in on its their this these those another".split(
    " ",
  ),
);

/** A condition as it reads after "We are wrong if", without a closing full stop. */
export function afterWrongIf(condition: string): string {
  const text = condition.trim().replace(/\.$/, "");
  const first = text.split(/\s/)[0] ?? "";
  return LOWER_STARTS.has(first.toLowerCase()) ? first.toLowerCase() + text.slice(first.length) : text;
}

/** CSS class for a kind of source: p-inst, p-res or p-ind (sets the wash and the mark's ink). */
export function sourceTone(kind: ProvenanceKind): string {
  return `p-${sourceKinds[kind].wash}`;
}

/** CSS class for a test state: s-ok, s-warn or s-bad. */
export function stateTone(status: TripwireStatus): string {
  return `s-${testStates[status].tone}`;
}

/** "Open since 28 Nov · 1 entry · Last moved 4 Dec", or "… · No entries yet". */
export function questionMeta(thread: { started_at: string; nodes: Array<{ event_date: string }> }): string {
  const n = thread.nodes.length;
  const last = thread.nodes
    .map((x) => x.event_date)
    .sort()
    .at(-1);
  return [
    thread.started_at ? `Open since ${formatShortDay(thread.started_at)}` : "Open",
    n === 0 ? "No entries yet" : count(n, "entry", "entries"),
    last ? `Last moved ${formatShortDay(last)}` : "",
  ]
    .filter(Boolean)
    .join(" · ");
}
