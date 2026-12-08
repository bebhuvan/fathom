"""
Shared Editorial Text Hygiene, Boilerplate Stripping, URL Normalization & Language Gate (`fathom/desk/text_hygiene.py`).

Provides single-source-of-truth helpers consumed across ingestion (`urls.py`), triage (`decisions.py`),
clustering (`packets.py`, `stream.py`), and composition (`composer.py`):
  - `normalize_shared_article_url()`: strict shared-citation canonical key blocking platform auth,
    social share, legal, font, and image URLs so unrelated posts never merge on Substack/Reddit links.
  - `strip_leading_editorial_chrome()`: removes leading author notes, hiring blurbs, book-review metadata
    cards, Substack chrome, and ceremonial salutations while preserving verbatim substring fidelity.
  - `clean_snippet_for_llm()`: compact substantive lead excerpt for Stage-1 scoring & Stream deltas.
  - `is_non_english_text()`: high-precision language gate catching German/French/Spanish/non-Latin items.
"""

from __future__ import annotations

import re
import urllib.parse

from fathom.guards.epistemic_guard import normalize_for_grounding

SHARED_URL_SKIP_HOSTS = (
    "wikipedia.org",
    "wikimedia.org",
    "wiktionary.org",
    "youtube.com",
    "youtu.be",
    "open.spotify.com",
    "podcasts.apple.com",
    "amazon.com",
    "amzn.to",
    "goodreads.com",
    "bookshop.org",
    "archive.org",
    "twitter.com",
    "x.com",
    "bsky.app",
    "mastodon.social",
    "threads.net",
    "news.ycombinator.com",
    "techmeme.com",
    "mediagazer.com",
    "linkedin.com",
    "facebook.com",
    "instagram.com",
    "reddit.com",
    "t.me",
    "telegram.me",
    "wa.me",
    "api.whatsapp.com",
    "pinterest.com",
    "substack.com",
    "substackcdn.com",
    "news.google.com",
    "fonts.gstatic.com",
    "fonts.googleapis.com",
    "gettyimages.com",
    "shutterstock.com",
    "unsplash.com",
    "stripe.com",
    "razorpay.com",
    "gravatar.com",
    "creativecommons.org",
    "w3.org",
    "videojs.com",
    "whatsapp.com",
    "forms.office.com",
    "forms.gle",
    "docs.google.com",
    "t.co",
    "bit.ly",
    "tinyurl.com",
    "thehindugroup.com",
    "doubleclick.net",
    "google-analytics.com",
    "googletagmanager.com",
    "googlesyndication.com",
    "pubmatic.com",
    "tinypass.com",
    "piano.io",
    "chartbeat.com",
    "scorecardresearch.com",
)

GENERIC_PATH_SEGMENT_RE = re.compile(
    r"^/(?:sign-in|signin|login|logout|signup|sign-up|register|subscribe|unsubscribe|"
    r"privacy|privacy-policy|tos|terms|terms-of-use|terms-of-service|ccpa|cookie|cookies|"
    r"about|contact|submit|share|sharer|intent|preferences|podcasts?|app|get-started|"
    r"startups|search|feed|rss|wp-content|static|assets)(?:\.html?|\.php|\.aspx)?(?:/|$)"
    r"|^/(?:tag|tags|category|categories|topic|topics|author|authors)/[^/]+/?$",
    re.I,
)

STATIC_ASSET_EXT_RE = re.compile(
    r"\.(?:png|jpe?g|gif|webp|avif|svg|ico|woff2?|ttf|eot|otf|css|js|mp3|mp4|m4a|wav)(?:$|\?)",
    re.I,
)

OLD_PREPRINT_URL_RE = re.compile(r"arxiv\.org/(?:abs|pdf)/(?:0\d|1\d|2[0-4])\d{2}\.", re.I)


def clean_raw_outbound_url(raw_url: str) -> str:
    """Strip escaped JSON / HTML attribute debris accidentally attached to extracted URLs."""
    u = (raw_url or "").strip()
    if not u:
        return ""
    for sep in ('"', "\\", "{", "}", "<", ">"):
        if sep in u:
            u = u.split(sep, 1)[0]
    return u.rstrip(".,;)")


