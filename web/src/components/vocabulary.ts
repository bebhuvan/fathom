// Every word, glyph and colour class a reader sees, in one place, so every page says things the
// same way. The words follow docs/plain-language.md: change a label here, not in a page.
import { site } from "../site.config.ts";
import type { ClassCode, ProvenanceKind, TripwireStatus } from "../data/schema.ts";

/** Reader names for the pipeline's subject codes. The codes stay in the code and in addresses. */
export const subjects: Record<ClassCode, string> = {
  EC: "Economy & markets",
  GP: "Geopolitics",
  AI: "AI & computing",
  EN: "Energy & minerals",
  SC: "Science",
  HI: "History & institutions",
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
  research: { glyph: "▲", wash: "res", singular: "research paper", plural: "research" },
  analyst: { glyph: "◆", wash: "ind", singular: "analyst", plural: "analysts" },
  writer: { glyph: "●", wash: "ind", singular: "independent writer", plural: "independent writers" },
  essayist: { glyph: "○", wash: "ind", singular: "essayist", plural: "essayists" },
};
export const sourceKindOrder: ProvenanceKind[] = ["institution", "research", "analyst", "writer", "essayist"];

/** How to read the page, said once wherever quotes appear. */
export const typeKey = "Our words are in plain type. Writers’ own words are in italics, highlighted.";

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

/**
 * How much other writing we found on a piece of research: the similarity (0 to 1) between it and
 * the closest blog post in the same day's reading. The bands are a reading aid; the score is shown too.
 */
export function coverage(similarity: number): string {
  if (similarity < 0.35) return "Barely covered elsewhere";
  if (similarity < 0.6) return "Some coverage elsewhere";
  return "Widely covered";
}

/** Today's log: why an item is there. */
export const logKinds: Record<"CONVERGED" | "SILENT_PRIMARY" | "SIGNAL_DISPATCH", string> = {
  CONVERGED: "Several sources",
  SILENT_PRIMARY: "Primary source, little coverage",
  SIGNAL_DISPATCH: "Early signal",
};

const dayFormat = new Intl.DateTimeFormat(site.locale, {
  day: "numeric",
  month: "short",
  year: "numeric",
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

/** Saturday 28 November 2026, in India time. */
export function formatLongDay(iso: string): string {
  return longDayFormat.format(toDate(iso));
}

function toDate(iso: string): Date {
  // A bare date means that calendar day in India, not midnight UTC (which could show the day before).
  return /^\d{4}-\d{2}-\d{2}$/.test(iso) ? new Date(`${iso}T12:00:00+05:30`) : new Date(iso);
}

/** "Edition 1" */
export function editionName(number: number): string {
  return `Edition ${number}`;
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
