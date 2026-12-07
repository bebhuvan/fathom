// @ts-check
// Search, in the browser, over /search-index.json (built from what the site publishes; see
// src/data/search.ts). Only the search page loads this file. Results show the whole text with the
// matching words marked, never cut short.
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

/**
 * `text` cut into pieces, with the pieces that match a query word flagged, so the page can mark them.
 * The whole text is kept: nothing is cut off with an ellipsis.
 * @param {string} text @param {string[]} words @returns {Array<{text: string, hit: boolean}>}
 */
export function highlight(text, words) {
  const lower = normalise(text);
  // normalise() can change a string's length (accents split off), so only mark when it did not.
  if (lower.length !== text.length || words.length === 0) return [{ text, hit: false }];
  /** @type {boolean[]} */
  const marked = Array.from({ length: text.length }, () => false);
  for (const w of words) {
    for (let at = lower.indexOf(w); at >= 0; at = lower.indexOf(w, at + w.length)) {
      for (let i = at; i < at + w.length; i++) marked[i] = true;
    }
  }
  /** @type {Array<{text: string, hit: boolean}>} */
  const out = [];
  for (let i = 0; i < text.length; i++) {
    const last = out.at(-1);
    const hit = marked[i] === true;
    if (last && last.hit === hit) last.text += text[i];
    else out.push({ text: text[i] ?? "", hit });
  }
  return out;
}

const KINDS = /** @type {Record<string, string>} */ ({
  story: "Story",
  question: "Question",
  research: "Paper",
  longread: "Long read",
  log: "What’s new",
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
        const meta = document.createElement("p");
        meta.className = "meta";
        const kind = document.createElement("b");
        kind.textContent = KINDS[doc.kind] ?? doc.kind;
        meta.append(
          kind,
          [doc.meta, doc.date]
            .filter(Boolean)
            .map((m) => ` · ${m}`)
            .join(""),
        );
        const link = document.createElement("a");
        link.href = doc.url;
        link.textContent = doc.title;
        li.append(meta, link);
        if (doc.text) {
          const p = document.createElement("p");
          for (const piece of highlight(doc.text, words)) {
            if (piece.hit) {
              const m = document.createElement("mark");
              m.textContent = piece.text;
              p.append(m);
            } else p.append(piece.text);
          }
          li.append(p);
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