def normalize_shared_article_url(url: str) -> str:
    """
    Canonical `host/path` key for genuine shared external sources/articles.
    Returns `""` for platform chrome, auth/share links, static assets, social networks, and homepages.
    """
    cleaned = clean_raw_outbound_url(url)
    if not cleaned:
        return ""
    try:
        p = urllib.parse.urlsplit(cleaned)
    except Exception:
        return ""
    if p.scheme.lower() not in ("http", "https") or not p.netloc:
        return ""
    host = p.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = re.sub(r"/{2,}", "/", p.path).rstrip("/")
    if not path or len(path) < 4:
        return ""
    if any(host == h or host.endswith(f".{h}") for h in SHARED_URL_SKIP_HOSTS):
        return ""
    if STATIC_ASSET_EXT_RE.search(path):
        return ""
    if GENERIC_PATH_SEGMENT_RE.search(path):
        return ""
    if OLD_PREPRINT_URL_RE.search(cleaned):
        return ""
    # Preserve meaningful article query identifiers (e.g. `?id=...`, `?u=RePEc:...`, `?p=...`)
    if host in ("d.repec.org", "journals.plos.org") or path.endswith(".aspx"):
        q_pairs = urllib.parse.parse_qsl(p.query, keep_blank_values=False)
        keep_q = [(k, v) for k, v in q_pairs if k.lower() in ("id", "u", "p")]
        if keep_q:
            return f"{host}{path}?{urllib.parse.urlencode(keep_q)}"
    return f"{host}{path}"


AUTHOR_BYLINE_LINE_RE = re.compile(
    r"^(?:[Bb]y\s+)?[A-Z][a-z'’\-]+(?:\s+(?:[A-Z]\.|[A-Z][a-z'’\-]+|\([A-Za-z]+\))){1,3}"
    r"(?:\s*(?:,|•|\||—|–|-)\s*[^\n]{0,100})?$"
)

CHROME_EXACT_OR_PREFIX_RE = re.compile(
    r"^(?:table of contents|contents|listen (?:now|and watch)|watch on youtube|see the episode transcript|"
    r"episode transcript|timestamps?:|sponsored by|brought to you by|share|subscribe|upgrade to paid|"
    r"this article .*?will feature in|this (?:article|story|piece|post) was co-?published|"
    r"this (?:post|essay|article|piece) is (?:a )?part of|"
    r"thanks for reading|read in app|hello and welcome to|\(?(?:partial[- ])?crosspost\)?:|"
    r"photo by |photograph by |illustration by |art by |image:|source:|credit:|audio transcript|"
    r"layout menu|insert (?:paragraph|image|sidebar|ymal|newsletter|kee|pullquote|video)\b|"
    r"support sound science|donate today|lea en español|"
    r"(?:facebook|bluesky|twitter|linkedin|whatsapp|reddit|flipboard|email|print|republish)\s*$|"
    r"working paper\s*(?:no\.?|series)?\s*\d*|"
    r"arxiv:\d{4}\.\d+(?:v\d+)?\s*(?:announce type:\s*\w+)?|"
    r"link copied!?|advertisement|buy|being reviewed:?|book reviewed:?|"
    r"evening edition|morning edition|weekend edition|interviews?|essays?|letters?|"
    r"(?:introduction|background|overview|preface|abstract|summary|conclusion)\s*$|"
    r"keep reading with a|subscribe to .*? to keep reading|already a paid subscriber|"
    r"(?:\d+\.\s*)?(?:address by (?:mr|ms|mrs|dr|prof|shri|smt)\b|distinguished dignitaries|ladies and gentlemen|honourable|namaskar|"
    r"it (?:gives me|is my|is a) (?:great |immense )?(?:pleasure|privilege|honour|honor)|"
    r"i (?:congratulate|thank|extend my warm)|thank you for inviting|"
    r"a very good (?:morning|afternoon|evening)|good (?:morning|afternoon|evening)[,\s]|welcome address by ))",
    re.I,
)

