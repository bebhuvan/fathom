# Fathom, public site

The public website, built from the pipeline's output. Static HTML, no server, no tracking.

- **Built with** Astro (static output) and plain CSS. One small script (`public/site.js`) for the theme
  switch and offline reading; every page reads fine without it.
- **Data** comes from `../data/site_cache/` (written by the Python pipeline): `latest_edition.json`,
  `editions/*.json`, `threads.json`, `network.json`, `field_guides.json` and `needs_eye_queue.json`.
  Each file is checked against `src/data/schema.ts` when the build starts.
- **Design** follows the Catalogue direction in `../design/v19/`. The rules are in [DESIGN.md](DESIGN.md)
  and rendered at `/design/`.
- **Decisions** and what was rejected: [../DECISIONS.md](../DECISIONS.md).

## Run it

Tool versions are pinned in `mise.toml` (Node 26.13.1, pnpm 11.28.9).

```bash
cd web
mise install
pnpm install --frozen-lockfile
pnpm dev        # live preview at http://localhost:4321
pnpm build      # writes the site to dist/
pnpm preview    # serves dist/ locally
pnpm verify     # everything below, in order; run before calling anything done
```

`pnpm verify` runs: Prettier (formatting), `astro check` (TypeScript, strict), the unit tests, the
build, checks on every built page (metadata, Content-Security-Policy, JavaScript budget, sitemap,
feed, manifest), and `pnpm audit`.

Settings, all optional when building locally:

| Variable          | What it does                                                          | Default                                                                       |
| ----------------- | --------------------------------------------------------------------- | ----------------------------------------------------------------------------- |
| `SITE_URL`        | The public address, used in canonical links, the sitemap and the feed | `https://fathom.invalid` (a placeholder until the name and domain are chosen) |
| `FATHOM_DATA_DIR` | Where the pipeline output lives                                       | `../data/site_cache`                                                          |

## When the build stops

The build refuses to publish anything that breaks a promise to readers, and says which file and
record caused it: a story not marked `READY`, an unverified quote, a figure (there is no honest figure
renderer yet), a story reference used twice or not matching its subject and edition, a link to a
question that does not exist, or any field of the wrong shape. Fix the data in the pipeline and build
again. Material from held-back or pulled stories that leaks into an ongoing question is left out instead, and
the build prints a `[fathom] left out of the site:` line for each piece. Garbled characters in the
pipeline's text (for example `â€™` for an apostrophe) are printed as `[fathom] fix in the pipeline:`
lines; the text is published as received, not silently changed.

## Pages and addresses

Addresses never change once published (story references are permanent). Words follow
[`../docs/plain-language.md`](../docs/plain-language.md).

| Address                                                | Page                                                                              |
| ------------------------------------------------------ | --------------------------------------------------------------------------------- |
| `/`                                                    | Today: the latest edition                                                         |
| `/stories/gp-001-01/`                                  | One story, from its reference GP-001-01 (subject, edition, story)                 |
| `/questions/` and `/questions/<slug>/`                 | All ongoing questions; one question                                               |
| `/editions/` and `/editions/001/`                      | Past editions; one edition                                                        |
| `/editions/001/log/`                                   | The day's log for an edition (only for editions the pipeline still has a log for) |
| `/connections/`                                        | Connections map: every ongoing question, and the connections between them         |
| `/search/?q=…` and `/search-index.json`                | Search over everything published (not indexed); the index it reads                |
| `/feed.xml`                                            | Atom feed of stories                                                              |
| `/sitemap.xml`, `/robots.txt`, `/manifest.webmanifest` | For search engines and installing                                                 |
| `/design/`                                             | The design reference (not indexed)                                                |

## Deploy

Not deployed yet. The plan is Cloudflare (static assets): `dist/` is uploaded as-is, and
`public/_headers` sets the security headers and caching. Before the first deploy: choose the name and
domain, set `SITE_URL`, and regenerate the icons and social card with `node scripts/make-images.mjs`
if the name changed. Deploying needs Bhuvanesh's go-ahead.

## Changing the name

The name, tagline and description live only in `src/site.config.ts`. After changing them, run
`node scripts/make-images.mjs` to redraw the icons and the social card.
