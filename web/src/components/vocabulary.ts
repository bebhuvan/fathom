// The fixed words, glyphs and colour classes of the Catalogue grammar, and date formatting.
// Pages and components take their labels from here so every page says things the same way.
import { site } from "../site.config.ts";
import type { ClassCode, ProvenanceKind, TripwireStatus } from "../data/schema.ts";

/** CSS class that sets --c (class field) and --ci (class ink) for a catalogue class. */
export function classTone(code: ClassCode | null): string {
  return code === null ? "c-none" : `c-${code.toLowerCase()}`;
}

interface Provenance {
  glyph: string;
  /** CSS class for the wash under their words: inst (blue), res (gold), ind (pink). */
  wash: "inst" | "res" | "ind";
  singular: string;
  plural: string;
}

export const provenance: Record<ProvenanceKind, Provenance> = {
  institution: { glyph: "■", wash: "inst", singular: "institution", plural: "institutions" },
  research: { glyph: "▲", wash: "res", singular: "research paper", plural: "research" },
  analyst: { glyph: "◆", wash: "ind", singular: "analyst", plural: "analysts" },
  writer: { glyph: "●", wash: "ind", singular: "independent writer", plural: "independent writers" },
  essayist: { glyph: "○", wash: "ind", singular: "essayist", plural: "essayists" },
};

export const provenanceOrder: ProvenanceKind[] = ["institution", "research", "analyst", "writer", "essayist"];

interface WireState {
  label: string;
  /** CSS state class: ok, warn or bad. */
  tone: "ok" | "warn" | "bad";
}

export const wireState: Record<TripwireStatus, WireState> = {
  HOLDING: { label: "Holding", tone: "ok" },
  STRAINED: { label: "Strained", tone: "warn" },
  TRIPPED: { label: "Tripped", tone: "bad" },
};

/** Thread lifecycle words from the pipeline, said plainly. */
export function threadStatusLabel(status: string): string {
  const known: Record<string, string> = { OPEN: "Open", DORMANT: "Quiet", CLOSED: "Closed" };
  return known[status] ?? status.charAt(0) + status.slice(1).toLowerCase();
}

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

/** Two-digit object number from an accession: GP·001·02 → 02. */
export function objectNumber(accession: string): string {
  return accession.split("·")[2] ?? "";
}

/** The pipeline's status reason repeats the state ("Holding · set today"); next to the state, keep only the rest. */
export function reasonAfterState(reason: string, stateLabel: string): string {
  const prefix = `${stateLabel} · `;
  return reason.toLowerCase().startsWith(prefix.toLowerCase()) ? reason.slice(prefix.length) : reason;
}