META_CHROME_SENTENCE_RE = re.compile(
    r"(?:\b(?:i\s+haven['’]t\s+(?:released|posted|written)\s+anything\s+in\s+a\s+while|"
    r"sorry\s+for\s+(?:the\s+(?:late\s+post|delay|hiatus|silence)|not\s+posting)|"
    r"between\s+my\s+move\s+to\s+[^.]{2,40}\s+and\s+my\s+job|"
    r"my\s+sweet\s+(?:rabbit|dog|cat)|passed\s+away\s+at\s+the\s+age|"
    r"(?:is\s+expanding\s+its\s+team\s+and\s+hiring|is\s+looking\s+to\s+hire|we\s+are\s+hiring|"
    r"seeking\s+a\s+(?:researcher|senior\s+researcher|fellow|analyst|editor)|"
    r"see\s+the\s+announcement\s+below\s+for\s+details)|"
    r"this\s+(?:monthly|weekly|daily)\s+(?:report|roundup|newsletter|edition)\s+is\s+prepared\s+for|"
    r"this\s+(?:article|story|piece|post)\s+was\s+co-?published\s+with|"
    r"source:\s*wikimedia\s+commons|lightly\s+edited\.?\s*$|"
    r"housekeeping\s+note|before\s+we\s+get\s+started|"
    r"unlike\s+my\s+previous\s+writing\s+breaks|match\s+my\s+prior\s+cadence)\b"
    r"|^\s*(?:editor['’]?s?\s+note|author['’]?s?\s+note|note|housekeeping|disclosure|correction)\s*:)",
    re.I,
)

SHORT_DATE_OR_STAT_LINE_RE = re.compile(
    r"^(?:\d{1,2}[./-]\d{1,2}[./-]\d{2,4}|"
    r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2},?\s+\d{4}|"
    r"[∙•·]\s*(?:paid|free)|"
    r"\d{1,5}|"
    r"©\s*\d{4}.*)$",
    re.I,
)

PUBLISHER_YEAR_LINE_RE = re.compile(r"^[^.!?]{2,70},\s*(?:19|20)\d{2}\s*$")


def _strip_leading_chrome_sentences(para: str) -> str:
    """Drop leading housekeeping, hiatus-apology, hiring, or salutation sentences inside an opening paragraph."""
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"“‘'])", para) if s.strip()]
    while sents and (
        CHROME_EXACT_OR_PREFIX_RE.search(sents[0])
        or META_CHROME_SENTENCE_RE.search(sents[0])
        or AUTHOR_BYLINE_LINE_RE.match(sents[0])
    ):
        sents.pop(0)
    return " ".join(sents).strip()


