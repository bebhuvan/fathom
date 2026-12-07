import { test } from "node:test";
import assert from "node:assert/strict";
import type { FigureItem } from "../../src/data/schema.ts";
import { captionSource, formatValue, longView, storyChart } from "../../src/data/charts.ts";

const figure = (points: Array<{ label: string; value: number }>, unit = "%"): FigureItem => ({
  side: "left",
  kind: "bar_compare",
  source_idx: 1,
  title: "A figure",
  unit,
  caption: "From the source.",
  points,
});

test("one number is a stat, several are bars on an honest scale", () => {
  const stat = storyChart(figure([{ label: "Share", value: 72 }]));
  assert.equal(stat?.kind, "stat");
  assert.equal(stat?.kind === "stat" && stat.value, "72");
  const bars = storyChart(
    figure([
      { label: "A", value: 40 },
      { label: "B", value: 20 },
    ]),
  );
  assert.ok(bars?.kind === "bars");
  assert.equal(bars.top, 100);
  assert.deepEqual(
    bars.bars.map((b) => b.share),
    [40, 20],
  );
});

test("no chart when there is nothing honest to draw", () => {
  assert.equal(storyChart(null), null);
  assert.equal(storyChart(figure([])), null);
  assert.equal(
    storyChart(
      figure([
        { label: "A", value: -1 },
        { label: "B", value: 2 },
      ]),
    ),
    null,
  );
});

test("values are written as the source gave them", () => {
  assert.equal(formatValue(3.2), "3.2");
  assert.equal(formatValue(0.1 + 0.2), "0.3");
});

const visual = (svg: string) => ({
  title: "Renewables",
  unit: "%",
  provider: "World Bank",
  source_url: "https://data.worldbank.org/x",
  scoreboard: [
    { label: "India · IN", baseline: "10", latest: "20 (2023)", delta: 10 },
    { label: "China · CN", baseline: "5", latest: "15 (2023)", delta: 10 },
  ],
  svg,
});

test("the long view redraws one line per row, and none if they do not match", () => {
  const two = `<svg><text>2000</text><text>2023</text><path d="M10,100 L370,20"/><path d="M10,120 L370,60"/></svg>`;
  const v = longView(visual(two));
  assert.equal(v.lines.length, 2);
  assert.equal(v.firstYear, "2000");
  assert.equal(v.lastYear, "2023");
  assert.deepEqual(
    v.rows.map((r) => [r.name, r.latest, r.latestYear]),
    [
      ["India", "20", "2023"],
      ["China", "15", "2023"],
    ],
  );
  const one = `<svg><path d="M10,100 L370,20"/></svg>`;
  assert.equal(longView(visual(one)).lines.length, 0);
  assert.equal(longView(visual(`<script>alert(1)</script>`)).lines.length, 0);
});

test("a caption that repeats the chart's title keeps only its source", () => {
  assert.equal(
    captionSource(
      "EU gas storage fill rate at end-September · Federal Reserve FEDS Notes [1]",
      "EU gas storage fill rate at end-September, Sep 2026",
      "",
    ),
    "Federal Reserve FEDS Notes [1]",
  );
  assert.equal(
    captionSource("Fleet share · Funhouse Mirror [1]", "Singapore EV adoption", "New sales"),
    "Fleet share · Funhouse Mirror [1]",
  );
  assert.equal(captionSource("Just a source [2]", "Title", ""), "Just a source [2]");
});
