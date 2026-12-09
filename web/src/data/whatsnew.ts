// What's new: the 72-hour strip (one square per item, placed by when it came in) and the river of
// items grouped by day. Pure: values in, values out. Times are India time, as the page says.
import type { ClassCode, StreamEntry } from "./schema.ts";

const IST_OFFSET_MS = (5 * 60 + 30) * 60 * 1000;
const HOUR = 3600 * 1000;

/** The calendar day in India for an ISO time, as YYYY-MM-DD. */
export function indiaDay(iso: string): string {
  return new Date(Date.parse(iso) + IST_OFFSET_MS).toISOString().slice(0, 10);
}

/** HH:MM in India for an ISO time. */
export function indiaTime(iso: string): string {
  return new Date(Date.parse(iso) + IST_OFFSET_MS).toISOString().slice(11, 16);
}

/** Newest first. */
export function newestFirst(entries: StreamEntry[]): StreamEntry[] {
  return entries.slice().sort((a, b) => b.published_at.localeCompare(a.published_at));
}

export interface Day {
  /** YYYY-MM-DD in India. */
  day: string;
  entries: StreamEntry[];
}

/** Items newest first, grouped by their day in India. */
export function byDay(entries: StreamEntry[]): Day[] {
  const days: Day[] = [];
  for (const entry of newestFirst(entries)) {
    const day = indiaDay(entry.published_at);
    const last = days.at(-1);
    if (last?.day === day) last.entries.push(entry);
    else days.push({ day, entries: [entry] });
  }
  return days;
}

export const PULSE = { width: 430, height: 92, base: 66, cell: 9, hours: 84, slotHours: 3 } as const;

export interface PulseMark {
  x: number;
  y: number;
  subject: ClassCode;
  entry: StreamEntry;
}

export interface PulseDay {
  x: number;
  /** Three-letter weekday: Wed. */
  label: string;
}

export interface Pulse {
  marks: PulseMark[];
  days: PulseDay[];
  /** Items older than the strip's window are not drawn; the strip says so in its caption. */
  left: number;
}

const WEEKDAY = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

/**
 * The strip covers the 84 hours up to `now`, in 3-hour slots. Each item is a square in its slot,
 * stacked when several came in during the same slot. Day lines fall on midnight in India.
 */
export function pulse(entries: StreamEntry[], now: string): Pulse {
  const { width, base, cell, hours, slotHours } = PULSE;
  const end = Date.parse(now);
  const start = end - hours * HOUR;
  const slots = hours / slotHours;
  const stacks = new Map<number, number>();
  const marks: PulseMark[] = [];
  let left = 0;
  for (const entry of entries.slice().sort((a, b) => a.published_at.localeCompare(b.published_at))) {
    const t = Date.parse(entry.published_at);
    if (t < start || t > end) {
      left += 1;
      continue;
    }
    const k = Math.min(slots - 1, Math.floor((t - start) / (slotHours * HOUR)));
    const n = stacks.get(k) ?? 0;
    stacks.set(k, n + 1);
    const cx = 4 + ((width - 8) * (k + 0.5)) / slots;
    marks.push({
      x: Math.round((cx - cell / 2) * 10) / 10,
      y: base - (n + 1) * (cell + 2),
      subject: entry.catalogue_class,
      entry,
    });
  }
  const days: PulseDay[] = [];
  // Midnights in India inside the window.
  const firstMidnight = Math.ceil((start + IST_OFFSET_MS) / (24 * HOUR)) * 24 * HOUR - IST_OFFSET_MS;
  for (let d = firstMidnight; d < end; d += 24 * HOUR) {
    const x = 4 + ((width - 8) * (d - start)) / (hours * HOUR);
    days.push({ x: Math.round(x * 10) / 10, label: WEEKDAY[new Date(d + IST_OFFSET_MS).getUTCDay()] ?? "" });
  }
  return { marks, days, left };
}

/**
 * The items the most outlets carried, most first (newer first on a tie). An item counts only when
 * at least two sources had it, so a quiet day shows fewer rather than padding the list.
 */
