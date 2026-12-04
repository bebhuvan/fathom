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

        # --- Expanded Curated Roster (68 live-verified Substacks, domain bloggers & non-PR engineering blogs) ---
        ("boringmoney", "Boring Money", 3, "INDIE_ESSAY", "india", "india-markets", "https://boringmoney.substack.com/feed", "https://boringmoney.substack.com", True, False, "auto"),
        ("exmachina-matthan", "Ex Machina (Rahul Matthan)", 3, "INDIE_ESSAY", "india", "india-tech", "https://exmachina.substack.com/feed", "https://exmachina.substack.com", True, False, "auto"),
        ("leapblog", "The Leap Blog (Ajay Shah & Susan Thomas)", 2, "THINK_TANK", "india", "india-policy", "https://blog.theleapjournal.org/feeds/posts/default?alt=rss", "https://blog.theleapjournal.org", False, False, "always_open"),
        ("spicyip", "SpicyIP", 2, "ANALYST_DESK", "india", "india-policy", "https://spicyip.com/feed", "https://spicyip.com", False, False, "always_open"),
        ("zerodha-tech", "Zerodha Tech Blog", 2, "ANALYST_DESK", "india", "india-tech", "https://zerodha.tech/index.xml", "https://zerodha.tech", False, False, "always_open"),
        ("bitsaboutmoney", "Bits About Money (Patrick McKenzie)", 3, "INDIE_ESSAY", "global", "finance", "https://www.bitsaboutmoney.com/archive/rss/", "https://www.bitsaboutmoney.com", False, False, "always_open"),
        ("moneyness", "Moneyness (J.P. Koning)", 3, "INDIE_BLOG", "global", "central-banks", "https://jpkoning.blogspot.com/feeds/posts/default?alt=rss", "https://jpkoning.blogspot.com", False, False, "always_open"),
        ("stayathomemacro", "Stay-At-Home Macro (Claudia Sahm)", 3, "INDIE_ESSAY", "global", "central-banks", "https://stayathomemacro.substack.com/feed", "https://stayathomemacro.substack.com", True, False, "auto"),
        ("materialworld", "Material World (Ed Conway)", 3, "INDIE_ESSAY", "global", "energy-commodities", "https://edconway.substack.com/feed", "https://edconway.substack.com", True, False, "auto"),
        ("brontecapital", "Bronte Capital (John Hempton)", 3, "INDIE_BLOG", "global", "finance", "https://brontecapital.blogspot.com/feeds/posts/default?alt=rss", "https://brontecapital.blogspot.com", False, False, "always_open"),
        ("broadstreet", "Broadstreet (Economic History)", 2, "THINK_TANK", "global", "history", "https://www.broadstreet.blog/feed/", "https://www.broadstreet.blog", False, False, "always_open"),
        ("backofmind", "Back of Mind (Dan Davies)", 3, "INDIE_ESSAY", "global", "macro-econ", "https://dandavies.substack.com/feed", "https://dandavies.substack.com", True, False, "auto"),
        ("volts", "Volts (David Roberts)", 2, "ANALYST_DESK", "global", "energy", "https://www.volts.wtf/feed", "https://www.volts.wtf", True, False, "auto"),
        ("sustainabilitybynumbers", "Sustainability by Numbers (Hannah Ritchie)", 2, "ANALYST_DESK", "global", "energy", "https://www.sustainabilitybynumbers.com/feed", "https://www.sustainabilitybynumbers.com", True, False, "always_open"),
        ("commoditycontext", "Commodity Context (Rory Johnston)", 2, "ANALYST_DESK", "global", "energy-commodities", "https://www.commoditycontext.com/feed", "https://www.commoditycontext.com", True, False, "auto"),
        ("energyflux", "Energy Flux (Seb Kennedy)", 2, "ANALYST_DESK", "global", "energy", "https://www.energyflux.news/feed", "https://www.energyflux.news", True, False, "auto"),
        ("gridstatus", "Grid Status Blog", 2, "ANALYST_DESK", "global", "energy", "https://blog.gridstatus.io/rss/", "https://blog.gridstatus.io", False, False, "always_open"),
        ("pedestrianobservations", "Pedestrian Observations (Alon Levy)", 3, "INDIE_BLOG", "global", "state-capacity", "https://pedestrianobservations.com/feed/", "https://pedestrianobservations.com", False, False, "always_open"),
        ("summerlightning", "Summer Lightning (Sachin Benny)", 3, "INDIE_ESSAY", "global", "industrial", "https://summerlightning.substack.com/feed", "https://summerlightning.substack.com", True, False, "auto"),
        ("inthepipeline", "In the Pipeline (Derek Lowe)", 2, "ANALYST_DESK", "global", "science-bio", "https://www.science.org/blogs/pipeline/feed", "https://www.science.org", False, False, "always_open"),
        ("owlposting", "Owl Posting (Abhishaike Mahajan)", 3, "INDIE_ESSAY", "global", "science-bio", "https://www.owlposting.com/feed", "https://www.owlposting.com", True, False, "always_open"),
        ("scientificdiscovery", "Scientific Discovery (Saloni Dattani)", 2, "ANALYST_DESK", "global", "science-bio", "https://www.scientificdiscovery.dev/feed", "https://www.scientificdiscovery.dev", True, False, "always_open"),
        ("groundtruths", "Ground Truths (Eric Topol)", 2, "ANALYST_DESK", "global", "science-bio", "https://erictopol.substack.com/feed", "https://erictopol.substack.com", True, False, "auto"),
        ("terencetao", "What's New (Terence Tao)", 1, "ACADEMIC_JOURNAL", "global", "science-bio", "https://terrytao.wordpress.com/feed/", "https://terrytao.wordpress.com", False, False, "always_open"),
        ("argmin", "ArgMin (Ben Recht)", 3, "INDIE_BLOG", "global", "ai-research", "https://www.argmin.net/feed.xml", "https://www.argmin.net", False, False, "always_open"),
        ("filippovalsorda", "Filippo Valsorda (Cryptography)", 3, "INDIE_BLOG", "global", "chokepoints-net", "https://words.filippo.io/rss/", "https://words.filippo.io", False, False, "always_open"),
        ("cryptographyengineering", "A Few Thoughts on Cryptographic Engineering (Matthew Green)", 3, "INDIE_BLOG", "global", "chokepoints-net", "https://blog.cryptographyengineering.com/feed/", "https://blog.cryptographyengineering.com", False, False, "always_open"),
        ("schneier", "Schneier on Security (Bruce Schneier)", 3, "INDIE_BLOG", "global", "chokepoints-net", "https://www.schneier.com/feed/atom/", "https://www.schneier.com", False, False, "always_open"),
        ("danluu-direct", "Dan Luu", 3, "INDIE_BLOG", "global", "tech", "https://danluu.com/atom.xml", "https://danluu.com", False, False, "always_open"),
        ("marcbrooker", "Marc Brooker's Blog", 3, "INDIE_BLOG", "global", "tech", "https://brooker.co.za/blog/rss.xml", "https://brooker.co.za", False, False, "always_open"),
        ("chipsandcheese", "Chips and Cheese", 2, "ANALYST_DESK", "global", "semiconductors", "https://chipsandcheese.com/feed/", "https://chipsandcheese.com", False, False, "always_open"),
        ("kenshirriff", "Ken Shirriff's Blog", 3, "INDIE_BLOG", "global", "semiconductors", "https://www.righto.com/feeds/posts/default?alt=rss", "https://www.righto.com", False, False, "always_open"),
        ("hillelwayne", "Computer Things (Hillel Wayne)", 3, "INDIE_BLOG", "global", "tech", "https://buttondown.com/hillelwayne/rss", "https://buttondown.com", False, False, "always_open"),
        ("projectzero", "Google Project Zero", 2, "ANALYST_DESK", "global", "chokepoints-net", "https://googleprojectzero.blogspot.com/feeds/posts/default?alt=rss", "https://googleprojectzero.blogspot.com", False, False, "always_open"),
        ("signal-blog", "Signal Engineering & Protocol Blog", 2, "ANALYST_DESK", "global", "chokepoints-net", "https://signal.org/blog/rss.xml", "https://signal.org", False, False, "always_open"),
        ("tailscale-blog", "Tailscale Engineering Blog", 2, "ANALYST_DESK", "global", "chokepoints-net", "https://tailscale.com/blog/index.xml", "https://tailscale.com", False, False, "always_open"),
        ("trailofbits", "Trail of Bits Blog", 2, "ANALYST_DESK", "global", "chokepoints-net", "https://blog.trailofbits.com/feed/", "https://blog.trailofbits.com", False, False, "always_open"),
        ("janestreet-tech", "Jane Street Tech Blog", 2, "ANALYST_DESK", "global", "tech", "https://blog.janestreet.com/feed.xml", "https://blog.janestreet.com", False, False, "always_open"),
        ("flyio-blog", "Fly.io Engineering Blog", 2, "ANALYST_DESK", "global", "tech", "https://fly.io/blog/feed.xml", "https://fly.io", False, False, "always_open"),
        ("duckdb-blog", "DuckDB Blog", 2, "ANALYST_DESK", "global", "tech", "https://duckdb.org/feed.xml", "https://duckdb.org", False, False, "always_open"),
        ("lowy-interpreter", "The Interpreter (Lowy Institute)", 2, "THINK_TANK", "global", "geopolitics", "https://www.lowyinstitute.org/the-interpreter/rss.xml", "https://www.lowyinstitute.org", False, False, "always_open"),
        ("rhodiumgroup", "Rhodium Group", 2, "THINK_TANK", "global", "geopolitics-china", "https://rhg.com/feed/", "https://rhg.com", False, False, "always_open"),
        ("baiguan", "Baiguan (China Insights, Data & Context)", 2, "ANALYST_DESK", "global", "geopolitics-china", "https://www.baiguan.news/feed", "https://www.baiguan.news", True, False, "auto"),
        ("armscontrolwonk", "Arms Control Wonk", 2, "ANALYST_DESK", "global", "geopolitics-conflict", "https://www.armscontrolwonk.com/feed/", "https://www.armscontrolwonk.com", False, False, "always_open"),
        ("acoup", "A Collection of Unmitigated Pedantry (Bret Devereaux)", 3, "INDIE_BLOG", "global", "history", "https://acoup.blog/feed/", "https://acoup.blog", False, False, "always_open"),
        ("latamrisk", "Latin America Risk Report (Boz)", 3, "INDIE_ESSAY", "global", "geopolitics", "https://boz.substack.com/feed", "https://boz.substack.com", True, False, "auto"),
        ("polytunity", "PolyTunity (Yuen Yuen Ang)", 3, "INDIE_ESSAY", "global", "development", "https://polytunity.substack.com/feed", "https://polytunity.substack.com", True, False, "auto"),
        ("persuasion", "Persuasion", 2, "INDIE_ESSAY", "global", "culture", "https://www.persuasion.community/feed", "https://www.persuasion.community", True, False, "auto"),
        ("metropolitanreview", "The Metropolitan Review", 2, "INDIE_ESSAY", "global", "culture", "https://www.metropolitanreview.com/feed", "https://www.metropolitanreview.com", False, False, "auto"),
        ("theleadingedge", "The Leading Edge (Tom Morgan)", 3, "INDIE_ESSAY", "global", "culture", "https://www.theleading-edge.org/feed", "https://www.theleading-edge.org", True, False, "auto"),
        ("commonreader", "The Common Reader (Henry Oliver)", 3, "INDIE_ESSAY", "global", "culture", "https://www.commonreader.co.uk/feed", "https://www.commonreader.co.uk", True, False, "auto"),
        ("indevelopment", "In Development Magazine (Lauren Gilbert)", 3, "INDIE_ESSAY", "global", "development", "https://www.laurenpolicy.com/feed", "https://www.laurenpolicy.com", True, False, "auto"),
        ("beyondimitation", "Beyond Imitation (Karthik Tadepalli)", 3, "INDIE_ESSAY", "global", "development", "https://beyondimitation.substack.com/feed", "https://beyondimitation.substack.com", True, False, "auto"),
        ("miniphilosophy", "Mini Philosophy (Jonny Thomson)", 3, "INDIE_ESSAY", "global", "philosophy", "https://miniphilosophy.substack.com/feed", "https://miniphilosophy.substack.com", True, False, "auto"),
        ("silverbulletin", "Silver Bulletin (Nate Silver)", 2, "ANALYST_DESK", "global", "data-empirics", "https://www.natesilver.net/feed", "https://www.natesilver.net", True, False, "auto"),
        ("anecdotalvalue", "Anecdotal Value (Hollis Robbins)", 3, "INDIE_ESSAY", "global", "culture", "https://hollisrobbinsanecdotal.substack.com/feed", "https://hollisrobbinsanecdotal.substack.com", True, False, "auto"),
        ("theargument", "The Argument (Jerusalem Demsas)", 2, "INDIE_ESSAY", "global", "state-capacity", "https://www.theargumentmag.com/feed", "https://www.theargumentmag.com", True, False, "auto"),
        ("funhousemirror", "Funhouse Mirror (Visakan Veerasamy)", 3, "INDIE_ESSAY", "global", "culture", "https://visakanv.substack.com/feed", "https://visakanv.substack.com", True, False, "auto"),
        ("sherryning", "Sherry Ning", 3, "INDIE_ESSAY", "global", "philosophy", "https://www.sherryning.com/feed", "https://www.sherryning.com", True, False, "auto"),
        ("openquestions", "Open Questions (Victor Kumar)", 3, "INDIE_ESSAY", "global", "philosophy", "https://openquestions.substack.com/feed", "https://openquestions.substack.com", True, False, "auto"),
        ("kneelingbus", "Kneeling Bus (Drew Austin)", 3, "INDIE_ESSAY", "global", "culture", "https://kneelingbus.substack.com/feed", "https://kneelingbus.substack.com", True, False, "auto"),
        ("contraptions", "Contraptions (Venkatesh Rao)", 3, "INDIE_ESSAY", "global", "tech", "https://contraptions.venkateshrao.com/feed", "https://contraptions.venkateshrao.com", True, False, "auto"),
        ("protocolized", "Protocolized (Summer of Protocols)", 2, "INDIE_ESSAY", "global", "tech", "https://protocolized.summerofprotocols.com/feed", "https://protocolized.summerofprotocols.com", True, False, "always_open"),
        ("castalia", "Castalia (Sam Kahn)", 3, "INDIE_ESSAY", "global", "culture", "https://samkahn.substack.com/feed", "https://samkahn.substack.com", True, False, "auto"),
        ("thinkablereview", "The Thinkable Review / Second Swim (Iona Italia)", 3, "INDIE_ESSAY", "global", "culture", "https://thinkablereview.substack.com/feed", "https://thinkablereview.substack.com", True, False, "auto"),
        ("centuryofbio", "Century of Biology (Elliot Hershberg)", 3, "INDIE_ESSAY", "global", "science-bio", "https://centuryofbio.substack.com/feed", "https://centuryofbio.substack.com", True, False, "auto"),
        ("naomikanakia", "Woman of Letters (Naomi Kanakia)", 3, "INDIE_ESSAY", "global", "culture", "https://naomik.substack.com/feed", "https://naomik.substack.com", True, False, "auto"),
        ("donotresearch", "Do Not Research / Cybernetic Observations (Stu Watson)", 3, "INDIE_ESSAY", "global", "culture", "https://donotresearch.substack.com/feed", "https://donotresearch.substack.com", True, False, "auto"),
        ("sashachapin", "Sasha's Newsletter (Sasha Chapin)", 3, "INDIE_ESSAY", "global", "culture", "https://sashachapin.substack.com/feed", "https://sashachapin.substack.com", True, False, "auto"),
        ("republicofletters", "The Republic of Letters", 3, "INDIE_ESSAY", "global", "culture", "https://therepublicofletters.substack.com/feed", "https://therepublicofletters.substack.com", True, False, "auto"),
        ("freddiedeboer", "Freddie deBoer", 3, "INDIE_ESSAY", "global", "culture", "https://freddiedeboer.substack.com/feed", "https://freddiedeboer.substack.com", True, False, "auto"),
        ("powerofus", "The Power of Us", 3, "INDIE_ESSAY", "global", "psychology", "https://powerofus.substack.com/feed", "https://powerofus.substack.com", True, False, "auto"),
        ("razibkhan", "Unsupervised Learning (Razib Khan)", 3, "INDIE_ESSAY", "global", "science-bio", "https://razib.substack.com/feed", "https://razib.substack.com", True, False, "auto"),
        ("artofdatascience", "The Art of Data Science", 3, "INDIE_ESSAY", "global", "data-empirics", "https://artofdatascience.substack.com/feed", "https://artofdatascience.substack.com", True, False, "auto"),
        ("nyphilosophy", "New York Journal of Philosophy", 3, "INDIE_ESSAY", "global", "philosophy", "https://journal.nyphilosophy.org/feed", "https://journal.nyphilosophy.org", True, False, "auto"),
        ("arjunpanickssery", "Arjun Panickssery", 3, "INDIE_ESSAY", "global", "ai-research", "https://arjunpanickssery.substack.com/feed", "https://arjunpanickssery.substack.com", True, False, "auto"),
        ("personalcanon", "Personal Canon (Celine Nguyen)", 3, "INDIE_ESSAY", "global", "culture", "https://www.personalcanon.com/feed", "https://www.personalcanon.com", True, False, "auto"),
        ("nevermetascience", "Never Met a Science (Kevin Munger)", 3, "INDIE_ESSAY", "global", "science-bio", "https://kevinmunger.substack.com/feed", "https://kevinmunger.substack.com", True, False, "auto"),
        ("thebellows", "The Bellows", 3, "INDIE_ESSAY", "global", "culture", "https://www.thebellows.org/feed/", "https://www.thebellows.org", False, False, "always_open"),
        ("pathless", "Pathless (Paul Millerd)", 3, "INDIE_ESSAY", "global", "culture", "https://pathlesspath.com/feed", "https://pathlesspath.com", True, False, "auto"),
        ("kevinkelly", "The Technium (Kevin Kelly)", 3, "INDIE_BLOG", "global", "tech", "https://kk.org/thetechnium/feed/", "https://kk.org", False, False, "always_open"),
        ("commonplacephil", "Commonplace Philosophy (Jared Henderson)", 3, "INDIE_ESSAY", "global", "philosophy", "https://jaredhenderson.substack.com/feed", "https://jaredhenderson.substack.com", True, False, "auto"),
        ("nicholasgruen", "Nicholas Gruen", 3, "INDIE_ESSAY", "global", "econ-policy", "https://nicholasgruen.substack.com/feed", "https://nicholasgruen.substack.com", True, False, "auto"),

        # --- Major Publications (honest paywall-aware RSS) & India Publications ---
        ("ft-alphaville", "FT Alphaville", 2, "ANALYST_DESK", "global", "finance", "https://www.ft.com/alphaville?format=rss", "https://www.ft.com/alphaville", False, False, "freemium"),
        ("ft-international", "Financial Times", 2, "ANALYST_DESK", "global", "global-macro", "https://www.ft.com/rss/home/international", "https://www.ft.com", False, False, "hard_paywall"),
        ("economist-fin", "The Economist (Finance & Economics)", 2, "ANALYST_DESK", "global", "macro-econ", "https://www.economist.com/finance-and-economics/rss.xml", "https://www.economist.com/finance-and-economics", False, False, "hard_paywall"),
        ("economist-lead", "The Economist (Leaders)", 2, "ANALYST_DESK", "global", "geopolitics", "https://www.economist.com/leaders/rss.xml", "https://www.economist.com/leaders", False, False, "hard_paywall"),
        ("economist-asia", "The Economist (Asia)", 2, "ANALYST_DESK", "india", "geopolitics", "https://www.economist.com/asia/rss.xml", "https://www.economist.com/asia", False, False, "hard_paywall"),
        ("economist-sci", "The Economist (Science & Technology)", 2, "ANALYST_DESK", "global", "science-bio", "https://www.economist.com/science-and-technology/rss.xml", "https://www.economist.com/science-and-technology", False, False, "hard_paywall"),
        ("theatlantic", "The Atlantic", 2, "INDIE_ESSAY", "global", "culture", "https://www.theatlantic.com/feed/all/", "https://www.theatlantic.com", False, False, "hard_paywall"),
        ("newyorker", "The New Yorker", 2, "INDIE_ESSAY", "global", "culture", "https://www.newyorker.com/feed/everything", "https://www.newyorker.com", False, False, "hard_paywall"),
        ("lrb", "London Review of Books", 2, "INDIE_ESSAY", "global", "culture", "https://www.lrb.co.uk/feeds/rss", "https://www.lrb.co.uk", False, False, "hard_paywall"),
        ("scroll-in", "Scroll.in", 2, "ANALYST_DESK", "india", "india-policy", "https://feeds.feedburner.com/ScrollinArticles.rss", "https://scroll.in", False, False, "always_open"),
        ("theprint-opinion", "ThePrint Opinion", 2, "ANALYST_DESK", "india", "india-policy", "https://theprint.in/category/opinion/feed/", "https://theprint.in/opinion", False, False, "always_open"),
        ("zerodha-zconnect", "Z-Connect (Nithin Kamath & Zerodha)", 3, "INDIE_ESSAY", "india", "india-markets", "https://zerodha.com/z-connect/feed", "https://zerodha.com/z-connect", False, False, "always_open"),
        ("zerodha-dailybrief", "The Daily Brief by Zerodha", 2, "ANALYST_DESK", "india", "india-markets", "https://thedailybrief.zerodha.com/feed", "https://thedailybrief.zerodha.com", True, False, "always_open"),
        ("restofworld", "Rest of World", 2, "ANALYST_DESK", "global", "tech", "https://restofworld.org/feed/latest", "https://restofworld.org", False, False, "always_open"),
        ("foreignaffairs", "Foreign Affairs", 2, "THINK_TANK", "global", "geopolitics", "https://www.foreignaffairs.com/rss.xml", "https://www.foreignaffairs.com", False, False, "hard_paywall"),
        ("projectsyndicate", "Project Syndicate", 2, "THINK_TANK", "global", "global-macro", "https://www.project-syndicate.org/rss", "https://www.project-syndicate.org", False, False, "freemium"),
        ("nautilus", "Nautilus", 2, "INDIE_ESSAY", "global", "science-bio", "https://nautil.us/feed/", "https://nautil.us", False, False, "always_open"),
        ("newatlantis", "The New Atlantis", 2, "INDIE_ESSAY", "global", "tech", "https://www.thenewatlantis.com/feed", "https://www.thenewatlantis.com", False, False, "always_open"),
        ("ieee-spectrum", "IEEE Spectrum", 2, "ANALYST_DESK", "global", "semiconductors", "https://spectrum.ieee.org/feeds/feed.rss", "https://spectrum.ieee.org", False, False, "always_open"),
        ("mit-techreview", "MIT Technology Review", 2, "ANALYST_DESK", "global", "ai-tech", "https://www.technologyreview.com/feed/", "https://www.technologyreview.com", False, False, "freemium"),
        ("harpers", "Harper's Magazine", 2, "INDIE_ESSAY", "global", "culture", "https://harpers.org/feed/", "https://harpers.org", False, False, "hard_paywall"),
        ("nplusone", "n+1 Magazine", 2, "INDIE_ESSAY", "global", "culture", "https://www.nplusonemag.com/feed/", "https://www.nplusonemag.com", False, False, "freemium"),
        ("thebaffler", "The Baffler", 2, "INDIE_ESSAY", "global", "culture", "https://thebaffler.com/feed", "https://thebaffler.com", False, False, "always_open"),
        ("convivialsociety", "The Convivial Society (L.M. Sacasas)", 3, "INDIE_ESSAY", "global", "philosophy", "https://theconvivialsociety.substack.com/feed", "https://theconvivialsociety.substack.com", True, False, "auto"),
        ("zeynep-insight", "Insight (Zeynep Tufekci)", 3, "INDIE_ESSAY", "global", "tech", "https://zeynep.substack.com/feed", "https://zeynep.substack.com", True, False, "auto"),
        ("danwang", "Dan Wang", 3, "INDIE_ESSAY", "global", "geopolitics-china", "https://danwang.co/feed/", "https://danwang.co", False, False, "always_open"),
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
