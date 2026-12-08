// The one place for the publication's name and address. The name is not final
// (see ../docs/naming-round-2.md): changing it here changes every page, feed and the app manifest.
export const site = {
  name: "Fathom",
  /** Shown under the name in search results, feeds and the installed app. */
  tagline: "India and the world, from the primary record and the best independent writers",
  description:
    "A daily, slow edition on India and the world: economics, geopolitics and structural shifts, read from central banks, research papers and independent writers. Every story is kept as a thread with a memory, credits its writers, and says in advance what would prove it wrong.",
  /**
   * The public address, used for canonical links, the sitemap and the feed. It must be set before
   * the first deploy (the domain depends on the final name). Override with SITE_URL when building.
   */
  url: process.env["SITE_URL"] ?? "https://fathom.bebhuvan.com",
  /** Who makes Fathom, and how to reach them. Shown on About and in the footer. */
  owner: { name: "Bhuvan", url: "https://bebhuvan.com", email: "bhuvan@bebhuvan.com" },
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
