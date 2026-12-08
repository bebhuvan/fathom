// @ts-check
/// <reference lib="webworker" />
// Service worker. The rule: never show saved data as if it were fresh.
// - Pages: always try the network first. Only when that fails, show the saved copy, marked with
//   data-offline-saved so the page displays "You are offline. This is a copy saved on …".
// - Fingerprinted assets (/_astro/) and fonts never change at a given address, so they are served
//   from the cache when present.
// - Everything else: network first, saved copy only when offline.
const sw = /** @type {ServiceWorkerGlobalScope} */ (/** @type {unknown} */ (self));
const VERSION = "v7";
const PAGES = `fathom-pages-${VERSION}`;
const ASSETS = `fathom-assets-${VERSION}`;
const MAX_PAGES = 40;
const PRECACHE = [
  "/",
  "/offline/",
  "/site.js",
  "/manifest.webmanifest",
  "/fonts/newsreader-latin-opsz-normal.woff2",
  "/fonts/newsreader-latin-opsz-italic.woff2",
  "/fonts/instrument-sans-latin-wght-normal.woff2",
];

sw.addEventListener("install", (event) => {
  event.waitUntil(
    (async () => {
      const cache = await caches.open(PAGES);
      const assetCache = await caches.open(ASSETS);
      const cssUrls = new Set();
      for (const url of PRECACHE) {
        const response = await fetch(url, { cache: "no-cache" });
        if (!response.ok) continue;
        if ((response.headers.get("content-type") ?? "").includes("text/html")) {
          const html = await response.clone().text();
          for (const m of html.matchAll(/<link[^>]+rel="stylesheet"[^>]+href="(\/_astro\/[^"]+\.css)"/g)) {
            if (m[1]) cssUrls.add(m[1]);
          }
        }
        // Fonts are served cache-first from ASSETS (see the fetch handler), so they are saved there.
        if (url.startsWith("/fonts/")) await assetCache.put(url, response);
        else await cache.put(url, stamp(response));
      }
      for (const cssUrl of cssUrls) {
        const cssResp = await fetch(cssUrl, { cache: "no-cache" });
        if (cssResp.ok && (cssResp.headers.get("content-type") ?? "").includes("text/css")) {
          await assetCache.put(cssUrl, cssResp);
        }
      }
      await sw.skipWaiting();
    })(),
  );
});

sw.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      for (const key of await caches.keys()) {
        if (key !== PAGES && key !== ASSETS) await caches.delete(key);
      }
      await sw.clients.claim();
    })(),
  );
});

sw.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== sw.location.origin) return;
  // Search must be fresh or say it failed: the index is never answered from a saved copy.
  if (url.pathname === "/search-index.json") return;
  if (url.pathname.startsWith("/_astro/") || url.pathname.startsWith("/fonts/")) {
    event.respondWith(cacheFirst(request));
  } else {
    event.respondWith(networkFirst(request, request.mode === "navigate"));
  }
});

/** Adds the time it was saved, so an offline copy can say how old it is. @param {Response} response */
function stamp(response) {
  const headers = new Headers(response.headers);
  headers.set("x-fathom-saved-at", new Date().toISOString());
  return new Response(response.clone().body, {
    status: response.status,
    statusText: response.statusText,
    headers,
  });
}

/** @param {Request} request */
async function cacheFirst(request) {
  const cache = await caches.open(ASSETS);
  const hit = await cache.match(request);
  if (hit) return hit;
  const response = await fetch(request);
  const ct = response.headers.get("content-type") ?? "";
  const validAsset = !request.url.endsWith(".css") || ct.includes("text/css");
  if (response.ok && validAsset) await cache.put(request, response.clone());
  return response;
}

/** @param {Request} request @param {boolean} isPage */
async function networkFirst(request, isPage) {
  const cache = await caches.open(PAGES);
  try {
    const response = await fetch(request, { cache: "no-cache" });
    // A shared search link (/search/?q=…) is not saved as a page of its own, so it cannot push saved
    // stories out; offline, it falls back to the saved /search/ page below.
    if (response.ok && new URL(request.url).search === "") {
      await cache.put(request, stamp(response));
      if (isPage) await trim(cache);
    }
    return response;
  } catch {
    const saved = await cache.match(request, { ignoreSearch: true });
    if (saved) return isPage ? markAsSaved(saved) : saved;
    const offline = isPage ? await cache.match("/offline/") : undefined;
    return offline ?? Response.error();
  }
}

/** Marks a saved page so it shows the offline notice with its date. @param {Response} saved */
async function markAsSaved(saved) {
  const when = saved.headers.get("x-fathom-saved-at") ?? "";
  const html = await saved.text();
  const marked = html.replace("<html ", `<html data-offline-saved="${when.replace(/[^0-9TZ:.-]/g, "")}" `);
  return new Response(marked, { status: 200, headers: { "Content-Type": "text/html; charset=utf-8" } });
}

/** @param {Cache} cache */
async function trim(cache) {
  const keys = await cache.keys();
  const pages = keys.filter((k) => !PRECACHE.includes(new URL(k.url).pathname));
  for (const old of pages.slice(0, Math.max(0, pages.length - MAX_PAGES))) await cache.delete(old);
}