def strip_leading_editorial_chrome(clean_text: str, title: str = "") -> str:
    """
    Return the substantive prose portion of `clean_text` with leading newsletter chrome,
    author hiatus/apology notes, hiring blurbs, book-review cards, and TOCs skipped.
    Preserves verbatim substring alignment for remaining paragraphs/sentences.
    """
    raw = (clean_text or "").strip()
    if not raw:
        return ""
    raw = re.sub(
        r"^\s*arXiv:\d{4}\.\d+(?:v\d+)?\s*(?:Announce Type:\s*[\w\-]+\s*)?(?:Abstract:\s*)?",
        "",
        raw,
        flags=re.I,
    )
    # Split on blank lines (`\n\n`) first so hard-wrapped HTML paragraphs (like Ken Shirriff) stay whole;
    # only peel off leading single-`\n` chrome lines (`Introduction\n...`, dates, bylines) before body starts.
    raw_paras = [p.strip() for p in re.split(r"\n\s*\n+", raw) if p.strip()]
    blocks: list[str] = []
    for p_idx, p in enumerate(raw_paras):
        sub_lines = [re.sub(r"\s+", " ", ln).strip() for ln in p.split("\n") if ln.strip()]
        if p_idx < 14 and len(sub_lines) > 1:
            is_review_head = bool(sub_lines and re.match(r"^(?:being\s+reviewed|book\s+reviewed)\s*:?$", sub_lines[0], re.I))
            is_cms_head = bool(sub_lines and re.match(r'^(?:layout\s+menu|insert\s+|credits?:|">)', sub_lines[0], re.I))
            # Peel genuine leading chrome/TOC/CMS/review-card lines while keeping hard-wrapped prose intact
            while sub_lines and (
                is_review_head
                and (len(sub_lines[0]) < 160 and (not sub_lines[0].endswith((".", "!", "?", "”", '"')) or len(sub_lines[0].split()) <= 5))
                or is_cms_head
                and (len(sub_lines[0]) < 220 and not sub_lines[0].endswith("."))
                or CHROME_EXACT_OR_PREFIX_RE.search(sub_lines[0])
                or META_CHROME_SENTENCE_RE.search(sub_lines[0])
                or SHORT_DATE_OR_STAT_LINE_RE.match(sub_lines[0])
                or PUBLISHER_YEAR_LINE_RE.match(sub_lines[0])
                or (AUTHOR_BYLINE_LINE_RE.match(sub_lines[0]) and len(sub_lines[0].split()) <= 6)
                or sub_lines[0].endswith("?")
            ):
                blocks.append(sub_lines.pop(0))
            if sub_lines:
                blocks.append(" ".join(sub_lines))
        else:
            blocks.append(" ".join(sub_lines))
    norm_title = normalize_for_grounding(title)

    # If a CMS header block (e.g. Knowable Magazine) repeats the article title inside the first 16 blocks,
    # jump cleanly past that header card so article prose begins after the title/byline/share stack.
    if norm_title:
        cms_seen = any("layout menu" in b.lower() or "insert paragraph" in b.lower() or "credit:" in b.lower() for b in blocks[:8])
        if cms_seen:
            for idx_t in range(min(18, len(blocks) - 1)):
                cand_b = blocks[idx_t]
                if len(cand_b) <= 180 and not cand_b.rstrip().endswith(".") and norm_title in normalize_for_grounding(cand_b):
                    blocks = blocks[idx_t + 1 :]
                    break

    # Detect Substack/essay auto-generated TOC (`Introduction ... Conclusion \n Introduction`) before body prose
    toc_end_idx = 0
    for idx in range(min(18, len(blocks))):
        low_i = blocks[idx].lower().strip()
        if idx > 0 and low_i in ("introduction", "background", "overview", "part i", "part 1", "i."):
            if any(blocks[j].lower().strip() in ("introduction", "conclusion", "table of contents", "contents") for j in range(idx)):
                toc_end_idx = idx + 1
        if low_i == "conclusion" and idx < 16 and len(blocks) > idx + 1:
            # Check if preceding lines were short TOC entries (< 140 chars)
            if all(len(blocks[k]) < 140 for k in range(1, idx)):
                toc_end_idx = idx + 1
    if toc_end_idx > 0 and toc_end_idx < len(blocks) - 1:
        if blocks[toc_end_idx].lower().strip() in ("introduction", "background", "overview"):
            toc_end_idx += 1
        blocks = blocks[toc_end_idx:]

    skip_toc_mode = False
    in_review_card = False
    kept_blocks: list[str] = []
    started_body = False

    for idx_b, b in enumerate(blocks):
        if started_body:
            kept_blocks.append(b)
            continue

        low = b.lower().strip()
        if low in ("table of contents", "contents"):
            skip_toc_mode = True
            continue
        if skip_toc_mode:
            if len(b) < 95 and len(b.split()) <= 14:
                continue
            skip_toc_mode = False

        # Drop an entire leading `Note:` / `Editor's note:` / hiring-blurb paragraph when body prose follows
        if idx_b + 1 < len(blocks) and re.match(
            r"^(?:editor['’]?s?\s+note|author['’]?s?\s+note|note|housekeeping|disclosure|correction)\s*:",
            low,
        ):
            continue
        if idx_b + 1 < len(blocks) and re.search(
            r"\b(?:is\s+expanding\s+its\s+team\s+and\s+hiring|is\s+looking\s+to\s+hire|we\s+are\s+hiring|this\s+(?:monthly|weekly)\s+report\s+is\s+prepared\s+for)\b",
            low,
        ):
            continue

        if re.match(r"^(?:being\s+reviewed|book\s+reviewed)\s*:?$", low):
            in_review_card = True
            continue
        if in_review_card:
            if low in ("buy", "advertisement", "share") or PUBLISHER_YEAR_LINE_RE.match(b):
                if low == "advertisement":
                    in_review_card = False
                continue
            # Book title / subtitle / author line inside review card (typically lacks sentence-ending punctuation)
            if len(b) < 160 and not b.endswith((".", "!", "?", "”", '"')):
                continue
            in_review_card = False

        if CHROME_EXACT_OR_PREFIX_RE.search(b) or SHORT_DATE_OR_STAT_LINE_RE.match(b):
            continue
        if norm_title and normalize_for_grounding(b) == norm_title:
            continue
        if b.startswith(("(", "[", "http://", "https://", "©")):
            continue
        if AUTHOR_BYLINE_LINE_RE.match(b) and len(b.split()) <= 6 and not b.endswith("."):
            continue

        # Short title-like header/deck line without sentence punctuation right before body starts
        if len(b) < 95 and len(b.split()) <= 12 and not b.endswith((".", "!", "?", ":", "”", '"')) and not re.search(r"\b(?:is|are|was|were|has|have|had|will|can|could|would|should|do|does|did)\b", low):
            continue

        cleaned_b = _strip_leading_chrome_sentences(b)
        if not cleaned_b:
            continue
        # If the whole block was an apology/hiring/housekeeping blurb, skip it and keep scanning
        if META_CHROME_SENTENCE_RE.search(cleaned_b):
            continue
        if len(cleaned_b) < 42 or len(cleaned_b.split()) < 7:
            continue

        started_body = True
        kept_blocks.append(cleaned_b)

    if kept_blocks:
        return "\n\n".join(kept_blocks)
    return raw


