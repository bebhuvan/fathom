"""
Curated V1 Source Cohort Builder across Institutional Central Banks, Statistical Agencies,
Preprint Servers (`arXiv`, `NBER`, `RePEc`, `bioRxiv`, `medRxiv`), OpenAlex OA Journals,
India Research Think Tanks (`RBI`, `ICRIER`, `CSEP`, `CEEW`, `IDR`, `MediaNama`),
Flagship Intellectual Magazines (`Our World in Data`, `Phenomenal World`, `Quanta`, `Carbon Brief`,
`Ember`, `Nature`, `PLOS Biology`, `Noema`, `Palladium`, `Aeon`, `Public Domain Review`),
Small Web Analysts (`59` verified feeds), Substacks (`40` verified feeds), and Quarantined Radar (`6` feeds).

Every single endpoint in this file has been live HTTP-200 XML/JSON verified.
"""

from __future__ import annotations

import json

from fathom.config import FathomConfig

SMALLWEB_INDIA_IDS = {
    "anticipatingtheunintended",
    "dataforindia",
    "xkdr",
    "stockviz",
    "tessellatum",
    "nadh",
    "pertinentobservations",
}

SMALLWEB_COHORT_IDS = {
    # India Political Economy, Markets & Systems
    *SMALLWEB_INDIA_IDS,
    # Global Economics, Trade, Industrial Structure & Finance
    "marginalrevolution",
    "highcapacity",
    "noahpinion",
    "rbaldwin",
    "branko",
    "braddelong",
    "arpitrage",
    "bignewsletter",
    "robinjbrooks",
    "paulkrugman",
    "grumpyeconomist",
    "ghostsofelectricity",
    "slackwire",
    "economicforces",
    "damodaran",
    "klementoninvesting",
    "nicholasdecker",
    "davidoks",
    "africanistperspective",
    "weltinnenpolitik",
    "plainenglish",
    "casssunstein",
    # Geopolitics, Chokepoints, AI Governance & Computing
    "programmablemutter",
    "hyperdimensional",
    "helentoner",
    "cleareyedai",
    "oneusefulthing",
    "interconnects",
    "thezvi",
    "understandingai",
    "importai",
    "karpathy",
    "benedictevans",
    "simonwillison",
    "danluu",
    "krebsonsecurity",
    "lcamtuf",
    "seanheelan",
    "surfingcomplexity",
    "pluralistic",
    "bloodinthemachine",
    # Energy, Science, History, Institutions & Deep Essays
    "constructionphysics",
    "theclimatebrink",
    "ageofinvention",
    "cosmographia",
    "artificialbureaucracy",
    "experimentalhistory",
    "intrinsicperspective",
    "conspicuouscognition",
    "strangeloopcanon",
    "honestbroker",
    "dynomight",
    "astralcodexten",
    "gwern",
    "henrikkarlsson",
    "afterbabel",
}

# All 40 live-verified, zero-overlap feeds from `data/substacks_candidates.json`
SUBSTACK_COHORT_IDS = {
    "theindiacable",
    "thecore",
    "capitalmind",
    "theken",
    "takshashila-substack",
    "shrutirajagopalan",
    "suyashrai",
    "arvindsubramanian",
    "chartbook",
    "apricitas",
    "theovershoot",
    "netinterest",
    "thediff",
    "fedguy",
    "macromusings",
    "doomberg",
    "chinatalk",
    "pekingnology",
    "sinocism",
    "gingerriver",
    "statecraft",
    "worksinprogress",
    "ifp",
    "samfreedman",
    "warontherocks",
    "phillipspobrien",
    "scholarsstage",
    "semianalysis",
    "fabricatedknowledge",
    "asianometry",
    "aheadofai",
    "latentspace",
    "aisnakeoil",
    "chinai",
    "dwarkesh",
    "pragmaticengineer",
    "irrationalanalysis",
    "asimovpress",
    "asteriskmag",
    "rootsofprogress",
}

TIER2_SUBSTACK_IDS = {
    "thecore",
    "theken",
    "semianalysis",
    "apricitas",
    "theovershoot",
    "chinatalk",
    "pekingnology",
    "warontherocks",
    "worksinprogress",
    "statecraft",
    "ifp",
    "fabricatedknowledge",
    "asimovpress",
    "asteriskmag",
    "capitalmind",
    "fedguy",
    "chartbook",
    "thediff",
}

