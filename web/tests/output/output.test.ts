// Checks on the built site in dist/ (run after `astro build`). These are the promises the brief
// makes about every page: metadata for search and sharing, a strict security policy that the
// HTML actually obeys, a small JavaScript budget, and a sitemap and feed that list everything.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile, readdir, stat } from "node:fs/promises";
import { join, relative } from "node:path";
import { site } from "../../src/site.config.ts";

const DIST = new URL("../../dist/", import.meta.url).pathname;
const JS_BUDGET_BYTES = 50 * 1024;
// Two Piazzolla files (roman and italic, with optical sizing) and Instrument Sans: about 183 KB,
// fetched once and then cached for a year and kept by the service worker (DECISIONS.md #45, #46).
const FONT_BUDGET_BYTES = 200 * 1024;

async function walk(dir: string): Promise<string[]> {
  const out: string[] = [];
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) out.push(...(await walk(path)));
    else out.push(path);
  }
  return out;
}

const files = await walk(DIST);
const htmlFiles = files.filter((f) => f.endsWith(".html"));
const pages = await Promise.all(
  htmlFiles.map(async (f) => ({ file: relative(DIST, f), html: await readFile(f, "utf8") })),
);

test("the build produced every page in the design, and none of the retired ones", () => {
  const names = pages.map((p) => p.file);
  for (const page of [
    "index.html",
    "new/index.html",
    "questions/index.html",
    "connections/index.html",
    "tests/index.html",
    "research/index.html",
    "editions/index.html",
    "search/index.html",
    "about/index.html",
    "rss/index.html",
    "404.html",
    "offline/index.html",
  ]) {
    assert.ok(names.includes(page), `missing ${page}`);
  }
  assert.ok(names.some((n) => n.startsWith("stories/")));
  assert.ok(names.some((n) => n.startsWith("topics/")));
  assert.ok(names.some((n) => n.startsWith("questions/") && n !== "questions/index.html"));
  assert.ok(!names.some((n) => /\/log\/index\.html$/.test(n) || n.startsWith("design/")));
});

const ldBlocks = (html: string) =>
  [...html.matchAll(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/g)].map(
    (m) => JSON.parse(m[1] ?? "{}") as Record<string, unknown>,
  );
const ownPath = (file: string) => "/" + file.replace(/index\.html$/, "");
/** A story the pipeline published twice points search engines at the first copy. */
const isRepeat = (file: string, html: string) =>
  file !== "404.html" && !canonicalOf(html).endsWith(ownPath(file));
const titleOf = (html: string) => /<title>([^<]*)<\/title>/.exec(html)?.[1] ?? "";
const canonicalOf = (html: string) => /<link rel="canonical" href="([^"]+)"/.exec(html)?.[1] ?? "";

test("every page has its own title, description and canonical address", () => {
  const description = (h: string) => /<meta name="description" content="([^"]*)"/.exec(h)?.[1] ?? "";
  for (const [what, pick] of [
    ["title", titleOf],
    ["description", description],
    ["canonical", canonicalOf],
  ] as const) {
    const seen = new Map<string, string>();
    for (const { file, html } of pages) {
      if (isRepeat(file, html)) continue;
      const value = pick(html);
      assert.ok(!seen.has(value), `${file} has the same ${what} as ${seen.get(value)}: ${value}`);
      seen.set(value, file);
    }
  }
});

test("canonical addresses match where the page is, except a repeated story's", () => {
  for (const { file, html } of pages) {
    if (!isRepeat(file, html)) continue;
    assert.match(file, /^stories\//, `${file}: canonical ${canonicalOf(html)}`);
    const target = pages.find((p) => canonicalOf(html).endsWith(ownPath(p.file)));
    assert.ok(target && !isRepeat(target.file, target.html), `${file}: canonical goes nowhere`);
    assert.match(html, /This story first ran in/);
  }
});

test("each kind of page has its own social card", async () => {
  const card = (file: string) =>
    /<meta property="og:image" content="[^"]*\/(og[a-z-]*\.png)"/.exec(
      pages.find((p) => p.file === file)?.html ?? "",
    )?.[1];
  const story = pages.find((p) => p.file.startsWith("stories/"))?.file ?? "";
  const question = pages.find((p) => /^questions\/[^/]+\/index\.html$/.test(p.file))?.file ?? "";
  assert.equal(card("index.html"), "og.png");
  assert.equal(card(story), "og-story.png");
  assert.equal(card(question), "og-question.png");
  assert.equal(card("about/index.html"), "og-page.png");
  for (const f of ["og.png", "og-story.png", "og-question.png", "og-page.png"]) await stat(join(DIST, f));
});