def clean_snippet_for_llm(clean_text: str, title: str = "", max_chars: int = 500) -> str:
    """Return compact post-boilerplate substantive prose snippet for LLM scoring and Stream deltas."""
    body = strip_leading_editorial_chrome(clean_text, title=title)
    flat = re.sub(r"\s+", " ", body).strip()
    return flat[:max_chars]


_LANG_TAG_RE = re.compile(r"\((?:german|french|spanish|portuguese|japanese|chinese|italian|dutch)\)\s*$", re.I)

_DE_STOPWORDS = frozenset(
    "der die das den dem des ein eine einer einem einen und oder für mit auf von zu zur zum im in an am als ist sind war werden wird nicht auch nach bei aus über durch sich nach".split()
)
_FR_STOPWORDS = frozenset(
    "le la les des une un du au aux et ou pour dans avec sur par est sont été cette ces qui que pas plus chez entre".split()
)
_ES_PT_STOPWORDS = frozenset(
    "el la los las una uno unos unas para con por como pero sobre entre más también según que del al não uma para com são mais pela pelo".split()
)
_EN_ANCHOR_WORDS = frozenset(
    "the and of to in for that is on with as are was by from this at an have be not or it we they will can".split()
)


def is_non_english_text(title: str, clean_text: str = "") -> bool:
    """
    Detect clearly non-English articles (e.g., German Verfassungsblog posts, non-English RePEc abstracts,
    or non-Latin scripts) while preserving English essays that quote foreign names or short phrases.
    """
    t = (title or "").strip()
    if _LANG_TAG_RE.search(t):
        return True

    lead = clean_snippet_for_llm(clean_text, title=t, max_chars=550)
    sample = f"{t} {lead[:350]}".strip()
    alpha_chars = [ch for ch in sample if ch.isalpha()]
    if alpha_chars:
        non_latin = sum(1 for ch in alpha_chars if ord(ch) > 0x024F)
        if len(alpha_chars) >= 16 and (non_latin / len(alpha_chars)) > 0.25:
            return True

    t_words = re.findall(r"[a-zA-Zäöüßéèêàâùûôîçñáéíóúãõ]{2,}", t.lower())
    s_words = re.findall(r"[a-zA-Zäöüßéèêàâùûôîçñáéíóúãõ]{2,}", sample.lower())
    if not s_words:
        return False

    en_hits = sum(1 for w in s_words if w in _EN_ANCHOR_WORDS)
    t_en = sum(1 for w in t_words if w in _EN_ANCHOR_WORDS)

    for sw_set in (_DE_STOPWORDS, _FR_STOPWORDS, _ES_PT_STOPWORDS):
        t_hits = sum(1 for w in t_words if w in sw_set)
        s_hits = sum(1 for w in s_words if w in sw_set)
        # Note: some short words like `in`, `an`, `par` could overlap; remove shared English tokens
        t_strict = sum(1 for w in t_words if w in sw_set and w not in _EN_ANCHOR_WORDS)
        s_strict = sum(1 for w in s_words if w in sw_set and w not in _EN_ANCHOR_WORDS)
        if t_strict >= 2 and t_strict >= t_en:
            return True
        if s_strict >= 4 and s_strict > en_hits:
            return True
        if t_hits >= 1 and s_strict >= 3 and s_strict >= en_hits:
            return True
    return False
