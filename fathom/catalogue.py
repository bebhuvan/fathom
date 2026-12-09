"""
Governed 8-Domain Intellectual Taxonomy + Orthogonal Geography Lens + `Varia` Escape Valve
+ Thresholded Emergence Detector + Permanent SQLite Accession Allocator (`fathom/catalogue.py`).

Why this replaces the rigid 4-box (`IN`/`MO`/`TE`/`PO`) scheme:
  1. Geography (`region_lens`: `india`, `china-asia`, `us-eu`, `global`) is ORTHOGONAL to subject domain:
     an RBI monetary circular is `EC` (`Macro & Markets`) + `region_lens="india"`, never forced to choose
     between "India" and "Money".
  2. Eight universal intellectual domains give Science/Biology (`SC`), History/Law/Institutions (`HI`),
     and Society/Demography (`SO`) honest homes instead of cramming biology into "Tech" or Ming history into "Money":
       - `EC` (`macro-markets`)        : Macro & Markets
       - `GP` (`geopolitics-statecraft`): Geopolitics & Statecraft
       - `AI` (`ai-computing`)         : AI & Computing
       - `EN` (`energy-minerals`)      : Energy, Grid & Minerals
       - `SC` (`science-biology`)      : Science & Biology
       - `HI` (`history-institutions`) : History, Law & Institutions
       - `SO` (`society-demography`)   : Society & Demography
       - `VA` (`varia`)                : Varia (Open Inquiry — automatic fallback when confidence < 0.45)
  3. Zero-Bloat Controlled Emergence (`discover_emergent_varia_clusters`):
     Models CANNOT invent ad-hoc tags during ingestion. Instead, `VA` items accumulate in SQLite and only
     propose a new canonical domain when a tight semantic cluster hits `>= 8` items from `>= 3` sources with
     `< 0.55` overlap against existing domains (capped at `12` domains total).
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time

from fathom.db import unpack_vector_f32
from fathom.llm.registry import EMBED_PRIMARY_MODEL
from fathom.llm.router import cosine_similarity

VARIA_CONFIDENCE_FLOOR = 0.45
MAX_GOVERNED_DOMAINS = 12

CATALOGUE_CLASSES: dict[str, dict[str, str]] = {
    "EC": {
        "code": "EC",
        "slug": "macro-markets",
        "name": "Macro & Markets",
        "palette_family": "mint",
        "description": "Central banks, inflation, sovereign debt, labor markets, trade balances, and financial plumbing",
    },
    "GP": {
        "code": "GP",
        "slug": "geopolitics-statecraft",
        "name": "Geopolitics & Statecraft",
        "palette_family": "lime",
        "description": "Alliances, conflict, sanctions, export controls, maritime chokepoints, and military strategy",
    },
    "AI": {
        "code": "AI",
        "slug": "ai-computing",
        "name": "AI & Computing",
        "palette_family": "lilac",
        "description": "Frontier models, semiconductors, cybersecurity, software systems, and machine-verified math proofs",
    },
    "EN": {
        "code": "EN",
        "slug": "energy-minerals",
        "name": "Energy, Grid & Minerals",
        "palette_family": "lime",
        "description": "Power grids, critical minerals, solar/nuclear hardware, and industrial decarbonization",
    },
    "SC": {
        "code": "SC",
        "slug": "science-biology",
        "name": "Science & Biology",
        "palette_family": "gold",
        "description": "Quantitative biology, neuroscience, medicine, clinical translation, physics, and chemistry",
    },
    "HI": {
        "code": "HI",
        "slug": "history-institutions",
        "name": "History, Law & Institutions",
        "palette_family": "apricot",
        "description": "Economic and military history, bureaucracy, courts, regulatory design, and state capacity",
    },
    "SO": {
        "code": "SO",
        "slug": "society-demography",
        "name": "Society & Demography",
        "palette_family": "apricot",
        "description": "Fertility, longevity, household surveys, migration, education, and urban systems",
    },
    "VA": {
        "code": "VA",
        "slug": "varia",
        "name": "Varia",
        "palette_family": "slate",
        "description": "Open inquiry, cross-disciplinary essays, and items not forced into a narrow subject box",
    },
}

GUIDE_TO_CLASS: dict[str, str] = {
    "ai-and-power": "AI",
    "critical-minerals": "EN",
    "grid-and-green-transition": "EN",
    "chokepoints": "GP",
    "global-macro-and-debt": "EC",
    "india-in-the-world": "EC",
    "institutions-and-state-capacity": "HI",
    "science-and-biotech": "SC",
    "society-and-demography": "SO",
}

GUIDE_SECONDARY_CLASSES: dict[str, list[str]] = {
    "ai-and-power": ["GP", "EC", "SO"],
    "critical-minerals": ["GP", "AI"],
    "grid-and-green-transition": ["EC", "AI"],
    "chokepoints": ["EC"],
    "global-macro-and-debt": ["HI", "GP"],
    "india-in-the-world": ["HI", "GP"],
    "institutions-and-state-capacity": ["EC", "EN"],
    "science-and-biotech": ["AI"],
    "society-and-demography": ["EC", "HI"],
}

# Domain lexical cues (used for deterministic scoring & secondary-domain tagging)
_DOMAIN_PATTERNS: dict[str, re.Pattern[str]] = {
    "EC": re.compile(
        r"\b(?:central\s+bank|federal\s+reserve|fomc|ecb|rbi|monetary|inflation|interest\s+rates?|"
        r"treasury\s+yields?|sovereign\s+debt|public\s+debt|fiscal|euro\s+area|gdp|current\s+account|balance\s+of\s+payments|"
        r"exchange\s+rates?|rupee|cbdc|digital\s+rupee|msme|msmes|sme\s+finance|fdi|wages|credit|banking|banks|"
        r"government\s+securities|liquidity|export\s+surge|nearshoring|manufacturing|macroeconom\w*|"
        r"recessions?|financial\s+cris[ie]s|bond\s+markets?|hedge\s+funds?|stablecoins?|tariffs?|importers?|exporters?|"
        r"productivity|r&d|capital\s+flows?|asset\s+pricing|commodit(?:y|ies)|depreciation|valuation|"
        r"taxation|mobile\s+money|transaction\s+volume|welfare|surplus|externality|missing\s+markets?|price\s+takers?|"
        r"payment\s+systems?|remittances?|economic\s+development|commercial\s+farming|agricultur\w*|firms?|derivatives?)\b",
        re.I,
    ),
    "GP": re.compile(
        r"\b(?:geopolit\w*|geoeconomic\w*|sanctions?|tariff\s+war|export\s+controls?|chokepoints?|strait|hormuz|red\s+sea|taiwan|south\s+china\s+sea|"
        r"pentagon|civil-military|military\s+alliance|combined\s+arms|nato|warfare|\bwar\b|deterrence|diplomacy|diplomatic|summit|putin|\bxi\b|transshipment|"
        r"rules\s+of\s+origin|national\s+security|espionage|foreign\s+policy|nuclear\s+proliferation|arms\s+control|"
        r"militancy|separatist|balochistan|security\s+guarantees?|foreign\s+investment|insurgency|great\s+power|middle\s+powers?|sovereignty|defense\s+industrial|ukraine|russia)\b",
        re.I,
    ),
    "AI": re.compile(
        r"\b(?:artificial\s+intelligence|\bai\b|llm|llms|claude|openai|anthropic|deepseek|gemini|nvidia|gpus?|h100|gb200|"
        r"blackwell|semiconductors?|tsmc|asml|wafers?|hbm\w*|lean\s+proof|theorem\s+proving|formaliz\w+\s+math\w*|"
        r"alphafold\d*|cloudflare|waf|cve-\d+|vulnerabilit(?:y|ies)|remote\s+code\s+execution|open-weight\w*|agentic|"
        r"coding\s+agents?|language\s+models?|softmax|attention\s+mechanism|autoregressive|inference|cryptograph\w*|"
        r"post-quantum|encryption|exploit\s+generation|compilers?|distributed\s+systems?|software|open[- ]source|\bfoss\b|"
        r"diode-transistor|logic\s+chip|integrated\s+circuit|nand\s+gates?|reverse\s+engineering|transistor|"
        r"databases?|duckdb|linux|protocols?|algorithm\w*|machine\s+learning|neural\s+networks?)\b",
        re.I,
    ),
    "EN": re.compile(
        r"\b(?:lithium|cobalt|rare\s+earths?|gallium|germanium|antimony|graphite|nickel|copper|critical\s+minerals?|copper-gold|mining|"
        r"refining\s+monopoly|solar|wind\s+power|wind\s+and\s+solar|hydropower|rooftop\s+pv|battery|batteries|kwh|\btwh\b|"
        r"grid\s+queues?|grids?|interconnection|transformers?|electricity|thermal\s+substitution|gas\s+storage|natural\s+gas|"
        r"gigawatts?|megawatts?|nuclear\s+reactors?|nuclear\s+power|lng|decarboniz\w*|clean\s+energy|green\s+energy|clean-tech|"
        r"green\s+revolution|fertilis\w+|fertiliz\w+|carbon\s+pricing|emissions?|co2|carbon\s+border|cbam|fossil[- ]fuels?|warming|2°c|el\s+niño|climate\s+change|electric\s+vehicles?|\bevs?\b)\b",
        re.I,
    ),
    "SC": re.compile(
        r"\b(?:synuclein|parkinson|astrocytes?|oligodendrocytes?|cortical|mouse|mice|mutagenesis|lysine|"
        r"acetylation|proteins?|structural\s+biolog\w*|biolog\w*|crispr|gene\s+editing|mrna|vaccines?|"
        r"cell\s+therapy|car-t|smallpox|eradication|antibiotic\w*|drug\s+resistance|pathogens?|"
        r"clinical\s+trials?|cell\s+biolog\w*|cells?|neurons?|neural\s+circuits?|brain|biochemical|neuroscience|"
        r"genomes?|genomic\w*|molecular|epidemiolog\w*|therapeutics?|oncolog\w*|cancer|immunolog\w*|"
        r"patients?|diseases?|mortality|species|evolution\w*|quantum\s+mechanics|physics|chemistry|astrophysic\w*|zeta\s+values|mathematic\w*)\b",
        re.I,
    ),
    "HI": re.compile(
        r"\b(?:dynast(?:y|ies)|ming\s+dynasty|\b1[4-8]\d{2}\b|nineteenth\s+century|twentieth\s+century|historical\s+evidence|"
        r"empires?|garrisons?|salt\s+merchants|court\s+records|bureaucratic|bureaucrac(?:y|ies)|constitutional|"
        r"procurement\s+reform|public\s+procurement|permitting\s+reform|permitting|nepa|injunctions?|litigation|"
        r"administrative\s+(?:state|burden)|state\s+capacity|supreme\s+court|antitrust|treat(?:y|ies)|colonial|statutory|"
        r"counter\s+history|far-right|prejudice|congress\b|senate\b|parliament\b|elections?|polling|regulatory|regulation|rail\s+transit|commuter\s+rail)\b",
        re.I,
    ),
    "SO": re.compile(
        r"\b(?:household\s+consumption|expenditure\s+survey|affluent\s+households|poverty|missing\s+poor|censuses?|inequality|"
        r"retirement|annuitization|annuities|survival\s+probabilities|life\s+expectancy|longevity|obesity|medicaid|"
        r"fertility|birth\s+rates?|demographic\w*|migration|migrants?|immigration|tribal\s+welfare|education|schooling|pedagog\w*|tuition|"
        r"housing\s+supply|non-college\s+workers|labor\s+supply|working-age\s+population|occupational|mental\s+health|"
        r"loneliness|social\s+networks?|public\s+health|welfare|prison\s+inmates|detenues)\b",
        re.I,
    ),
}

_INDIA_RE = re.compile(
    r"\b(?:india|indian|rbi|rupee|mumbai|delhi|bengaluru|kolkata|maharashtra|tamil\s+nadu|gujarat|"
    r"upi|aadhaar|sebi|crore|lakh|pli\s+scheme|gst|hces)\b",
    re.I,
)
_CHINA_ASIA_RE = re.compile(
    r"\b(?:china|chinese|beijing|shanghai|shenzhen|pboc|mofcom|ming\s+dynasty|taiwan|tsmc|japan|korea|vietnam|asean)\b",
    re.I,
)
_US_EU_RE = re.compile(
    r"\b(?:united\s+states|u\.s\.|federal\s+reserve|congress|pentagon|washington|european\s+union|ecb|eurozone|estonia|ukraine|germany|uk)\b",
    re.I,
)

THEME_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("critical-minerals", re.compile(r"\b(?:lithium|cobalt|rare\s+earth|gallium|germanium|antimony|graphite|nickel|copper\s+mine|critical\s+mineral|refining\s+monopoly)\b", re.I)),
    ("ai-and-power", re.compile(r"\b(?:artificial\s+intelligence|llm|claude|openai|anthropic|gpu|datacenter|data\s+center|semiconductor|tsmc|hbm|agentic|inference)\b", re.I)),
    ("chokepoints", re.compile(r"\b(?:tariff|export\s+control|transshipment|rules\s+of\s+origin|customs|sanction|shipping|strait|supply\s+chain|nearshoring)\b", re.I)),
    ("grid-and-green-transition", re.compile(r"\b(?:solar|battery|kwh|grid\s+queue|interconnection|transformer|electricity\s+demand|megawatt|gigawatt|nuclear\s+power|clean\s+energy)\b", re.I)),
    ("india-in-the-world", _INDIA_RE),
    ("science-and-biotech", re.compile(r"\b(?:synuclein|parkinson|astrocyte|oligodendrocyte|clinical\s+trial|crispr|mutagenesis|mrna|alphafold\d*|riemann\s+hypothesis|lean\s+proof)\b", re.I)),
]


def seed_canonical_domains(conn: sqlite3.Connection) -> None:
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    for code, meta in CATALOGUE_CLASSES.items():
        conn.execute(
            """
            INSERT OR IGNORE INTO canonical_domains(code, slug, name, palette_family, description, active, created_at)
            VALUES (?, ?, ?, ?, ?, 1, ?)
            """,
            (code, meta["slug"], meta["name"], meta["palette_family"], meta["description"], now_iso),
        )
    conn.commit()


def provenance_for_pedigree(pedigree: str, tier: int = 3) -> dict[str, str]:
    """Return provenance kind, wash token, and accessible glyph (`■ ▲ ◆ ● ○`) compatible with web/ schema."""
    ped = (pedigree or "").upper().strip()
    if ped in ("CENTRAL_BANK", "STATISTICAL_AGENCY", "PUBLIC_INSTITUTION"):
        return {"kind": "institution", "label": "Institution", "wash": "institution", "glyph": "■"}
    if ped in ("WORKING_PAPER", "ACADEMIC_JOURNAL"):
        return {"kind": "research", "label": "Research paper", "wash": "research", "glyph": "▲"}
    if ped == "NEWS_WIRE":
        return {"kind": "analyst", "label": "News desk", "wash": "writer", "glyph": "◆"}
    if ped in ("THINK_TANK", "ANALYST_DESK"):
        return {"kind": "analyst", "label": "Analyst desk", "wash": "writer", "glyph": "◆"}
    if tier == 1 and ped not in ("INDIE_BLOG", "INDIE_ESSAY"):
        return {"kind": "institution", "label": "Institution", "wash": "institution", "glyph": "■"}
    if ped == "INDIE_ESSAY":
        return {"kind": "essayist", "label": "Essayist", "wash": "writer", "glyph": "○"}
    return {"kind": "writer", "label": "Independent writer", "wash": "writer", "glyph": "●"}


def detect_region_lens(*, region: str = "", beat: str = "", guide_slug: str = "", title: str = "", text: str = "") -> tuple[str, bool]:
    """
    Orthogonal geographic lens (`india` | `china-asia` | `us-eu` | `global`) + `india_lens` boolean.
    Strips academic affiliation lines before geographic regex matching so a Beijing observatory
    address on an astrophysics paper never mis-tags a pure science paper as `china-asia`.
    Never competes with subject domain!
    """
    title_str = title or ""
    body_lines = [
        ln
        for ln in (text or "")[:1800].splitlines()
        if not re.search(
            r"(?:University|Observator(?:y|ies)|Academy\s+of\s+Sciences|Institute\s+of\b|"
            r"School\s+of\b|Laboratory|Department\s+of\b|Faculty\s+of\b|"
            r"\b\d{5,6}\b|,\s*(?:China|India|P\.?\s*R\.?\s*China|USA|U\.K\.)\.?\s*$|@)",
            ln,
            re.I,
        )
    ]
    sample = f"{title_str}\n" + "\n".join(body_lines)
    if (region or "").lower() == "india" or "india" in (beat or "").lower() or guide_slug == "india-in-the-world":
        return "india", True
    if (region or "").lower() == "china-asia":
        return "china-asia", bool(_INDIA_RE.search(sample))
    in_hits = len(_INDIA_RE.findall(sample))
    if in_hits >= 2:
        return "india", True
    cn_title_hits = len(_CHINA_ASIA_RE.findall(title_str))
    cn_hits = len(_CHINA_ASIA_RE.findall(sample))
    us_hits = len(_US_EU_RE.findall(sample))
    if (cn_title_hits >= 1 or cn_hits >= 2) and cn_hits > us_hits:
        return "china-asia", in_hits >= 1
    if us_hits >= 2 and us_hits >= cn_hits:
        return "us-eu", in_hits >= 1
    return "global", in_hits >= 1


def classify_domain_and_lenses(
    *,
    region: str = "",
    beat: str = "",
    guide_slug: str = "",
    title: str = "",
    text: str = "",
) -> dict:
    """
    Deterministically assign:
      - `domain_code` (`EC` | `GP` | `AI` | `EN` | `SC` | `HI` | `SO` | `VA`)
      - `domain_confidence` (`0.0..1.0` — falls back to `VA` if `< 0.45` so nothing is shoehorned!)
      - `secondary_domains` (list of 0..2 co-present domains)
      - `region_lens` (`india` | `china-asia` | `us-eu` | `global`) & `india_lens` (`bool`)
      - `themes` (matched Field Guide slugs)
    """
    title_str = title or ""
    body_str = (text or "")[:2400]
    b = (beat or "").lower()

    raw_scores: dict[str, float] = {k: 0.0 for k in CATALOGUE_CLASSES if k != "VA"}

    if guide_slug and guide_slug in GUIDE_TO_CLASS:
        g_dom = GUIDE_TO_CLASS[guide_slug]
        raw_scores[g_dom] += 3.2
        for sec in GUIDE_SECONDARY_CLASSES.get(guide_slug, []):
            raw_scores[sec] += 0.9

    # Beat hints are mild priors (0.9) so actual content (`title` + `body`) always wins when an NBER feed posts history or bio!
    if any(k in b for k in ("bio", "science", "physics", "med", "health")):
        raw_scores["SC"] += 1.25
    elif any(k in b for k in ("ai", "semi", "cyber", "chokepoints-net", "tech")):
        raw_scores["AI"] += 1.05
    elif any(k in b for k in ("mineral", "energy", "climate", "grid", "industrial")):
        raw_scores["EN"] += 1.2
    elif any(k in b for k in ("geo", "conflict", "chokepoint", "defense", "security")):
        raw_scores["GP"] += 1.15
    elif any(k in b for k in ("history", "state-capacity", "law", "india-policy", "governance")):
        raw_scores["HI"] += 1.05
    elif any(k in b for k in ("demograph", "society", "india-development", "psych", "urban", "sociol")):
        raw_scores["SO"] += 1.05
    elif any(k in b for k in ("macro", "econ", "central", "finance", "markets", "trade", "dev", "public-finance")):
        raw_scores["EC"] += 0.85

    # Title matches carry 2x weight over body matches
    for dom, pat in _DOMAIN_PATTERNS.items():
        t_hits = len(pat.findall(title_str))
        b_hits = len(pat.findall(body_str))
        raw_scores[dom] += (t_hits * 1.65) + min(3.6, b_hits * 0.55)

    ranked = sorted(raw_scores.items(), key=lambda kv: (-kv[1], kv[0]))
    top_code, top_score = ranked[0]
    total_signal = sum(raw_scores.values())

    if top_score < 1.35 or total_signal <= 0.0:
        primary_code = "VA"
        confidence = round(min(0.42, top_score / 3.2), 3)
        secondaries: list[str] = []
    else:
        share = top_score / max(top_score + ranked[1][1] + 0.8, 1e-6)
        strength = min(1.0, top_score / 4.2)
        confidence = round(0.35 + 0.60 * (0.55 * strength + 0.45 * share), 3)
        if confidence < VARIA_CONFIDENCE_FLOOR:
            primary_code = "VA"
            secondaries = []
        else:
            primary_code = top_code
            secondaries = [
                code
                for code, sc in ranked[1:3]
                if sc >= 1.45 and (sc / max(top_score, 1e-6)) >= 0.42
            ]

    region_lens, india_lens = detect_region_lens(
        region=region, beat=beat, guide_slug=guide_slug, title=title_str, text=body_str
    )

    themes: list[str] = []
    if guide_slug:
        themes.append(guide_slug)
    sample = f"{title_str}\n{body_str}"
    for t_slug, pat in THEME_PATTERNS:
        if t_slug not in themes and len(pat.findall(sample)) >= 1:
            themes.append(t_slug)

    meta = CATALOGUE_CLASSES[primary_code]
    return {
        "domain_code": primary_code,
        "domain_slug": meta["slug"],
        "domain_name": meta["name"],
        "palette_family": meta["palette_family"],
        "domain_confidence": confidence,
        "secondary_domains": secondaries,
        "region_lens": region_lens,
        "india_lens": india_lens,
        "themes": themes[:4],
    }


def classify_catalogue_classes(
    *,
    region: str = "",
    beat: str = "",
    guide_slug: str = "",
    title: str = "",
    text: str = "",
) -> tuple[str, list[str], list[str]]:
    """Tuple helper `(domain_code, secondary_domains, themes)`."""
    res = classify_domain_and_lenses(
        region=region, beat=beat, guide_slug=guide_slug, title=title, text=text
    )
    return res["domain_code"], res["secondary_domains"], res["themes"]


def discover_emergent_varia_clusters(
    conn: sqlite3.Connection,
    *,
    min_items: int = 8,
    min_distinct_sources: int = 3,
    min_cluster_cosine: float = 0.56,
    max_existing_domain_overlap: float = 0.55,
) -> list[dict]:
    """
    Controlled Zero-Bloat Taxonomy Emergence:
    Inspects `VA` (Varia) items with embeddings. Only proposes a new domain candidate when:
      1. Active canonical domains `< MAX_GOVERNED_DOMAINS` (12).
      2. At least `min_items` (8) `VA` items across `min_distinct_sources` (3) form a tight cluster (`cos >= 0.56`).
      3. Cluster centroid has `< 0.55` cosine similarity against all existing non-VA domain centroids.
    Never mutates live domains unreviewed — writes to `domain_proposals` (`status='PROPOSED'`).
    """
    seed_canonical_domains(conn)
    active_cnt = conn.execute("SELECT COUNT(*) FROM canonical_domains WHERE active = 1").fetchone()[0]
    if active_cnt >= MAX_GOVERNED_DOMAINS:
        return []

    varia_rows = conn.execute(
        """
        SELECT i.id, i.source_id, i.title, e.vector_blob
        FROM decision_scores ds
        JOIN items i ON i.id = ds.item_id
        JOIN embeddings_cache e ON e.content_hash = i.content_hash AND e.model = ?
        WHERE ds.primary_class = 'VA' AND i.noise_filtered = 0 AND e.vector_blob IS NOT NULL
        """,
        (EMBED_PRIMARY_MODEL,),
    ).fetchall()
    if len(varia_rows) < min_items:
        return []

    # Compute existing non-VA domain centroids for novelty check
    dom_rows = conn.execute(
        """
        SELECT ds.primary_class, e.vector_blob
        FROM decision_scores ds
        JOIN items i ON i.id = ds.item_id
        JOIN embeddings_cache e ON e.content_hash = i.content_hash AND e.model = ?
        WHERE ds.primary_class != 'VA' AND e.vector_blob IS NOT NULL
        LIMIT 400
        """,
        (EMBED_PRIMARY_MODEL,),
    ).fetchall()
    dom_vecs_by_code: dict[str, list[list[float]]] = {}
    for r in dom_rows:
        dom_vecs_by_code.setdefault(str(r["primary_class"]), []).append(list(unpack_vector_f32(bytes(r["vector_blob"]))))
    dom_centroids = {
        code: [sum(v[d] for v in vs) / len(vs) for d in range(len(vs[0]))]
        for code, vs in dom_vecs_by_code.items()
        if vs
    }

    parsed_varia = [
        (str(r["id"]), str(r["source_id"]), str(r["title"]), list(unpack_vector_f32(bytes(r["vector_blob"]))))
        for r in varia_rows
    ]

    proposals: list[dict] = []
    used_ids: set[str] = set()
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    for idx, (iid, sid, title, vec) in enumerate(parsed_varia):
        if iid in used_ids:
            continue
        members = [(iid, sid, title, vec)]
        for jdx, (iid2, sid2, title2, vec2) in enumerate(parsed_varia):
            if idx == jdx or iid2 in used_ids:
                continue
            if cosine_similarity(vec, vec2) >= min_cluster_cosine:
                members.append((iid2, sid2, title2, vec2))

        distinct_srcs = {m[1] for m in members}
        if len(members) < min_items or len(distinct_srcs) < min_distinct_sources:
            continue

        dim = len(vec)
        c_vec = [sum(m[3][d] for m in members) / len(members) for d in range(dim)]
        max_ov = max((cosine_similarity(c_vec, dc) for dc in dom_centroids.values()), default=0.0)
        if max_ov >= max_existing_domain_overlap:
            continue

        for m in members:
            used_ids.add(m[0])

        prop_id = "domprop-" + hashlib.sha256("|".join(sorted(m[0] for m in members)).encode("utf-8")).hexdigest()[:10]
        titles = [m[2] for m in members[:6]]
        iids = [m[0] for m in members[:12]]
        conn.execute(
            """
            INSERT OR IGNORE INTO domain_proposals(
                proposal_id, cluster_size, distinct_sources, max_existing_overlap,
                sample_titles_json, sample_item_ids_json, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'PROPOSED', ?)
            """,
            (prop_id, len(members), len(distinct_srcs), round(max_ov, 3), json.dumps(titles), json.dumps(iids), now_iso),
        )
        proposals.append(
            {
                "proposal_id": prop_id,
                "cluster_size": len(members),
                "distinct_sources": len(distinct_srcs),
                "max_existing_overlap": round(max_ov, 3),
                "sample_titles": titles,
            }
        )

    if proposals:
        conn.commit()
    return proposals


def get_or_create_drawer_no(conn: sqlite3.Connection, edition_slug: str) -> int:
    row = conn.execute(
        "SELECT drawer_no FROM editions_registry WHERE edition_slug = ?",
        (edition_slug,),
    ).fetchone()
    if row:
        return int(row["drawer_no"])

    max_row = conn.execute("SELECT COALESCE(MAX(drawer_no), 0) AS mx FROM editions_registry").fetchone()
    next_drawer = int(max_row["mx"]) + 1
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    conn.execute(
        "INSERT OR IGNORE INTO editions_registry(edition_slug, drawer_no, created_at) VALUES (?, ?, ?)",
        (edition_slug, next_drawer, now_iso),
    )
    conn.commit()
    row2 = conn.execute("SELECT drawer_no FROM editions_registry WHERE edition_slug = ?", (edition_slug,)).fetchone()
    return int(row2["drawer_no"])


def allocate_accession_id(
    conn: sqlite3.Connection,
    *,
    edition_slug: str,
    object_kind: str,
    object_key: str,
    class_code: str,
) -> str:
    """
    Idempotently mint or retrieve a permanent accession number using the 8-domain code
    (`EC`, `GP`, `AI`, `EN`, `SC`, `HI`, `SO`, `VA`):
      - `SOUNDING`      -> `{DOM}·{DRAWER:03d}·{SEQ:02d}` (e.g. `AI·001·01`, `SO·001·02`)
      - `UNHEARD`       -> `{DRAWER:03d}·R{SEQ}`           (e.g. `001·R1`)
      - `OPENING_LINE`  -> `{DRAWER:03d}·L{SEQ}`           (e.g. `001·L1`)
      - `STREAM`        -> `{DOM}·{DRAWER:03d}·S{SEQ:02d}` (e.g. `HI·001·S01`, `SC·001·S03`)
      - `DEACCESSIONED` -> `{DOM}·{DRAWER:03d}·X{SEQ}`     (e.g. `AI·001·X1`)
    """
    cls = class_code if class_code in CATALOGUE_CLASSES else "VA"
    existing = conn.execute(
        "SELECT accession_id, class_code, drawer_no, seq_no FROM accession_ledger WHERE edition_slug = ? AND object_kind = ? AND object_key = ?",
        (edition_slug, object_kind, object_key),
    ).fetchone()
    if existing:
        # Keep class prefix of accession_id strictly synchronized with `cls` when re-compiling an edition
        if str(existing["class_code"]) != cls and object_kind in ("SOUNDING", "STREAM", "DEACCESSIONED"):
            d_no = int(existing["drawer_no"])
            sq = int(existing["seq_no"])
            new_acc = (
                f"{cls}·{d_no:03d}·{sq:02d}"
                if object_kind == "SOUNDING"
                else f"{cls}·{d_no:03d}·S{sq:02d}"
                if object_kind == "STREAM"
                else f"{cls}·{d_no:03d}·X{sq}"
            )
            conn.execute(
                "UPDATE accession_ledger SET accession_id = ?, class_code = ? WHERE edition_slug = ? AND object_kind = ? AND object_key = ?",
                (new_acc, cls, edition_slug, object_kind, object_key),
            )
            conn.commit()
            return new_acc
        return str(existing["accession_id"])

    drawer_no = get_or_create_drawer_no(conn, edition_slug)
    max_seq = conn.execute(
        "SELECT COALESCE(MAX(seq_no), 0) AS mx FROM accession_ledger WHERE edition_slug = ? AND object_kind = ?",
        (edition_slug, object_kind),
    ).fetchone()
    seq = int(max_seq["mx"]) + 1

    if object_kind == "SOUNDING":
        acc_id = f"{cls}·{drawer_no:03d}·{seq:02d}"
    elif object_kind == "UNHEARD":
        acc_id = f"{drawer_no:03d}·R{seq}"
    elif object_kind == "OPENING_LINE":
        acc_id = f"{drawer_no:03d}·L{seq}"
    elif object_kind == "STREAM":
        acc_id = f"{cls}·{drawer_no:03d}·S{seq:02d}"
    else:
        acc_id = f"{cls}·{drawer_no:03d}·X{seq}"

    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    conn.execute(
        """
        INSERT OR IGNORE INTO accession_ledger(
            accession_id, edition_slug, drawer_no, object_kind, object_key, class_code, seq_no, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (acc_id, edition_slug, drawer_no, object_kind, object_key, cls, seq, now_iso),
    )
    conn.commit()
    return acc_id


