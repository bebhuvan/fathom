// The one place for the publication's name and address. The name is not final
// (see ../docs/naming-round-2.md): changing it here changes every page, feed and the app manifest.
export const site = {
  name: "Pry",
  /** Shown under the name in search results, feeds and the installed app. */
  tagline: "India and the world, read at the source",
  description:
    "A daily paper on India and the world: the economy, geopolitics and the slow shifts beneath them, read from central banks, research and independent writers. Every story names its writers and says in advance what would prove it wrong.",
  /**
   * The public address, used for canonical links, the sitemap and the feed. It must be set before
   * the first deploy (the domain depends on the final name). Override with SITE_URL when building.
   */
  url: process.env["SITE_URL"] ?? "https://pry.bebhuvan.com",
  /** Who makes Fathom, and how to reach them. Shown on About and in the footer. */
  owner: { name: "Bhuvan", url: "https://bebhuvan.com", email: "bhuvan@bebhuvan.com" },
  /** Open-source repository for the pipeline and site (MIT licensed). */
  repo: {
    url: "https://github.com/bebhuvan/fathom",
    label: "GitHub",
    licence: "MIT",
  },
  /**
   * Fathom's own words and data (stories, summaries, questions, tests). Quoted and linked material
   * stays with its owners. DECISIONS.md #32.
   */
  licence: {
    name: "CC BY-SA 4.0",
    url: "https://creativecommons.org/licenses/by-sa/4.0/",
  },
  locale: "en-IN",
  timeZone: "Asia/Kolkata",
  /** Where the pipeline writes its output, relative to this folder. Override with FATHOM_DATA_DIR. */
  dataDir: process.env["FATHOM_DATA_DIR"] ?? "../data/site_cache",
} as const;
