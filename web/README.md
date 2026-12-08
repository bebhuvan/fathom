# Pry, public site

The public website, built from the pipeline's output. Static HTML, no server, no tracking.

- **Built with** Astro (static output) and one plain stylesheet. One small script (`public/site.js`)
  for offline reading; every page reads fine without it. The search page adds `public/search.js`.
- **Data** comes from `../data/site_cache/` (written by the Python pipeline): `latest_edition.json`,
  `editions/*.json`, `threads.json`, `network.json`, `field_guides.json` and `needs_eye_queue.json`.
  Each file is checked against `src/data/schema.ts` when the build starts.
- **Data** also includes `stream.json` (What's new) and the topics' charts in `field_guides.json`.
- **Design** is the Margin design (DECISIONS.md #43), described in [`DESIGN.md`](DESIGN.md).
  The rules, pages and components are in [DESIGN.md](DESIGN.md).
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
build, checks on every built page (unique titles, descriptions and canonicals, social cards per
kind of page, structured data, Content-Security-Policy, JavaScript budget, sitemap, feed, manifest),
and `pnpm audit`.

Settings, all optional when building locally:

| Variable          | What it does                                                          | Default                    |
| ----------------- | --------------------------------------------------------------------- | -------------------------- |
| `SITE_URL`        | The public address, used in canonical links, the sitemap and the feed | `https://pry.bebhuvan.com` |
| `FATHOM_DATA_DIR` | Where the pipeline output lives                                       | `../data/site_cache`       |

## When the build stops

The build refuses to publish anything that breaks a promise to readers, and says which file and
record caused it: a story not marked `READY`, an unverified quote, a figure citing a source without a
verified quote, a story reference used twice or not matching its subject and edition, a link to a
question that does not exist, or any field of the wrong shape. Fix the data in the pipeline and build
again. Material from held-back or pulled stories that leaks into an ongoing question is left out instead, and
the build prints a `[fathom] left out of the site:` line for each piece. Garbled characters in the
pipeline's text (for example `â€™` for an apostrophe) are printed as `[fathom] fix in the pipeline:`
lines; the text is published as received, not silently changed. A story the pipeline published again
in a later issue is printed as `… repeats …`; its later page points search engines at the first copy
(DECISIONS.md #31).

## Pages and addresses

Addresses never change once published (story references are permanent). Words follow
[`../docs/plain-language.md`](../docs/plain-language.md).

| Address                                                | Page                                                                      |
| ------------------------------------------------------ | ------------------------------------------------------------------------- |
| `/`                                                    | Today: the three speeds                                                   |
| `/stories/sc-003-07/`                                  | One of Pry's own stories, from its reference SC·003·07                    |
| `/new/`                                                | What's new: short items from the last 72 hours, each linked to its source |
| `/questions/` and `/questions/<slug>/`                 | Questions we follow; one question                                         |
| `/connections/`                                        | Every question on one ring, and the connections between them              |
| `/topics/<slug>/`                                      | One topic: its questions, latest items and long view                      |
| `/tests/`                                              | Every story's test, across all issues                                     |
| `/research/`                                           | Research nobody covered                                                   |
| `/editions/` and `/editions/003/`                      | Past issues; one issue                                                    |
| `/about/`                                              | What Pry is and how a story is made                                       |
| `/search/?q=…` and `/search-index.json`                | Search over everything published (not indexed); the index it reads        |
| `/feed.xml`                                            | Atom feed of stories                                                      |
| `/sitemap.xml`, `/robots.txt`, `/manifest.webmanifest` | For search engines and installing                                         |

Retired addresses redirect (`public/_redirects`): `/editions/<n>/log/` → `/new/`, `/design/` →
`/about/`.

## Deploy

Served by Cloudflare (static assets on the `fathom` Worker) at https://pry.bebhuvan.com:
`dist/` is uploaded as-is, `public/_headers` sets the security headers and caching, and
`public/_redirects` the retired addresses. The Worker's settings are in `wrangler.jsonc`. When the
service worker changes, bump `VERSION` in `public/sw.js`. Deploying needs Bhuvanesh's go-ahead.

```bash
cd web
pnpm verify                       # builds dist/ and checks it
npx wrangler@4.171.0 deploy       # uploads dist/; needs a Cloudflare login (wrangler login)
```

Nothing deploys automatically: the daily pipeline commits new data, and the site shows it only
after the next build and deploy.

## Owner and licence

Who makes Pry, the contact address and the licence (CC BY-SA 4.0 for Pry's own words and
data; quoted and linked material stays with its owners) live in `src/site.config.ts` and show on
About, in every page's footer and in the feed. See [../LICENSE](../LICENSE).

## Changing the name

The name, tagline and description live only in `src/site.config.ts`. After changing them, redraw
the logo, icons and the four social cards (the first step needs [uv](https://docs.astral.sh/uv/)):

```sh
uv run scripts/draw-logo.py      # public/favicon.svg, public/logo*.svg, and art in scripts/art/
node scripts/make-images.mjs     # turns that art into public/icons/*.png and public/og*.png
```