export function mostCarried(entries: StreamEntry[], n: number): StreamEntry[] {
  return newestFirst(entries)
    .filter((e) => e.source_count >= 2)
    .sort((a, b) => b.source_count - a.source_count)
    .slice(0, n);
}

/** Items only one source had, newest first: the reports nobody else picked up. */
export function singleSource(entries: StreamEntry[], n: number): StreamEntry[] {
  return newestFirst(entries)
    .filter((e) => e.source_count <= 1 && e.related_links.length === 0)
    .slice(0, n);
}

export interface Tick {
  /** Left edge as a percentage of the strip's width, 0–100. */
  x: number;
  /** Height in px: taller when more sources carried the item. */
  h: number;
  subject: ClassCode;
}

export interface Ticks {
  ticks: Tick[];
  /** Midnights in India inside the window, as a percentage of the width, with the day's name. */
  days: Array<{ x: number; label: string }>;
  /** The weekday the window opens on. */
  start: string;
}

export const TICKS = { hours: 72, base: 10, perSource: 5, max: 64 } as const;

/**
 * The home page's three-day strip: one thin tick per item, placed by when it came in, its height
 * growing with how many sources carried it. Items older than the window are left out.
 */
export function ticks(entries: StreamEntry[], now: string): Ticks {
  const end = Date.parse(now);
  const span = TICKS.hours * HOUR;
  const start = end - span;
  const pct = (t: number) => Math.round(Math.min(99.7, Math.max(0, ((t - start) / span) * 100)) * 10) / 10;
  const out: Tick[] = [];
  for (const entry of entries) {
    const t = Date.parse(entry.published_at);
    if (t < start || t > end) continue;
    out.push({
      x: pct(t),
      h: Math.min(TICKS.max, TICKS.base + Math.max(1, entry.source_count) * TICKS.perSource),
      subject: entry.catalogue_class,
    });
  }
  const days: Ticks["days"] = [];
  const firstMidnight = Math.ceil((start + IST_OFFSET_MS) / (24 * HOUR)) * 24 * HOUR - IST_OFFSET_MS;
  for (let d = firstMidnight; d < end; d += 24 * HOUR) {
    days.push({ x: pct(d), label: WEEKDAY[new Date(d + IST_OFFSET_MS).getUTCDay()] ?? "" });
  }
  return { ticks: out, days, start: WEEKDAY[new Date(start + IST_OFFSET_MS).getUTCDay()] ?? "" };
}

const WEEKDAY_LONG = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];

/**
 * The part of the day an item came in, said the way a reader would, relative to `now` (both in
 * India time): "Overnight" (midnight to 5am today), "This morning", "This afternoon", "This
 * evening"; "Yesterday evening" or "Yesterday"; older days by name.
 */
export function partOfDay(iso: string, now: string): string {
  const day = indiaDay(iso);
  const today = indiaDay(now);
  const hour = Number(indiaTime(iso).slice(0, 2));
  if (day === today) {
    if (hour < 5) return "Overnight";
    if (hour < 12) return "This morning";
    if (hour < 17) return "This afternoon";
    return "This evening";
  }
  const yesterday = indiaDay(new Date(Date.parse(now) - 24 * HOUR).toISOString());
  if (day === yesterday) return hour >= 17 ? "Yesterday evening" : "Yesterday";
  return WEEKDAY_LONG[new Date(`${day}T12:00:00+05:30`).getUTCDay()] ?? day;
}

export interface Part {
  label: string;
  entries: StreamEntry[];
}

/** Items newest first, grouped by `partOfDay`. */
export function byPartOfDay(entries: StreamEntry[], now: string): Part[] {
  const parts: Part[] = [];
  for (const entry of newestFirst(entries)) {
    const label = partOfDay(entry.published_at, now);
    const last = parts.at(-1);
    if (last?.label === label) last.entries.push(entry);
    else parts.push({ label, entries: [entry] });
  }
  return parts;
}