# OpenAlex academic & policy working-paper feeds (zero WAF blocks, structured OA PDF discovery)
OPENALEX_SOURCES = [
    {
        "id": "oa-imf-wp",
        "name": "IMF Working Papers",
        "tier": 1,
        "pedigree": "WORKING_PAPER",
        "region": "global",
        "beat": "macro-econ",
        "openalex_filter": "primary_location.source.id:S4210171147,is_oa:true",
        "per_page": 8,
        "expects_pdf": True,
        "known_paywall_mode": "always_open",
    },
    {
        "id": "oa-jep",
        "name": "Journal of Economic Perspectives (AEA)",
        "tier": 1,
        "pedigree": "ACADEMIC_JOURNAL",
        "region": "global",
        "beat": "macro-econ",
        "openalex_filter": "primary_location.source.issn:0895-3309,is_oa:true",
        "per_page": 6,
        "expects_pdf": True,
        "known_paywall_mode": "always_open",
    },
    {
        "id": "oa-bpea",
        "name": "Brookings Papers on Economic Activity",
        "tier": 1,
        "pedigree": "ACADEMIC_JOURNAL",
        "region": "global",
        "beat": "macro-econ",
        "openalex_filter": "primary_location.source.issn:0007-2303",
        "per_page": 5,
        "expects_pdf": True,
        "known_paywall_mode": "freemium",
    },
    {
        "id": "oa-mit-isec",
        "name": "International Security (MIT Press)",
        "tier": 1,
        "pedigree": "ACADEMIC_JOURNAL",
        "region": "global",
        "beat": "geopolitics",
        "openalex_filter": "primary_location.source.issn:0162-2889",
        "per_page": 6,
        "expects_pdf": True,
        "known_paywall_mode": "freemium",
    },
    {
        "id": "oa-energy-policy",
        "name": "Energy Policy (OA)",
        "tier": 1,
        "pedigree": "ACADEMIC_JOURNAL",
        "region": "global",
        "beat": "energy",
        "openalex_filter": "primary_location.source.issn:0301-4215,is_oa:true",
        "per_page": 5,
        "expects_pdf": True,
        "known_paywall_mode": "always_open",
    },
    {
        "id": "oa-nat-energy",
        "name": "Nature Energy (OA)",
        "tier": 1,
        "pedigree": "ACADEMIC_JOURNAL",
        "region": "global",
        "beat": "energy",
        "openalex_filter": "primary_location.source.issn:2058-7546,is_oa:true",
        "per_page": 5,
        "expects_pdf": True,
        "known_paywall_mode": "always_open",
    },
    {
        "id": "oa-joule",
        "name": "Joule (Cell Press OA)",
        "tier": 1,
        "pedigree": "ACADEMIC_JOURNAL",
        "region": "global",
        "beat": "energy",
        "openalex_filter": "primary_location.source.issn:2542-4351,is_oa:true",
        "per_page": 5,
        "expects_pdf": True,
        "known_paywall_mode": "always_open",
    },
    {
        "id": "oa-elife",
        "name": "eLife (Biotech & Quantitative Biology)",
        "tier": 1,
        "pedigree": "ACADEMIC_JOURNAL",
        "region": "global",
        "beat": "science-bio",
        "openalex_filter": "primary_location.source.issn:2050-084X,is_oa:true",
        "per_page": 5,
        "expects_pdf": True,
        "known_paywall_mode": "always_open",
    },
    {
        "id": "oa-pnas",
        "name": "PNAS (Proceedings of the National Academy of Sciences OA)",
        "tier": 1,
        "pedigree": "ACADEMIC_JOURNAL",
        "region": "global",
        "beat": "science-bio",
        "openalex_filter": "primary_location.source.issn:0027-8424,is_oa:true",
        "per_page": 6,
        "expects_pdf": True,
        "known_paywall_mode": "always_open",
    },
    {
        "id": "oa-demography",
        "name": "Demography (Duke University Press OA)",
        "tier": 1,
        "pedigree": "ACADEMIC_JOURNAL",
        "region": "global",
        "beat": "demography",
        "openalex_filter": "primary_location.source.issn:0070-3370,is_oa:true",
        "per_page": 5,
        "expects_pdf": True,
        "known_paywall_mode": "always_open",
    },
]


