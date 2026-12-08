// Charts drawn only from numbers the pipeline found in a source. Pure: values in, shapes out.
// - A story's figure: one value is a big stat, two or more are labelled bars.
// - A topic's long view: the line coordinates of the pipeline's own World Bank chart, redrawn in the
//   site's style beside the table of real values. The pipeline's SVG is never inserted as HTML; only
//   numbers are read out of it, and if it does not parse, the page shows the table alone.
import type { FigureItem, GuideVisual } from "./schema.ts";

export type StoryChart =
  | { kind: "stat"; value: string; unit: string; title: string; label: string; caption: string }
  | {
      kind: "bars";
      title: string;
      unit: string;
      caption: string;
      /** The scale's top: 100 for percentages, otherwise a little above the largest value. */
      top: number;
      bars: Array<{ label: string; value: string; share: number }>;
    };

/** 72 → "72", 3.2 → "3.2": no trailing zeros, no rounding beyond what the source said. */
export function formatValue(n: number): string {
  return String(Number(n.toPrecision(12)));
}

/**
 * The pipeline's caption is often "<what the chart shows> · <source> [n]". When its first part only
 * repeats the chart's title or label, keep the rest, so the source is not buried under a repeat.
 */
export function captionSource(caption: string, title: string, label: string): string {
  const parts = caption.split(" · ");
  const norm = (x: string) => x.trim().toLowerCase();
  const first = norm(parts[0] ?? "");
  const repeats =
    first !== "" &&
    [title, label].some((t) => t !== "" && (norm(t).startsWith(first) || first.startsWith(norm(t))));
  return repeats && parts.length > 1 ? parts.slice(1).join(" · ") : caption;
}

export function storyChart(figure: FigureItem | null): StoryChart | null {
  const points = figure?.points ?? [];
  if (figure === null || points.length === 0) return null;
  const unit = figure.unit ?? "";
  const title = figure.title ?? "";
  const first = points[0];
  if (points.length === 1 && first !== undefined) {
    return {
      kind: "stat",
      value: formatValue(first.value),
      unit,
      title,
      label: first.label,
      caption: captionSource(figure.caption, title, first.label),
    };
  }
  // Negative values cannot be drawn as bars from zero honestly, so the chart is left out.
  if (points.some((p) => p.value < 0)) return null;
  const max = Math.max(...points.map((p) => p.value));
  const top = unit === "%" ? 100 : max * 1.1 || 1;
  return {
    kind: "bars",
    title,
    unit,
    caption: captionSource(figure.caption, title, ""),
    top,
    bars: points.map((p) => ({
      label: p.label,
      value: formatValue(p.value),
      share: Math.round((1000 * p.value) / top) / 10,
    })),
  };
}

export interface LongView {
  title: string;
  unit: string;
  sourceUrl: string;
  provider: string;
  firstYear: string;
  lastYear: string;
  /** One polyline per row of the table, in the pipeline's 380×136 drawing space. */
  lines: Array<{ points: string; endX: number; endY: number }>;
  rows: Array<{
    name: string;
    baseline: string;
    baselineYear: string;
    latest: string;
    latestYear: string;
    delta: number | null;
  }>;
}

/** The numbers out of `<path d="M10.0,24.0 L28.3,24.0 …">`: nothing else is read. */
function polylines(svg: string): Array<Array<[number, number]>> {
  const out: Array<Array<[number, number]>> = [];
  for (const m of svg.matchAll(/<path d="(M[\d.,\sL]+)"/g)) {
    const pts = [...(m[1] ?? "").matchAll(/(\d+(?:\.\d+)?),(\d+(?:\.\d+)?)/g)].map(
      (p) => [Number(p[1]), Number(p[2])] as [number, number],
    );
    if (pts.length >= 2 && pts.every(([x, y]) => x >= 0 && x <= 380 && y >= 0 && y <= 136)) out.push(pts);
  }
  return out;
}

export function longView(visual: GuideVisual): LongView {
  const years = [...visual.svg.matchAll(/>(\d{4})<\/text>/g)].map((m) => m[1] ?? "");
  const rows = visual.scoreboard.map((r) => {
    const latestYear = /\((\d{4})\)\s*$/.exec(r.latest)?.[1] ?? "";
    const baselineYear = /\((\d{4})\)\s*$/.exec(r.baseline)?.[1] ?? "";
    return {
      name: r.label.split(" · ")[0] ?? r.label,
      baseline: r.baseline.split(" ")[0] ?? r.baseline,
      baselineYear,
      latest: r.latest.split(" ")[0] ?? r.latest,
      latestYear,
      delta: r.delta ?? null,
    };
  });
  const parsed = polylines(visual.svg);
  // Draw the lines only when there is exactly one per row, so a line can never be read as the
  // wrong country.
  const lines =
    parsed.length === rows.length
      ? parsed.map((pts) => {
          const last = pts.at(-1) ?? [0, 0];
          return { points: pts.map(([x, y]) => `${x},${y}`).join(" "), endX: last[0], endY: last[1] };
        })
      : [];
  return {
    title: visual.title,
    unit: visual.unit,
    sourceUrl: visual.source_url,
    provider: visual.provider,
    firstYear: years[0] ?? "",
    lastYear: years.at(-1) ?? "",
    lines,
    rows,
  };
}