test("the home page tells search engines about the site, its search box and its publisher", () => {
  const home = pages.find((p) => p.file === "index.html");
  const graph = (ldBlocks(home?.html ?? "")[0]?.["@graph"] ?? []) as Array<Record<string, unknown>>;
  const site = graph.find((g) => g["@type"] === "WebSite");
  assert.ok(site, "no WebSite");
  assert.equal((site["potentialAction"] as Record<string, unknown>)["@type"], "SearchAction");
  assert.ok(graph.some((g) => g["@type"] === "Organization"));
});

test("inner pages carry a breadcrumb trail that starts at home", () => {
  for (const { file, html } of pages) {
    if (["index.html", "404.html", "offline/index.html"].includes(file)) continue;
    const trail = ldBlocks(html).find((b) => b["@type"] === "BreadcrumbList");
    assert.ok(trail, `${file}: no breadcrumbs`);
    const items = trail["itemListElement"] as Array<{ name: string; position: number }>;
    assert.equal(items[0]?.name, "Home");
    assert.ok(items.length >= 2);
  }
});

for (const { file, html } of pages) {
  test(`${file}: has a title, description, canonical link, social card and one h1`, () => {
    assert.match(html, /<title>[^<]{3,}<\/title>/);
    assert.match(html, /<meta name="description" content="[^"]{20,}"/);
    assert.match(html, /<link rel="canonical" href="https?:\/\/[^"]+"/);
    assert.match(html, /<meta property="og:title" content="[^"]+"/);
    assert.match(html, /<meta property="og:image" content="https?:\/\/[^"]+"/);
    assert.match(html, /<meta name="twitter:card" content="summary_large_image"/);
    assert.equal((html.match(/<h1[\s>]/g) ?? []).length, 1, "exactly one h1");
    assert.match(html, /<html lang="en-IN"/);
  });

  test(`${file}: obeys the Content-Security-Policy (no inline scripts, styles or handlers)`, () => {
    for (const tag of html.match(/<script\b[^>]*>/g) ?? []) {
      assert.ok(
        /\bsrc="\/[^"]+"/.test(tag) || /type="application\/ld\+json"/.test(tag),
        `inline script: ${tag}`,
      );
    }
    assert.doesNotMatch(html, /<style[\s>]/, "inline <style>");
    assert.doesNotMatch(html, /\sstyle="/, "style attribute");
    assert.doesNotMatch(html, /\son[a-z]+="/, "inline event handler");
    assert.doesNotMatch(
      html,
      /(src|href)="(https?:)?\/\/(?!fathom\.invalid)[^"]*\.(js|css)"/,
      "third-party script or style",
    );
  });

  test(`${file}: structured data parses and every link is http(s) or on-site`, () => {
    for (const block of html.matchAll(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/g)) {
      assert.doesNotThrow(() => JSON.parse(block[1] ?? ""));
    }
    for (const href of html.matchAll(/<a [^>]*href="([^"]*)"/g)) {
      const value = href[1] ?? "";
      // mailto: only for our own contact address.
      assert.ok(/^(https?:\/\/|\/|#|mailto:bhuvan@bebhuvan\.com$)/.test(value), `odd link: ${value}`);
    }
  });
}

test("stories are NewsArticle with their sources cited", () => {
  const object = pages.find((p) => p.file.startsWith("stories/"));
  if (object === undefined) throw new Error("no story page");
  const data = ldBlocks(object.html)[0] as { "@type": string; citation: unknown[]; identifier: string };
  assert.equal(data["@type"], "NewsArticle");
  assert.ok(data.citation.length > 0);
  assert.match(data.identifier, /^[A-Z]{2}-\d{3}-\d{2}$/);
});

test("the security headers file sets a strict policy", async () => {
  const headers = await readFile(join(DIST, "_headers"), "utf8");
  const csp = /Content-Security-Policy: (.+)/.exec(headers)?.[1] ?? "";
  assert.match(csp, /default-src 'none'/);
  // The only outside source: Cloudflare Web Analytics' beacon (#51), its file and where it reports.
  assert.match(csp, /script-src 'self' https:\/\/static\.cloudflareinsights\.com\/beacon\.min\.js\/(;|$)/);
  assert.match(csp, /connect-src 'self' https:\/\/cloudflareinsights\.com(;|$)/);
  assert.match(csp, /style-src 'self'(;|$)/);
  assert.match(csp, /frame-ancestors 'none'/);
  assert.doesNotMatch(csp, /unsafe-inline|unsafe-eval|\*/);
  for (const h of [
    "X-Content-Type-Options: nosniff",
    "Referrer-Policy:",
    "Permissions-Policy:",
    "Strict-Transport-Security:",
  ]) {
    assert.ok(headers.includes(h), `missing ${h}`);
  }
});

test(`JavaScript shipped to readers stays under ${JS_BUDGET_BYTES / 1024} KB`, async () => {
  const scripts = files.filter((f) => f.endsWith(".js") && !f.endsWith("/sw.js"));
  let total = 0;
  for (const f of scripts) total += (await stat(f)).size;
  assert.ok(total < JS_BUDGET_BYTES, `${total} bytes of JavaScript`);
});

test("the sitemap lists every indexable page", async () => {
  const sitemap = await readFile(join(DIST, "sitemap.xml"), "utf8");
  for (const { file, html } of pages) {
    if (html.includes('name="robots" content="noindex"') || isRepeat(file, html)) {
      assert.ok(!sitemap.includes(`${ownPath(file)}</loc>`), `sitemap lists ${file}, which it should not`);
      continue;
    }
    const path = "/" + file.replace(/index\.html$/, "");
    assert.ok(sitemap.includes(`${path}</loc>`), `sitemap is missing ${path}`);
  }
});

test("the feed has one entry per story page, and robots.txt points to the sitemap", async () => {
  const feed = await readFile(join(DIST, "feed.xml"), "utf8");
  const objects = pages.filter((p) => p.file.startsWith("stories/") && !isRepeat(p.file, p.html)).length;
  assert.equal((feed.match(/<entry>/g) ?? []).length, Math.min(objects, 50));
  const robots = await readFile(join(DIST, "robots.txt"), "utf8");
  assert.match(robots, /Sitemap: https?:\/\/.+\/sitemap\.xml/);
});

test("the app manifest and icons exist for installing on Android and iOS", async () => {
  const manifest = JSON.parse(await readFile(join(DIST, "manifest.webmanifest"), "utf8")) as {
    name: string;
    display: string;
    icons: Array<{ src: string; sizes: string; purpose: string }>;
  };
  assert.equal(manifest.display, "standalone");
  for (const icon of manifest.icons) await stat(join(DIST, icon.src));
  assert.ok(manifest.icons.some((i) => i.sizes === "512x512" && i.purpose === "maskable"));
  await stat(join(DIST, "icons/apple-touch-icon.png"));
  await stat(join(DIST, "sw.js"));
  await stat(join(DIST, "offline/index.html"));
});

// The plain-language rule (docs/plain-language.md): our own labels (titles, section headings,
// tabs, navigation, status lights, small labels) must not use the retired museum vocabulary. Text
// from the pipeline (headlines, quotes) is not checked, since a real headline may use these words.
const RETIRED = [
  /\bdrawer/i,
  /\baccession/i,
  /\btripwire/i,
  /\btripped\b/i,
  /\bstrained\b/i,
  /\bholding\b/i,
  /\bcolophon/i,
  /\bthread/i,
  /\bobject\b/i,
  /\brare item/i,
  /\bopening line/i,
];
const LABELS =
  /<(title|h2|nav|button)\b[^>]*>([\s\S]*?)<\/\1>|<[^>]+class="(?:lab|tab|state[^"]*|lamp[^"]*|seal[^"]*|go|chip[^"]*|no)"[^>]*>([\s\S]*?)<\//g;
test("our labels use plain words, not the retired museum vocabulary", () => {
  for (const { file, html } of pages) {
    // Strip SVG `<rect><title>...</title></rect>` hover tooltips that quote pipeline Stream lines.
    const uiHtml = html.replace(/<rect\b[^>]*>\s*<title>[\s\S]*?<\/title>\s*<\/rect>/g, "");
    for (const m of uiHtml.matchAll(LABELS)) {
      const text = (m[2] ?? m[3] ?? "").replace(/<[^>]+>/g, " ");
      for (const word of RETIRED) {
        assert.doesNotMatch(text, word, `${file}: label "${text.trim().slice(0, 80)}"`);
      }
    }
  }
});

test("forms may only submit to this site", async () => {
  const headers = await readFile(join(DIST, "_headers"), "utf8");
  assert.match(headers, /form-action 'self'/);
});

test("search: the page, its script and an index of only our own pages", async () => {
  const page = pages.find((p) => p.file === "search/index.html");
  assert.ok(page, "search page missing");
  assert.match(page.html, /<script type="module" src="\/search.js"><\/script>/);
  assert.match(page.html, /<form[^>]+action="\/search\/"[^>]+method="get"/);
  const script = await readFile(join(DIST, "search.js"), "utf8");
  assert.doesNotMatch(
    script,
    /innerHTML|outerHTML|insertAdjacentHTML|document\.write/,
    "results must be text",
  );
  const index = JSON.parse(await readFile(join(DIST, "search-index.json"), "utf8")) as Array<{
    kind: string;
    url: string;
  }>;
  assert.ok(index.length > 0);
  const pagePaths = new Set(pages.map((p) => "/" + p.file.replace(/index\.html$/, "")));
  for (const doc of index) {
    const path = doc.url.split("#")[0] ?? "";
    assert.ok(pagePaths.has(path), `search result points to a page that does not exist: ${doc.url}`);
  }
  for (const doc of index.filter((d) => d.url.includes("#"))) {
    const [path, anchor] = doc.url.split("#");
    const target = pages.find((p) => "/" + p.file.replace(/index\.html$/, "") === path);
    assert.ok(target?.html.includes(`id="${anchor}"`), `no anchor ${doc.url}`);
  }
});

test("the connections map draws one dot per ongoing question", () => {
  const map = pages.find((p) => p.file === "connections/index.html");
  assert.ok(map, "connections page missing");
  const questions = pages.filter((p) => /^questions\/[^/]+\/index\.html$/.test(p.file)).length;
  assert.equal((map.html.match(/<circle class="ring-dot[ "]/g) ?? []).length, questions);
});

