# Institutional, Central Bank & Working-Paper Source Playbook

*Every endpoint below was live-probed during project setup (2026-11-28). Where an institution blocks automated HTTP scripts, we document the sanctioned zero-friction fallback rather than fighting WAFs or guessing URLs.*

---

## 1. Ready-to-Ingest Live Feeds (HTTP 200 Verified)

| Source | Pedigree | Verified Endpoint | Notes & PDF Access |
|---|---|---|---|
| **NBER Working Papers** | `WORKING_PAPER` | `https://back.nber.org/rss/new.xml` | Live XML (24 weekly papers). `digest.xml` is currently empty (0 items). **PDF access:** NBER provides free access to recent papers for residents/institutions in developing countries (**including India**, via recognized IP or registering eligibility with NBER); papers >18 months old are open to all; non-eligible visitors get 3 free/yr. **Open-preprint fallback:** Query **OpenAlex** (`source.id:S2809516038`) or **RePEc** (`RePEc:nbr:nberwo`) to find author-hosted open PDFs legally. |
| **RBI Monthly Bulletin & Notices** | `CENTRAL_BANK` | `https://rbi.org.in/Bulletin_rss.xml`<br>`https://rbi.org.in/pressreleases_rss.xml`<br>`https://rbi.org.in/speeches_rss.xml`<br>`https://rbi.org.in/notifications_rss.xml`<br>`https://rbi.org.in/Publication_rss.xml`<br>`https://rbi.org.in/AnnualReportMain_rss.xml` | Index at `https://www.rbi.org.in/Scripts/rss.aspx`. Note the singular `Publication_rss.xml` (`publications_rss.xml` 404s). All HTML & PDFs are fully open. |
| **ECB Research & Bulletin** | `CENTRAL_BANK` | `https://www.ecb.europa.eu/rss/rbu.html`<br>`https://www.ecb.europa.eu/rss/pub.html`<br>`https://www.ecb.europa.eu/rss/blog.html` | Index at `https://www.ecb.europa.eu/home/html/rss.en.html`. Economic Bulletin HTML index: `https://www.ecb.europa.eu/press/economic-bulletin/html/index.en.html`. Open HTML + PDFs. |
| **CEPR / VoxEU** | `THINK_TANK` | `https://cepr.org/rss/vox-content` | Live RSS (50 policy columns). Open HTML. (Note: CEPR's Discussion Papers HTML page returned 403 to raw scripts — track via RePEc NEP feeds below.) |
| **BIS Working Papers & Speeches** | `CENTRAL_BANK` | `https://www.bis.org/doclist/wppubls.rss`<br>`https://www.bis.org/doclist/cbspeeches.rss` | Live RDF/RSS (25 items each). Fully open PDFs on `bis.org`. |
| **Bruegel** | `THINK_TANK` | `https://www.bruegel.org/rss.xml` | Live RSS (10 items). Open HTML + downloadable policy brief PDFs. |
| **ICRIER (India)** | `THINK_TANK` | `https://icrier.org/feed/` | Live RSS (10 items) with open working-paper PDFs. |
| **RePEc NEP Feeds** | `WORKING_PAPER` | `https://nep.repec.org/rss/nep-dev.rss.xml`<br>`https://nep.repec.org/rss/nep-int.rss.xml`<br>`https://nep.repec.org/rss/nep-cba.rss.xml` | **Secret weapon:** Aggregates **Kiel Working Papers, NIPFP, NCAER, CEPR, ECB, and NBER** via clean RDF/RSS without scraping bot-protected websites. Browse all fields at `https://nep.repec.org/`. |
| **IMF Working Papers (via OpenAlex)** | `WORKING_PAPER` | `https://api.openalex.org/works?filter=primary_location.source.id:S4210171147&sort=publication_date:desc` | `imf.org` returned 403 to raw scripts, whereas OpenAlex indexes 9,071 open-access IMF Working Papers (`is_oa: true`) in clean JSON. |

---

## 2. How to Handle WAF-Protected Think Tanks (PIIE, AEI, Brookings, Kiel, Carnegie, PRS)

Live probing caught several sites blocking raw Python/datacenter fetches:
- **PIIE (`piie.com`) & AEI (`aei.org`):** Return `HTTP 403` to automated scripts.
- **Brookings (`brookings.edu/feed/`):** Returns an HTML interstitial rather than XML.
- **Kiel Institute (`kielinstitut.de`) & EconStor OAI-PMH:** `kielinstitut.de` returned `403`, and EconStor's OAI-PMH endpoint sits behind an anti-bot proof-of-work gate (never bypass it). **Clean workaround:** pull Kiel Working Papers via `https://ideas.repec.org/s/zbw/ifwkwp.html` and RePEc NEP RSS (`nep-int`, `nep-dev`), plus OpenAlex.
- **NIPFP (`nipfp.org.in`):** Homepage and `https://ideas.repec.org/s/npf/wpaper.html` are HTTP 200 HTML; parse the RePEc series table for new paper announcements and fetch open PDFs from `nipfp.org.in`.
- **PRS India & Carnegie India:** HTML pages load (`200`), though PRS sub-routes can flake (`500`).

### The Cleanest Zero-Headache Pattern: Email-to-JSON Ingest
Every single WAF-gated think tank (**PIIE Update**, **AEI Economics/Foreign Policy**, **Brookings Hutchins Roundup**, **Carnegie India**, **NBER New This Week**, **MERICS**, **CSIS**) sends clean, full-summary **email newsletters** without CAPTCHAs or 403s.

When you're ready to add those in Phase 2, route a dedicated ingest address via **Cloudflare Email Routing → Worker → SQLite/webhook** (`SUBSTACK_PROXY_URL`'s sibling worker). You already have Cloudflare Workers skills and infra — email-to-RSS/JSON turns every unscrapeable think tank into a rock-solid Tier-1 feed in ~60 lines of Worker code.