def _load_item_decision_and_context(conn: sqlite3.Connection, item_ids: list[str]) -> tuple[dict[str, dict], dict[str, dict]]:
    """Load cached LLM `decision_scores` + full item/source context (`beat`, `region`, `clean_text`) for domain resolution."""
    clean_ids = [str(i) for i in item_ids if i]
    if not clean_ids:
        return {}, {}
    scores_map: dict[str, dict] = {}
    ctx_map: dict[str, dict] = {}
    for start in range(0, len(clean_ids), 200):
        chunk = clean_ids[start : start + 200]
        ph = ",".join("?" for _ in chunk)
        try:
            for r in conn.execute(
                f"""
                SELECT ds.item_id, ds.judge_backend, ds.primary_class, ds.domain_confidence,
                       ds.region_lens, ds.secondary_classes_json
                FROM decision_scores ds
                WHERE ds.item_id IN ({ph})
                """,
                tuple(chunk),
            ).fetchall():
                scores_map[str(r["item_id"])] = {
                    "judge_backend": str(r["judge_backend"] or ""),
                    "primary_class": str(r["primary_class"] or "VA"),
                    "domain_confidence": float(r["domain_confidence"] or 0.0),
                    "region_lens": str(r["region_lens"] or "global"),
                    "secondary_classes": json.loads(r["secondary_classes_json"] or "[]"),
                }
        except sqlite3.OperationalError:
            pass
        try:
            for r in conn.execute(
                f"""
                SELECT i.id, i.clean_text, s.region, s.beat
                FROM items i JOIN sources s ON s.id = i.source_id
                WHERE i.id IN ({ph})
                """,
                tuple(chunk),
            ).fetchall():
                ctx_map[str(r["id"])] = {
                    "clean_text": str(r["clean_text"] or ""),
                    "region": str(r["region"] or ""),
                    "beat": str(r["beat"] or ""),
                }
        except sqlite3.OperationalError:
            pass
    return scores_map, ctx_map