test("every page states the licence, and About names who makes Fathom with no placeholders left", async () => {
  for (const { file, html } of pages) {
    assert.match(
      html,
      /<a [^>]*href="https:\/\/creativecommons\.org\/licenses\/by-sa\/4\.0\/"[^>]*rel="license"/,
      file,
    );
  }
  const about = pages.find((p) => p.file === "about/index.html")?.html ?? "";
  assert.doesNotMatch(about, /\[[A-Z][A-Z ,]{6,}\]/, "a bracketed placeholder is still on About");
  assert.match(about, /mailto:bhuvan@bebhuvan\.com/);
  assert.match(about, /keep\s+their copyright/);
  const feed = await readFile(join(DIST, "feed.xml"), "utf8");
  assert.match(feed, /<rights>[^<]*CC BY-SA 4\.0/);
});

test("items behind “Show all” keep their layout when shown (no display value forced on them)", async () => {
  const dir = join(DIST, "_astro");
  const sheets = (await readdir(dir)).filter((f) => f.endsWith(".css"));
  assert.ok(sheets.length > 0);
  for (const f of sheets) {
    const css = await readFile(join(dir, f), "utf8");
    assert.doesNotMatch(css, /\.extra\s*\{\s*display:\s*(block|flex|grid)/, f);
  }
});

test("the fonts stay within their budget", async () => {
  const fonts = files.filter((f) => f.endsWith(".woff2"));
  assert.ok(fonts.length > 0);
  let total = 0;
  for (const f of fonts) total += (await stat(f)).size;
  assert.ok(
    total <= FONT_BUDGET_BYTES,
    `fonts are ${total} bytes, over the ${FONT_BUDGET_BYTES}-byte budget`,
  );
});

test("the speed marks keep the minute mark in its own span, pulled to its digit", async () => {
  // Piazzolla sets ′ well clear of the digit; TimeMark and .prime close the gap (DECISIONS.md #46).
  const home = await readFile(join(DIST, "index.html"), "utf8");
  for (const n of ["1", "10", "20"]) {
    assert.ok(home.includes(`${n}<span class="prime">′</span>`), `the ${n}′ mark lost its span`);
  }
  const dir = join(DIST, "_astro");
  const css = (
    await Promise.all(
      (await readdir(dir)).filter((f) => f.endsWith(".css")).map((f) => readFile(join(dir, f), "utf8")),
    )
  ).join("");
  assert.match(css, /\.prime\s*\{\s*margin-left:\s*-/);
});

test("the service worker saves fonts in the cache it serves them from", async () => {
  const sw = await readFile(join(DIST, "sw.js"), "utf8");
  // Fonts are answered cache-first from ASSETS, so install must put them there, not in PAGES.
  assert.match(sw, /url\.startsWith\("\/fonts\/"\)\) await assetCache\.put\(url, response\)/);
  assert.match(sw, /startsWith\("\/fonts\/"\)\)\s*\{\s*event\.respondWith\(cacheFirst\(request\)\)/);
  for (const m of sw.matchAll(/"(\/fonts\/[^"]+)"/g)) {
    assert.ok(
      files.some((f) => f.endsWith(m[1]!)),
      `${m[1]} is precached but not built`,
    );
  }
});

