// Checks on the built site in dist/ (run after `astro build`). These are the promises the brief
// makes about every page: metadata for search and sharing, a strict security policy that the
// HTML actually obeys, a small JavaScript budget, and a sitemap and feed that list everything.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile, readdir, stat } from "node:fs/promises";
import { join, relative } from "node:path";

const DIST = new URL("../../dist/", import.meta.url).pathname;
const JS_BUDGET_BYTES = 50 * 1024;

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

test("the build produced the home, story, question and log pages", () => {
  const names = pages.map((p) => p.file);
  assert.ok(names.includes("index.html"));
  assert.ok(names.some((n) => n.startsWith("stories/")));
  assert.ok(names.some((n) => n.startsWith("questions/") && n !== "questions/index.html"));
  assert.ok(names.some((n) => /^editions\/\d{3}\/log\/index\.html$/.test(n)));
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
      assert.ok(/^(https?:\/\/|\/|#)/.test(value), `odd link: ${value}`);
    }
  });
}

test("stories are NewsArticle with their sources cited", () => {
  const object = pages.find((p) => p.file.startsWith("stories/"));
  if (object === undefined) throw new Error("no story page");
  const block = /<script type="application\/ld\+json">([\s\S]*?)<\/script>/.exec(object.html)?.[1] ?? "{}";
  const data = JSON.parse(block) as { "@type": string; citation: unknown[]; identifier: string };
  assert.equal(data["@type"], "NewsArticle");
  assert.ok(data.citation.length > 0);
  assert.match(data.identifier, /^[A-Z]{2}-\d{3}-\d{2}$/);
});

test("the security headers file sets a strict policy", async () => {
  const headers = await readFile(join(DIST, "_headers"), "utf8");
  const csp = /Content-Security-Policy: (.+)/.exec(headers)?.[1] ?? "";
  assert.match(csp, /default-src 'none'/);
  assert.match(csp, /script-src 'self'(;|$)/);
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
    if (html.includes('name="robots" content="noindex"')) continue;
    const path = "/" + file.replace(/index\.html$/, "");
    assert.ok(sitemap.includes(`${path}</loc>`), `sitemap is missing ${path}`);
  }
});

test("the feed has one entry per story page, and robots.txt points to the sitemap", async () => {
  const feed = await readFile(join(DIST, "feed.xml"), "utf8");
  const objects = pages.filter((p) => p.file.startsWith("stories/")).length;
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
    for (const m of html.matchAll(LABELS)) {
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
  assert.equal((map.html.match(/<circle /g) ?? []).length, questions);
});