def _apply_authoritative_domain(
    det: dict,
    *,
    llm_score: dict | None = None,
    source_scores: list[tuple[dict, float]] | None = None,
) -> dict:
    """
    Reconcile deterministic regex domain with calibrated LLM `decision_scores` so items with clear
    LLM domain assignments (e.g. `SO` 0.92, `EC` 0.88, `EN` 0.86) never collapse into `VA`.
    """
    out = dict(det)
    llm_backends = {
        "gemini-decision-1",
        "minimax-m3.1-flash",
        "minimaxai/minimax-m3.1-flash",
        "nvidia/nemotron-3.5-super-vl-120b-a12b",
        "nvidia/nemotron-3.5-lightning-30b-a3b",
        "nemotron-3.5-lightning-30b-a3b",
    }

    if llm_score:
        p_cls = str(llm_score.get("primary_class") or "VA")
        d_conf = float(llm_score.get("domain_confidence") or 0.0)
        is_llm = str(llm_score.get("judge_backend") or "") in llm_backends
        if p_cls in CATALOGUE_CLASSES and (is_llm or (p_cls != "VA" and d_conf >= VARIA_CONFIDENCE_FLOOR)):
            if p_cls != "VA" and d_conf >= VARIA_CONFIDENCE_FLOOR:
                out["domain_code"] = p_cls
                out["domain_confidence"] = round(max(d_conf, float(out.get("domain_confidence") or 0.0)), 3)
            elif out["domain_code"] != "VA" and not is_llm:
                pass
            if llm_score.get("region_lens") == "india" and out.get("india_lens"):
                out["region_lens"] = "india"
                out["india_lens"] = True
            secs = [c for c in (llm_score.get("secondary_classes") or []) if c in CATALOGUE_CLASSES and c not in ("VA", out["domain_code"])]
            if secs:
                out["secondary_domains"] = list(dict.fromkeys([*secs, *(out.get("secondary_domains") or [])]))[:2]

    elif source_scores and (out["domain_code"] == "VA" or float(out.get("domain_confidence") or 0.0) < 0.60):
        votes: dict[str, float] = {}
        for sc, weight in source_scores:
            p_cls = str(sc.get("primary_class") or "VA")
            d_conf = float(sc.get("domain_confidence") or 0.0)
            if p_cls in CATALOGUE_CLASSES and p_cls != "VA" and d_conf >= VARIA_CONFIDENCE_FLOOR:
                votes[p_cls] = votes.get(p_cls, 0.0) + (d_conf * weight)
        if out["domain_code"] != "VA":
            votes[out["domain_code"]] = votes.get(out["domain_code"], 0.0) + float(out.get("domain_confidence") or 0.0)
        if votes:
            best_dom, best_w = max(votes.items(), key=lambda kv: kv[1])
            if best_w >= 0.55:
                total_w = sum(votes.values())
                out["domain_code"] = best_dom
                out["domain_confidence"] = round(min(0.95, max(0.55, best_w / max(total_w, 1e-6))), 3)

    meta = CATALOGUE_CLASSES[out["domain_code"]]
    out["domain_slug"] = meta["slug"]
    out["domain_name"] = meta["name"]
    out["palette_family"] = meta["palette_family"]
    out["secondary_domains"] = [c for c in (out.get("secondary_domains") or []) if c != out["domain_code"] and c != "VA"][:2]
    return out