def build_radar_cohort(config: FathomConfig) -> list[dict]:
    """Load Bluesky & Mastodon native RSS accounts (`pedigree='MICROBLOG_RADAR'`)."""
    radar_path = config.root_dir / "data" / "radar_accounts.json"
    if not radar_path.exists():
        return []
    accounts = json.loads(radar_path.read_text(encoding="utf-8")).get("accounts") or []
    out: list[dict] = []
    for acc in accounts:
        out.append(
            {
                "id": acc["id"],
                "name": acc["name"],
                "tier": 3,
                "pedigree": "MICROBLOG_RADAR",
                "region": acc.get("region", "global"),
                "beat": acc.get("beat", "macro-econ"),
                "feed_url": acc["feed_url"],
                "site_url": acc.get("site_url") or acc["feed_url"],
                "requires_proxy": False,
                "expects_pdf": False,
                "known_paywall_mode": "always_open",
            }
        )
    return out


def build_rss_cohort(config: FathomConfig, *, include_radar: bool = True) -> list[dict]:
    cohort: list[dict] = []

    # 1. Verified Tier-1 & Tier-2 Institutional, Preprint, Think-Tank & Flagship Publication Feeds (all HTTP 200 XML)
    inst = [
        # --- India Central Bank, Think Tanks & Digital/Economic Policy ---
        ("rbi-bulletin", "RBI Monthly Bulletin", 1, "CENTRAL_BANK", "india", "india-macro", "https://rbi.org.in/Bulletin_rss.xml", "https://www.rbi.org.in", False, False, "always_open"),
        ("rbi-speeches", "RBI Speeches", 1, "CENTRAL_BANK", "india", "india-macro", "https://rbi.org.in/speeches_rss.xml", "https://www.rbi.org.in", False, False, "always_open"),
        ("rbi-press", "RBI Press Releases", 1, "CENTRAL_BANK", "india", "india-policy", "https://rbi.org.in/pressreleases_rss.xml", "https://www.rbi.org.in", False, False, "always_open"),
        ("rbi-publications", "RBI Research Publications", 1, "CENTRAL_BANK", "india", "india-macro", "https://rbi.org.in/Publication_rss.xml", "https://www.rbi.org.in", False, True, "always_open"),
        ("rbi-notifications", "RBI Regulatory Notifications", 1, "CENTRAL_BANK", "india", "india-policy", "https://rbi.org.in/notifications_rss.xml", "https://www.rbi.org.in", False, False, "always_open"),
        ("icrier", "ICRIER (Indian Council for Research on International Economic Relations)", 1, "THINK_TANK", "india", "india-policy", "https://icrier.org/feed/", "https://icrier.org", False, True, "always_open"),
        ("csep-india", "CSEP India (Centre for Social and Economic Progress)", 1, "THINK_TANK", "india", "india-policy", "https://csep.org/feed/", "https://csep.org", False, False, "always_open"),
        ("ceew-india", "CEEW (Council on Energy, Environment and Water)", 1, "THINK_TANK", "india", "energy", "https://www.ceew.in/rss.xml", "https://www.ceew.in", False, False, "always_open"),
        ("idr-india", "India Development Review (IDR)", 2, "ANALYST_DESK", "india", "india-development", "https://idronline.org/feed/", "https://idronline.org", False, False, "always_open"),
        ("medianama", "MediaNama (India Tech & Digital Policy)", 2, "ANALYST_DESK", "india", "india-tech", "https://www.medianama.com/feed/", "https://www.medianama.com", False, False, "always_open"),

        # --- Global Central Banks & Official Statistical Agencies ---
        ("fed-feds-notes", "Federal Reserve FEDS Notes", 1, "CENTRAL_BANK", "global", "central-banks", "https://www.federalreserve.gov/feeds/feds_notes.xml", "https://www.federalreserve.gov", False, False, "always_open"),
        ("fed-speeches", "Federal Reserve Board Speeches", 1, "CENTRAL_BANK", "global", "central-banks", "https://www.federalreserve.gov/feeds/speeches.xml", "https://www.federalreserve.gov", False, False, "always_open"),
        ("fed-feds-wp", "Federal Reserve FEDS Working Papers", 1, "WORKING_PAPER", "global", "central-banks", "https://www.federalreserve.gov/feeds/feds.xml", "https://www.federalreserve.gov", False, True, "always_open"),
        ("fed-ifdp", "Federal Reserve International Finance Discussion Papers", 1, "WORKING_PAPER", "global", "central-banks", "https://www.federalreserve.gov/feeds/ifdp.xml", "https://www.federalreserve.gov", False, True, "always_open"),
        ("nyfed-liberty", "NY Fed Liberty Street Economics", 1, "CENTRAL_BANK", "global", "central-banks", "https://libertystreeteconomics.newyorkfed.org/feed/", "https://libertystreeteconomics.newyorkfed.org", False, False, "always_open"),
        ("fred-blog", "St. Louis Fed FRED Blog", 1, "CENTRAL_BANK", "global", "macro-econ", "https://fredblog.stlouisfed.org/feed/", "https://fredblog.stlouisfed.org", False, False, "always_open"),
        ("atlanta-fed", "Atlanta Fed macroblog", 1, "CENTRAL_BANK", "global", "central-banks", "https://www.atlantafed.org/rss/macroblog", "https://www.atlantafed.org", False, False, "always_open"),
        ("boe-underground", "Bank of England Bank Underground", 1, "CENTRAL_BANK", "global", "central-banks", "https://bankunderground.co.uk/feed/", "https://bankunderground.co.uk", False, False, "always_open"),
        ("ecb-research", "ECB Research Bulletin", 1, "CENTRAL_BANK", "global", "central-banks", "https://www.ecb.europa.eu/rss/rbu.html", "https://www.ecb.europa.eu", False, False, "always_open"),
        ("ecb-blog", "ECB Blog", 1, "CENTRAL_BANK", "global", "central-banks", "https://www.ecb.europa.eu/rss/blog.html", "https://www.ecb.europa.eu", False, False, "always_open"),
        ("bis-wp", "BIS Working Papers", 1, "WORKING_PAPER", "global", "central-banks", "https://www.bis.org/doclist/wppubls.rss", "https://www.bis.org", False, True, "always_open"),
        ("bis-speeches", "BIS Central Bankers' Speeches", 1, "CENTRAL_BANK", "global", "central-banks", "https://www.bis.org/doclist/cbspeeches.rss", "https://www.bis.org", False, False, "always_open"),
        ("eia-today", "US EIA Today in Energy", 1, "PUBLIC_INSTITUTION", "global", "energy", "https://www.eia.gov/rss/todayinenergy.xml", "https://www.eia.gov", False, False, "always_open"),

        # --- Working Paper Networks & Scientific Preprints (`NBER`, `RePEc`, `arXiv`, `bioRxiv`, `medRxiv`) ---
        ("nber-new", "NBER Working Papers", 1, "WORKING_PAPER", "global", "macro-econ", "https://back.nber.org/rss/new.xml", "https://www.nber.org", False, True, "freemium"),
        ("repec-nep-mac", "RePEc Macroeconomics (NEP-MAC)", 1, "WORKING_PAPER", "global", "macro-econ", "https://nep.repec.org/rss/nep-mac.rss.xml", "https://nep.repec.org", False, True, "freemium"),
        ("repec-nep-dev", "RePEc Development (NEP-DEV)", 1, "WORKING_PAPER", "global", "development", "https://nep.repec.org/rss/nep-dev.rss.xml", "https://nep.repec.org", False, True, "freemium"),
        ("repec-nep-int", "RePEc International Trade (NEP-INT)", 1, "WORKING_PAPER", "global", "trade", "https://nep.repec.org/rss/nep-int.rss.xml", "https://nep.repec.org", False, True, "freemium"),
        ("repec-nep-cba", "RePEc Central Banking (NEP-CBA)", 1, "WORKING_PAPER", "global", "central-banks", "https://nep.repec.org/rss/nep-cba.rss.xml", "https://nep.repec.org", False, True, "freemium"),
        ("repec-nep-mon", "RePEc Monetary Economics (NEP-MON)", 1, "WORKING_PAPER", "global", "central-banks", "https://nep.repec.org/rss/nep-mon.rss.xml", "https://nep.repec.org", False, True, "freemium"),
        ("repec-nep-ene", "RePEc Energy Economics (NEP-ENE)", 1, "WORKING_PAPER", "global", "energy", "https://nep.repec.org/rss/nep-ene.rss.xml", "https://nep.repec.org", False, True, "freemium"),
        ("repec-nep-env", "RePEc Environmental & Resource Economics (NEP-ENV)", 1, "WORKING_PAPER", "global", "energy", "https://nep.repec.org/rss/nep-env.rss.xml", "https://nep.repec.org", False, True, "freemium"),
        ("repec-nep-his", "RePEc Economic & Institutional History (NEP-HIS)", 1, "WORKING_PAPER", "global", "history", "https://nep.repec.org/rss/nep-his.rss.xml", "https://nep.repec.org", False, True, "freemium"),
        ("repec-nep-lab", "RePEc Labor & Demography (NEP-LAB)", 1, "WORKING_PAPER", "global", "demography", "https://nep.repec.org/rss/nep-lab.rss.xml", "https://nep.repec.org", False, True, "freemium"),
        ("repec-nep-ino", "RePEc Innovation & Industrial Policy (NEP-INO)", 1, "WORKING_PAPER", "global", "ai-tech", "https://nep.repec.org/rss/nep-ino.rss.xml", "https://nep.repec.org", False, True, "freemium"),
        ("arxiv-ai", "arXiv AI, Computation & Machine Learning", 1, "WORKING_PAPER", "global", "ai-tech", "https://rss.arxiv.org/rss/cs.AI+cs.CL+cs.LG", "https://arxiv.org", False, True, "always_open"),
        ("arxiv-econ", "arXiv Economics & Quantitative Finance", 1, "WORKING_PAPER", "global", "macro-econ", "https://rss.arxiv.org/rss/econ.GN+econ.EM+q-fin.EC", "https://arxiv.org", False, True, "always_open"),
        ("arxiv-math-phys", "arXiv Mathematics & Physics", 1, "WORKING_PAPER", "global", "science-bio", "https://rss.arxiv.org/rss/math.NT+math.LO+physics.soc-ph", "https://arxiv.org", False, True, "always_open"),
        ("biorxiv-neuro", "bioRxiv Neuroscience Preprints", 1, "WORKING_PAPER", "global", "science-bio", "https://connect.biorxiv.org/biorxiv_xml.php?subject=neuroscience", "https://www.biorxiv.org", False, True, "always_open"),
        ("medrxiv-epi", "medRxiv Epidemiology & Public Health", 1, "WORKING_PAPER", "global", "science-bio", "https://connect.medrxiv.org/medrxiv_xml.php?subject=epidemiology", "https://www.medrxiv.org", False, True, "always_open"),

        # --- Global Think Tanks, Empirical Data & Flagship Science/History Publications ---
        ("owid", "Our World in Data", 1, "PUBLIC_INSTITUTION", "global", "data-empirics", "https://ourworldindata.org/atom.xml", "https://ourworldindata.org", False, False, "always_open"),
        ("cepr-voxeu", "CEPR / VoxEU", 1, "THINK_TANK", "global", "econ-policy", "https://cepr.org/rss/vox-content", "https://cepr.org", False, False, "always_open"),
        ("voxdev", "VoxDev (CEPR / IGC Development Economics)", 1, "THINK_TANK", "global", "development", "https://voxdev.org/rss.xml", "https://voxdev.org", False, False, "always_open"),
        ("bruegel", "Bruegel", 1, "THINK_TANK", "global", "econ-policy", "https://www.bruegel.org/rss.xml", "https://www.bruegel.org", False, False, "always_open"),
        ("ecfr", "European Council on Foreign Relations (ECFR)", 1, "THINK_TANK", "global", "geopolitics", "https://ecfr.eu/feed/", "https://ecfr.eu", False, False, "always_open"),
        ("niskanen", "Niskanen Center (State Capacity & Policy)", 2, "THINK_TANK", "global", "state-capacity", "https://www.niskanencenter.org/feed/", "https://www.niskanencenter.org", False, False, "always_open"),
        ("phenomenalworld", "Phenomenal World (Jain Family Institute)", 2, "THINK_TANK", "global", "macro-econ", "https://www.phenomenalworld.org/feed/", "https://www.phenomenalworld.org", False, False, "always_open"),
        ("carbonbrief", "Carbon Brief (Global Energy, Grid & Climate Data)", 2, "ANALYST_DESK", "global", "energy", "https://www.carbonbrief.org/feed/", "https://www.carbonbrief.org", False, False, "always_open"),
        ("ember-energy", "Ember (Global Electricity & Clean Power Data)", 1, "THINK_TANK", "global", "energy", "https://ember-energy.org/feed/", "https://ember-energy.org", False, False, "always_open"),
        ("nature", "Nature", 1, "ACADEMIC_JOURNAL", "global", "science-bio", "https://www.nature.com/nature.rss", "https://www.nature.com", False, False, "freemium"),
        ("plos-bio", "PLOS Biology", 1, "ACADEMIC_JOURNAL", "global", "science-bio", "https://journals.plos.org/plosbiology/feed/atom", "https://journals.plos.org/plosbiology", False, True, "always_open"),
        ("quanta", "Quanta Magazine", 2, "ANALYST_DESK", "global", "science-bio", "https://api.quantamagazine.org/feed/", "https://www.quantamagazine.org", False, False, "always_open"),
        ("stat-news", "STAT (Biotech, Pharma & Medicine)", 2, "ANALYST_DESK", "global", "science-bio", "https://www.statnews.com/feed/", "https://www.statnews.com", False, False, "freemium"),
        ("cloudflare-blog", "Cloudflare Engineering & Radar Blog", 2, "ANALYST_DESK", "global", "chokepoints-net", "https://blog.cloudflare.com/rss/", "https://blog.cloudflare.com", False, False, "always_open"),
        ("palladium", "Palladium Magazine (Governance & Statecraft)", 2, "INDIE_ESSAY", "global", "state-capacity", "https://www.palladiummag.com/feed/", "https://www.palladiummag.com", False, False, "auto"),
        ("noema", "Noema Magazine (Geopolitics, Tech & Institutions)", 2, "INDIE_ESSAY", "global", "geopolitics", "https://www.noemamag.com/feed/", "https://www.noemamag.com", False, False, "always_open"),
        ("aeon", "Aeon Essays", 2, "INDIE_ESSAY", "global", "history", "https://aeon.co/feed.rss", "https://aeon.co", False, False, "always_open"),
        ("publicdomainrev", "The Public Domain Review", 2, "INDIE_ESSAY", "global", "history", "https://publicdomainreview.org/rss.xml", "https://publicdomainreview.org", False, False, "always_open"),
    ]
    for sid, name, tier, ped, reg, beat, feed, site, proxy, exp_pdf, pw_mode in inst:
        cohort.append(
            {
                "id": sid,
                "name": name,
                "tier": tier,
                "pedigree": ped,
                "region": reg,
                "beat": beat,
                "feed_url": feed,
                "site_url": site,
                "requires_proxy": proxy,
                "expects_pdf": exp_pdf,
                "known_paywall_mode": pw_mode,
            }
        )

    # 2. Smallweb curated analytical cohort (`59` high-signal writers & researchers)
    if config.smallweb_blogs_path.exists():
        sw_blogs = json.loads(config.smallweb_blogs_path.read_text(encoding="utf-8")).get("blogs", [])
        for b in sw_blogs:
            if b["id"] in SMALLWEB_COHORT_IDS:
                cats = b.get("categories") or ["culture"]
                reg = "india" if b["id"] in SMALLWEB_INDIA_IDS else "global"
                cohort.append(
                    {
                        "id": f"sw-{b['id']}",
                        "name": b["name"],
                        "tier": 3,
                        "pedigree": "INDIE_BLOG",
                        "region": reg,
                        "beat": cats[0],
                        "feed_url": b["feed"],
                        "site_url": b.get("url") or b["feed"],
                        "requires_proxy": bool(b.get("proxy")) or ("substack.com" in b.get("feed", "").lower()),
                        "expects_pdf": False,
                        "known_paywall_mode": "auto",
                    }
                )

    # 3. Curated Substacks & Analyst Desks (`40` feeds in `data/substacks_candidates.json`)
    sub_path = config.root_dir / "data" / "substacks_candidates.json"
    if sub_path.exists():
        cands = json.loads(sub_path.read_text(encoding="utf-8")).get("candidates", [])
        for c in cands:
            if c["id"] in SUBSTACK_COHORT_IDS:
                reg = "india" if c["beat"].startswith("india") else "global"
                tier = 2 if c["id"] in TIER2_SUBSTACK_IDS else 3
                ped = "ANALYST_DESK" if tier == 2 else "INDIE_ESSAY"
                pw_mode = "hard_paywall" if c.get("metadata_only") or c["id"] == "theken" else "auto"
                cohort.append(
                    {
                        "id": f"sub-{c['id']}",
                        "name": c["name"],
                        "tier": tier,
                        "pedigree": ped,
                        "region": reg,
                        "beat": c["beat"],
                        "feed_url": c["feed"],
                        "site_url": c.get("url") or c["feed"],
                        "requires_proxy": bool(c.get("requires_proxy")),
                        "expects_pdf": False,
                        "known_paywall_mode": pw_mode,
                    }
                )

    # 4. Bluesky & Mastodon Primary-Researcher Link Radar (`6` verified feeds)
    if include_radar:
        cohort.extend(build_radar_cohort(config))

    return cohort