test("every page's footer links to the four sections, so a phone reader can reach them", () => {
  for (const { file, html } of pages) {
    const foot = html.slice(html.indexOf('<footer class="site-foot"'));
    if (!html.includes('<footer class="site-foot"')) continue;
    for (const href of ["/new/", "/questions/", "/tests/", "/research/"]) {
      assert.ok(foot.includes(`href="${href}"`), `${file}: footer has no link to ${href}`);
    }
  }
});

/** WCAG contrast of two #rrggbb colours. */
function contrast(a: string, b: string): number {
  const lum = (hex: string) => {
    const [r, g, bl] = [1, 3, 5].map((i) => {
      const c = parseInt(hex.slice(i, i + 2), 16) / 255;
      return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r! + 0.7152 * g! + 0.0722 * bl!;
  };
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
  return (hi! + 0.05) / (lo! + 0.05);
}

test("every colour used for text reads at 4.5:1 on its paper, light and dark", async () => {
  const dir = join(DIST, "_astro");
  const css = (
    await Promise.all(
      (await readdir(dir)).filter((f) => f.endsWith(".css")).map((f) => readFile(join(dir, f), "utf8")),
    )
  ).join("\n");
  const block = (start: number) => css.slice(css.indexOf("{", start) + 1, css.indexOf("}", start));
  const light = block(css.indexOf(":root"));
  const darkAt = css.search(/prefers-color-scheme:\s*dark/);
  assert.ok(darkAt > 0, "no dark tokens found");
  const dark = block(css.indexOf(":root", darkAt));
  // Minified CSS may shorten #ffffff to #fff.
  const token = (b: string, name: string) => {
    const hex = new RegExp(`${name}:\\s*#([0-9a-f]{6}|[0-9a-f]{3})\\b`, "i").exec(b)?.[1];
    if (hex === undefined) return undefined;
    return `#${hex.length === 3 ? [...hex].map((c) => c + c).join("") : hex}`;
  };
  for (const [mode, b] of [
    ["light", light],
    ["dark", dark],
  ] as const) {
    const paper = token(b, "--paper");
    assert.ok(paper, `${mode}: no --paper`);
    assert.ok(token(b, "--mute"), `${mode}: no --mute found; the test would check nothing`);
    for (const name of ["--ink", "--ink2", "--ink3", "--mute", "--warn", "--bad", "--accent-ink"]) {
      const ink = token(b, name);
      if (ink === undefined) continue; // not overridden in this mode, or not a plain colour
      assert.ok(
        contrast(ink, paper!) >= 4.5,
        `${mode} ${name} ${ink} on ${paper} is ${contrast(ink, paper!).toFixed(2)}:1`,
      );
    }
  }
});

test("the home page does not repeat an item from Widely reported in the timeline below", () => {
  const home = pages.find((p) => p.file === "index.html")!.html;
  const start = home.indexOf('class="carried"');
  const end = home.indexOf('class="rail"');
  assert.ok(start > 0 && end > start, "Widely reported comes before the timeline");
  const carried = home.slice(start, end);
  const above = [...carried.matchAll(/class="carried(?:-lead-h|-hl)" href="([^"]+)"/g)].map((m) => m[1]);
  assert.ok(above.length > 0, "Widely reported lists items");
  const below = [...home.slice(end).matchAll(/class="rail-h" href="([^"]+)"/g)].map((m) => m[1]);
  assert.ok(below.length > 0, "the timeline lists items");
  for (const url of above) assert.ok(!below.includes(url), `${url} is listed twice`);
});

test("the home page index leads with one item from each speed and never a thank-you line", () => {
  const home = pages.find((p) => p.file === "index.html")!.html;
  const index = home.slice(
    home.indexOf('class="mast-index"'),
    home.indexOf("</nav>", home.indexOf('class="mast-index"')),
  );
  for (const tone of ["mi-fast", "mi-slow", "mi-deep", "mi-months"])
    assert.match(index, new RegExp(`class="mi ${tone}`));
  const lead = home.slice(home.indexOf('class="read-wide"'), home.indexOf('class="read-wide"') + 2000);
  assert.doesNotMatch(lead, /Many thanks|Thanks to/i);
});

test("the three-day strip draws a tick per recent item, positions as attributes, no inline styles", () => {
  const home = pages.find((p) => p.file === "index.html")!.html;
  const strip = home.slice(
    home.indexOf('class="ticks"'),
    home.indexOf("</figure>", home.indexOf('class="ticks"')),
  );
  assert.ok((strip.match(/class="ticks-k /g) ?? []).length > 0, "the strip has ticks");
  assert.doesNotMatch(strip, /style=/);
});

test("read-later links go to Readwise's documented save address, with the piece's address encoded", () => {
  const home = pages.find((p) => p.file === "index.html")!.html;
  const links = [...home.matchAll(/<p class="later"><a href="([^"]+)"/g)].map((m) => m[1]!);
  assert.ok(links.length > 0);
  for (const href of links) {
    assert.match(href, /^https:\/\/wise\.readwise\.io\/save\?url=https?%3A%2F%2F/);
  }
});

test("the phone bar's links on the home page each have a name for screen readers", () => {
  const home = pages.find((p) => p.file === "index.html")!.html;
  const bar = home.slice(
    home.indexOf('class="speedbar'),
    home.indexOf("</nav>", home.indexOf('class="speedbar')),
  );
  const links = [...bar.matchAll(/<a href="#[^"]+"[^>]*>(.*?)<\/a>/gs)].map((m) => m[1]!);
  assert.equal(links.length, 4);
  for (const inner of links) assert.match(inner, /class="sb-word">[^<]+</);
});

test("every topic chart the pipeline drew keeps its lines", async () => {
  const guides = JSON.parse(await readFile(join(site.dataDir, "field_guides.json"), "utf8")) as {
    field_guides: Array<{ slug: string; visuals: Array<{ svg: string }> }>;
  };
  const drawn = guides.field_guides.filter((g) => g.visuals.some((v) => v.svg.includes('<path d="M')));
  assert.ok(drawn.length > 0, "no drawn charts in the data to check");
  for (const g of drawn) {
    const page = pages.find((p) => p.file === `topics/${g.slug}/index.html`);
    assert.ok(page, `missing topics/${g.slug}`);
    assert.match(page.html, /<polyline class="lv-line" points="\d/, `topics/${g.slug} lost its chart lines`);
  }
});