def enrich_edition_with_catalogue_metadata(
    conn: sqlite3.Connection,
    edition_slug: str,
    soundings: list[dict],
    unheard_list: list[dict],
    opening_lines: list[dict],
    held_soundings: list[dict] | None = None,
) -> dict:
    """Attach 8-domain metadata, orthogonal `region_lens`, `palette_family`, permanent accession IDs, and glyphs."""
    seed_canonical_domains(conn)
    drawer_no = get_or_create_drawer_no(conn, edition_slug)

    all_item_ids: list[str] = []
    for s in [*soundings, *(held_soundings or [])]:
        for src in s.get("sources") or []:
            if src.get("item_id"):
                all_item_ids.append(str(src["item_id"]))
    for u in unheard_list:
        if u.get("item_id"):
            all_item_ids.append(str(u["item_id"]))
    for ol in opening_lines:
        if ol.get("item_id"):
            all_item_ids.append(str(ol["item_id"]))
    dec_by_id, ctx_by_id = _load_item_decision_and_context(conn, all_item_ids)

    for s in soundings:
        rt = s.get("running_thread") or {}
        sources = s.get("sources") or []
        lead_reg = "india" if s.get("india_linked") else (sources[0].get("region", "") if sources else "")
        src_titles = " ".join(str(src.get("title") or "") for src in sources)
        d_det = classify_domain_and_lenses(
            region=lead_reg,
            beat=s.get("beat", ""),
            guide_slug=rt.get("guide_slug", ""),
            title=f"{s.get('headline', '')} {src_titles}".strip(),
            text=f"{s.get('claim', '')}\n{s.get('mechanism', '')}",
        )
        src_votes: list[tuple[dict, float]] = []
        for idx_s, src in enumerate(sources):
            sc = dec_by_id.get(str(src.get("item_id") or ""))
            if sc:
                w = 1.35 if idx_s == 0 or int(src.get("tier", 3)) == 1 else 1.0
                src_votes.append((sc, w))
        d = _apply_authoritative_domain(d_det, source_scores=src_votes)
        acc_id = allocate_accession_id(
            conn,
            edition_slug=edition_slug,
            object_kind="SOUNDING",
            object_key=str(s["packet_id"]),
            class_code=d["domain_code"],
        )
        s["accession_id"] = acc_id
        s["drawer_no"] = drawer_no
        s["domain_code"] = d["domain_code"]
        s["domain_slug"] = d["domain_slug"]
        s["domain_name"] = d["domain_name"]
        s["domain_confidence"] = d["domain_confidence"]
        s["secondary_domains"] = d["secondary_domains"]
        s["region_lens"] = d["region_lens"]
        s["india_lens"] = d["india_lens"]
        s["palette_family"] = d["palette_family"]
        s["catalogue_class"] = d["domain_code"]
        s["catalogue_class_name"] = d["domain_name"]
        s["secondary_classes"] = d["secondary_domains"]
        s["themes"] = d["themes"]

        for src in sources:
            prov = provenance_for_pedigree(src.get("pedigree", ""), int(src.get("tier", 3)))
            src["provenance_kind"] = prov["kind"]
            src["provenance_wash"] = prov["wash"]
            src["provenance_glyph"] = prov["glyph"]

        for q_i, r in enumerate(s.get("receipts") or [], 1):
            prov = provenance_for_pedigree(
                r.get("pedigree", ""),
                1 if r.get("pedigree") in ("CENTRAL_BANK", "WORKING_PAPER", "ACADEMIC_JOURNAL") else 2,
            )
            r["locator"] = f"{acc_id}·q{q_i}"
            r["provenance_kind"] = prov["kind"]
            r["provenance_wash"] = prov["wash"]
            r["provenance_glyph"] = prov["glyph"]

        figs = s.get("figures") or {}
        p_idx = 1
        for side in ("left", "right"):
            fig = figs.get(side)
            if isinstance(fig, dict):
                fig["locator"] = f"{acc_id}·p{p_idx}"
                p_idx += 1

        if isinstance(s.get("tripwire"), dict):
            s["tripwire"]["locator"] = f"{acc_id}·tw"

    for u in unheard_list:
        uid = str(u.get("item_id") or "")
        u_ctx = ctx_by_id.get(uid, {})
        u_region = u_ctx.get("region") or ("india" if "rbi" in str(u.get("source_name", "")).lower() else "")
        u_text = "\n".join(p for p in [u.get("verbatim_excerpt", ""), u.get("finding", ""), u_ctx.get("clean_text", "")[:2400]] if p)
        d_det = classify_domain_and_lenses(
            region=u_region,
            beat=u_ctx.get("beat") or u.get("beat", ""),
            title=u.get("title", ""),
            text=u_text,
        )
        llm_u = dec_by_id.get(uid) or (
            {"judge_backend": "minimax-m3.1-flash", "primary_class": u.get("catalogue_class"), "domain_confidence": u.get("domain_confidence", 0.7)}
            if u.get("catalogue_class") in CATALOGUE_CLASSES and u.get("catalogue_class") != "VA"
            else None
        )
        d = _apply_authoritative_domain(d_det, llm_score=llm_u)
        acc_id = allocate_accession_id(
            conn,
            edition_slug=edition_slug,
            object_kind="UNHEARD",
            object_key=str(u["item_id"]),
            class_code=d["domain_code"],
        )
        prov = provenance_for_pedigree(u.get("pedigree", ""), 1)
        u["accession_id"] = acc_id
        u["domain_code"] = d["domain_code"]
        u["domain_slug"] = d["domain_slug"]
        u["domain_name"] = d["domain_name"]
        u["secondary_domains"] = d["secondary_domains"]
        u["region_lens"] = d["region_lens"]
        u["india_lens"] = d["india_lens"]
        u["palette_family"] = d["palette_family"]
        u["catalogue_class"] = d["domain_code"]
        u["secondary_classes"] = d["secondary_domains"]
        u["themes"] = d["themes"]
        u["provenance_kind"] = prov["kind"]
        u["provenance_wash"] = prov["wash"]
        u["provenance_glyph"] = prov["glyph"]

    for ol in opening_lines:
        oid = str(ol.get("item_id") or "")
        ol_ctx = ctx_by_id.get(oid, {})
        ol_text = "\n".join(p for p in [ol.get("opening_line", ""), ol_ctx.get("clean_text", "")[:3200]] if p)
        d_det = classify_domain_and_lenses(
            region=ol_ctx.get("region") or "",
            beat=ol.get("beat", "") or ol_ctx.get("beat", ""),
            title=ol.get("title", ""),
            text=ol_text,
        )
        llm_ol = dec_by_id.get(oid) or (
            {"judge_backend": "minimax-m3.1-flash", "primary_class": ol.get("catalogue_class"), "domain_confidence": ol.get("domain_confidence", 0.7)}
            if ol.get("catalogue_class") in CATALOGUE_CLASSES and ol.get("catalogue_class") != "VA"
            else None
        )
        d = _apply_authoritative_domain(d_det, llm_score=llm_ol)
        acc_id = allocate_accession_id(
            conn,
            edition_slug=edition_slug,
            object_kind="OPENING_LINE",
            object_key=str(ol["item_id"]),
            class_code=d["domain_code"],
        )
        prov = provenance_for_pedigree(ol.get("pedigree", ""), 3)
        ol["accession_id"] = acc_id
        ol["domain_code"] = d["domain_code"]
        ol["domain_slug"] = d["domain_slug"]
        ol["domain_name"] = d["domain_name"]
        ol["secondary_domains"] = d["secondary_domains"]
        ol["region_lens"] = d["region_lens"]
        ol["india_lens"] = d["india_lens"]
        ol["palette_family"] = d["palette_family"]
        ol["catalogue_class"] = d["domain_code"]
        ol["secondary_classes"] = d["secondary_domains"]
        ol["themes"] = d["themes"]
        ol["provenance_kind"] = prov["kind"]
        ol["provenance_wash"] = prov["wash"]
        ol["provenance_glyph"] = prov["glyph"]

    deaccessioned_out: list[dict] = []
    for hs in held_soundings or []:
        hs_sources = hs.get("sources") or []
        hs_titles = " ".join(str(src.get("title") or "") for src in hs_sources)
        d_det = classify_domain_and_lenses(
            region="india" if hs.get("india_linked") else "",
            beat=hs.get("beat", ""),
            title=f"{hs.get('headline', '')} {hs_titles}".strip(),
            text=hs.get("claim", ""),
        )
        hs_votes = [
            (dec_by_id[str(src.get("item_id") or "")], 1.2 if i == 0 else 1.0)
            for i, src in enumerate(hs_sources)
            if str(src.get("item_id") or "") in dec_by_id
        ]
        d = _apply_authoritative_domain(d_det, source_scores=hs_votes)
        acc_id = allocate_accession_id(
            conn,
            edition_slug=edition_slug,
            object_kind="DEACCESSIONED",
            object_key=str(hs["packet_id"]),
            class_code=d["domain_code"],
        )
        hs["accession_id"] = acc_id
        hs["domain_code"] = d["domain_code"]
        hs["domain_name"] = d["domain_name"]
        hs["region_lens"] = d["region_lens"]
        hs["catalogue_class"] = d["domain_code"]
        hs["secondary_classes"] = d["secondary_domains"]
        deaccessioned_out.append(
            {
                "accession_id": acc_id,
                "packet_id": hs["packet_id"],
                "domain_code": d["domain_code"],
                "domain_name": d["domain_name"],
                "region_lens": d["region_lens"],
                "catalogue_class": d["domain_code"],
                "headline": hs.get("headline", ""),
                "reason": (hs.get("audit") or {}).get("critic_note") or "Held for human verification",
            }
        )

    emergent = discover_emergent_varia_clusters(conn)
    return {
        "drawer_no": drawer_no,
        "drawer_code": f"{drawer_no:03d}",
        "domains": CATALOGUE_CLASSES,
        "classes": CATALOGUE_CLASSES,
        "emergent_domain_proposals": emergent,
        "deaccessioned": deaccessioned_out,
    }
