// @ts-check
// Search, in the browser, over /search-index.json (built from what the site publishes; see
// src/data/search.ts). Only the search page loads this file.
//
// Matching is deliberately simple: every word typed must appear somewhere in an item (ignoring case
// and accents); words in the title count more. Results are written with textContent only, never as
// HTML, because the index holds other people's text.

/** @typedef {{kind: string, title: string, text: string, meta: string, url: string, date: string, subject: string | null}} SearchDoc */

/** Lowercase, without accents, so "Modi" finds "modi" and "Gödel" finds "godel". @param {string} s */
export function normalise(s) {
  return s.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();
}

/** @param {string} query */
export function terms(query) {
  return normalise(query)
    .split(/[^\p{L}\p{N}$₹%.-]+/u)
    .map((t) => t.replace(/^[.-]+|[.-]+$/g, ""))
    .filter((t) => t.length > 0);
}

/**
 * Items containing every word of the query, best first.
 * @param {SearchDoc[]} docs @param {string} query @returns {SearchDoc[]}
 */
export function search(docs, query) {
  const words = terms(query);
  if (words.length === 0) return [];
  /** @type {Array<{doc: SearchDoc, score: number}>} */
  const hits = [];
  for (const doc of docs) {
    const title = normalise(doc.title);
    const rest = normalise(`${doc.text} ${doc.meta}`);
    let score = 0;
    for (const w of words) {
      if (title.includes(w)) score += 3;
      else if (rest.includes(w)) score += 1;
      else {
        score = 0;
        break;
      }
    }
    if (score > 0) hits.push({ doc, score });
  }
  hits.sort((a, b) => b.score - a.score || b.doc.date.localeCompare(a.doc.date));
  return hits.map((h) => h.doc);
}

/** A short piece of `text` around the first word found, so the reader sees why it matched. @param {string} text @param {string[]} words */
export function snippet(text, words, size = 220) {
  if (text.length <= size) return text;
  const lower = normalise(text);
  const at = Math.min(...words.map((w) => lower.indexOf(w)).filter((i) => i >= 0), Infinity);
  const start = at === Infinity ? 0 : Math.max(0, at - 60);
  const piece = text.slice(start, start + size).trim();
  return `${start > 0 ? "…" : ""}${piece}${start + size < text.length ? "…" : ""}`;
}

const KINDS = /** @type {Record<string, string>} */ ({
  story: "Story",
  question: "Ongoing question",
  research: "Overlooked research",
  longread: "Long read",
  log: "From the day’s log",
});

if (typeof document !== "undefined") {
  const form = document.querySelector("[data-search]");
  const input = document.querySelector("[data-search-input]");
  const status = document.querySelector("[data-search-status]");
  const list = document.querySelector("[data-search-results]");
  if (
    form instanceof HTMLFormElement &&
    input instanceof HTMLInputElement &&
    status instanceof HTMLElement &&
    list instanceof HTMLOListElement
  ) {
    /** @type {Promise<SearchDoc[]> | null} */
    let index = null;
    const load = () =>
      (index ??= fetch("/search-index.json").then((r) => {
        if (!r.ok) throw new Error(`search index: HTTP ${r.status}`);
        return /** @type {Promise<SearchDoc[]>} */ (r.json());
      }));

    // Each search gets a number; a slower, older one that finishes later must not add its results.
    let latest = 0;
    const run = async () => {
      const mine = ++latest;
      const query = input.value.trim();
      const url = new URL(location.href);
      if (query) url.searchParams.set("q", query);
      else url.searchParams.delete("q");
      history.replaceState(null, "", url);
      list.replaceChildren();
      if (!query) {
        status.textContent = "";
        return;
      }
      let docs;
      try {
        docs = await load();
      } catch (error) {
        if (mine !== latest) return;
        index = null;
        status.textContent = "Search could not load. Check your connection and try again.";
        console.warn(error);
        return;
      }
      if (mine !== latest) return;
      list.replaceChildren();
      const found = search(docs, query);
      const words = terms(query);
      status.textContent =
        found.length === 0
          ? `Nothing found for “${query}”.`
          : `${found.length} ${found.length === 1 ? "result" : "results"} for “${query}”`;
      for (const doc of found.slice(0, 50)) {
        const li = document.createElement("li");
        if (doc.subject) li.className = `c-${doc.subject.toLowerCase()}`;
        const kind = document.createElement("span");
        kind.className = "lab";
        kind.textContent = KINDS[doc.kind] ?? doc.kind;
        const link = document.createElement("a");
        link.href = doc.url;
        link.textContent = doc.title;
        const title = document.createElement("b");
        title.append(link);
        li.append(kind, title);
        if (doc.text) {
          const p = document.createElement("p");
          p.textContent = snippet(doc.text, words);
          li.append(p);
        }
        if (doc.meta) {
          const meta = document.createElement("span");
          meta.className = "mono";
          meta.textContent = doc.meta;
          li.append(meta);
        }
        list.append(li);
      }
    };

    /** @type {ReturnType<typeof setTimeout> | undefined} */
    let timer;
    input.addEventListener("input", () => {
      clearTimeout(timer);
      timer = setTimeout(run, 150);
    });
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      clearTimeout(timer);
      void run();
    });
    const initial = new URL(location.href).searchParams.get("q");
    if (initial) {
      input.value = initial;
      void run();
    }
  }
}
