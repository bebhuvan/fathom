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
renderer yet), an accession number used twice or not matching its class and drawer, a link to a
thread that does not exist, or any field of the wrong shape. Fix the data in the pipeline and build
again. Material from held-back or withdrawn stories that leaks into a thread is left out instead, and
the build prints a `[fathom] left out of the site:` line for each piece.

## Pages and addresses

Addresses never change once published (accession numbers are permanent):

| Address                                                | Page                                                |
| ------------------------------------------------------ | --------------------------------------------------- |
| `/`                                                    | Today: the latest drawer                            |
| `/objects/gp-001-01/`                                  | One object (story), from accession number GP·001·01 |
| `/threads/` and `/threads/<slug>/`                     | All threads; one thread                             |
| `/drawers/` and `/drawers/001/`                        | All editions; one edition                           |
| `/feed.xml`                                            | Atom feed of objects                                |
| `/sitemap.xml`, `/robots.txt`, `/manifest.webmanifest` | For search engines and installing                   |
| `/design/`                                             | The design reference (not indexed)                  |

## Deploy

Not deployed yet. The plan is Cloudflare (static assets): `dist/` is uploaded as-is, and
`public/_headers` sets the security headers and caching. Before the first deploy: choose the name and
domain, set `SITE_URL`, and regenerate the icons and social card with `node scripts/make-images.mjs`
if the name changed. Deploying needs Bhuvanesh's go-ahead.

## Changing the name

The name, tagline and description live only in `src/site.config.ts`. After changing them, run
`node scripts/make-images.mjs` to redraw the icons and the social card.
