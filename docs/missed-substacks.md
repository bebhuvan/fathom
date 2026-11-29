# Missed Substacks & Independent Feeds (Deduplicated Against `smallweb.blog`)

I audited all **174 feeds** in [smallweb/data/blogs.json](file:///home/bebhuvan/Documents/Bhuvan/A%20main%20projects/smallweb/data/blogs.json) (which already includes **83 Substack/proxied feeds** — *The Zvi, Interconnects, High Capacity, XKDR Forum, Anticipating the Unintended, Stockviz, Import AI, Construction Physics, Branko Milanovic, Brad DeLong, Robin Brooks, Richard Baldwin, Matt Stoller, Data For India, Mostly Economics*, etc.).

Below are **40 high-signal additions with 0% overlap**, every single one live-probed (`HTTP 200` XML confirmed). Full structured list is in [data/substacks_candidates.json](../data/substacks_candidates.json).

> **Substack Throttling Note:** Substack actively rate-limits/403s datacenter IPs (like GitHub Actions) when hitting `/feed` directly. Any feed marked `Proxy: Yes` should route through your existing [substack-rss-proxy-kit](file:///home/bebhuvan/Documents/Bhuvan/A%20main%20projects/substack-rss-proxy-kit/README.md) Worker (`SUBSTACK_PROXY_URL` in `.env`) with conservative batch delays (`3` feeds / `10s` delay, matching your `smallweb` fetcher).

---

### India Policy, Economy & Markets (8)
| Name | Beat | Feed URL | Proxy |
|---|---|---|---|
| **The India Cable** | India Policy & Politics | `https://www.theindiacable.com/feed` | Yes |
| **The Core** | India Supply Chains & Biz | `https://www.thecore.in/feed` | No |
| **Capitalmind** | India Markets & Regulation | `https://www.capitalmind.in/feed` | No |
| **Techno-Geopolitics (Takshashila)** | India Tech & Geopolitics | `https://takshashila.substack.com/feed` | Yes |
| **Get Down and Shruti** | India Political Economy | `https://shruti.substack.com/feed` | Yes |
| **Suyash Rai** | India Financial/State Capacity | `https://suyashrai.substack.com/feed` | Yes |
| **Arvind Subramanian** | India Macro & Trade | `https://arvindsubramanian.substack.com/feed` | Yes |
| **The Ken** *(metadata only; paywalled)* | India Business | `https://the-ken.com/feed/` | No |

### Global Macro, Trade & Central Banks (8)
| Name | Beat | Feed URL | Proxy |
|---|---|---|---|
| **Chartbook (Adam Tooze)** | Global Macro & Geopolitics | `https://adamtooze.substack.com/feed` | Yes |
| **Apricitas Economics (Joey Politano)** | Empirical Macro & Trade | `https://www.apricitas.io/feed` | Yes |
| **The Overshoot (Matthew C. Klein)** | Balance of Payments & Trade | `https://theovershoot.co/feed` | Yes |
| **Net Interest (Marc Rubinstein)** | Finance & Banking Structure | `https://www.netinterest.co/feed` | Yes |
| **The Diff (Byrne Hobart)** | Finance × Tech Inflections | `https://www.thediff.co/feed` | Yes |
| **Fed Guy (Joseph Wang)** | Central Bank Plumbing | `https://fedguy.com/feed/` | No |
| **Macro Musings (David Beckworth)** | Monetary Policy | `https://macromusings.substack.com/feed` | Yes |
| **Doomberg** | Energy & Industrial Inputs | `https://newsletter.doomberg.com/feed` | Yes |

### Geopolitics, China, State Capacity & Conflicts (11)
| Name | Beat | Feed URL | Proxy |
|---|---|---|---|
| **ChinaTalk (Jordan Schneider)** | US–China Tech & Policy | `https://www.chinatalk.media/feed` | Yes |
| **Pekingnology (Zichen Wang)** | Chinese Policy Translations | `https://www.pekingnology.com/feed` | Yes |
| **Sinocism (Bill Bishop)** | Chinese Elite Politics | `https://sinocism.com/feed` | Yes |
| **Ginger River Review** | Chinese Domestic Memos | `https://www.gingerriver.com/feed` | Yes |
| **Statecraft (Santi Ruiz)** | Operational State Capacity | `https://www.statecraft.pub/feed` | Yes |
| **Works in Progress** | Progress, Infra & Policy | `https://www.worksinprogress.news/feed` | Yes |
| **Institute for Progress (IFP)** | Science, Energy & Bio Policy | `https://www.ifp.org/feed/` | No |
| **Comment Is Freed (Sam Freedman)** | Governance & Public Admin | `https://samf.substack.com/feed` | Yes |
| **War on the Rocks** | Defense & Indo-Pacific | `https://warontherocks.com/feed/` | No |
| **Phillips's Newsletter (P. O'Brien)** | Conflict & Industrial War | `https://phillipspobrien.substack.com/feed` | Yes |
| **The Scholar's Stage (Tanner Greer)** | Strategy & Asian History | `https://scholars-stage.org/feed/` | No |

### Semiconductors, AI & Tech Craft (10)
| Name | Beat | Feed URL | Proxy |
|---|---|---|---|
| **SemiAnalysis (Dylan Patel)** | Chips, HBM & Datacenters | `https://semianalysis.com/feed` | Yes |
| **Fabricated Knowledge** | Foundry & Semi Cycles | `https://www.fabricatedknowledge.com/feed` | Yes |
| **Asianometry (Jon Y)** | Asian Industrial History | `https://asianometry.substack.com/feed` | Yes |
| **Ahead of AI (Sebastian Raschka)** | Open-Weight ML Research | `https://magazine.sebastianraschka.com/feed` | Yes |
| **Latent Space (swyx)** | AI Engineering | `https://www.latent.space/feed` | Yes |
| **AI Snake Oil** | AI Empirical Critique | `https://www.aisnakeoil.com/feed` | Yes |
| **ChinAI (Jeffrey Ding)** | Chinese AI Translations | `https://chinai.substack.com/feed` | Yes |
| **Dwarkesh Podcast Newsletter** | Deep Transcripts | `https://www.dwarkesh.com/feed` | Yes |
| **The Pragmatic Engineer** | Software & Tech Labor | `https://newsletter.pragmaticengineer.com/feed` | Yes |
| **Irrational Analysis** | Silicon & Packaging Teardowns | `https://irrationalanalysis.substack.com/feed` | Yes |

### Science, Bio & History (3)
| Name | Beat | Feed URL | Proxy |
|---|---|---|---|
| **Asimov Press** | Biotech & Lab Progress | `https://www.asimov.press/feed` | Yes |
| **Asterisk Magazine** | Empirical Social/Bio Essays | `https://asteriskmag.com/feed` | No |
| **Roots of Progress (J. Crawford)** | Industrial Progress History | `https://rootsofprogress.org/feed` | No |
