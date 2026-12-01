"""Build the four v20 home-page directions from the pipeline's real output.

Run from the repository root:  python3 design/v20/build.py
Reads data/site_cache/*.json, writes design/v20/{a-counter,b-rose,c-index,d-words}.html.
Nothing here is invented: every headline, quote, count and test comes from the cache.
"""

import html
import json
import math
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
CACHE = ROOT / "data" / "site_cache"

edition = json.loads((CACHE / "latest_edition.json").read_text())
stream = json.loads((CACHE / "stream.json").read_text())
threads = json.loads((CACHE / "threads.json").read_text())["threads"]
network = json.loads((CACHE / "network.json").read_text())

ORDER = ["EC", "GP", "AI", "EN", "SC", "HI", "SO", "VA"]
NAMES = {
    "EC": "Economy & markets",
    "GP": "Geopolitics",
    "AI": "AI & computing",
    "EN": "Energy & minerals",
    "SC": "Science",
    "HI": "History & institutions",
    "SO": "Society",
    "VA": "Other",
}
SHORT = {
    "EC": "Economy",
    "GP": "Geopolitics",
    "AI": "AI",
    "EN": "Energy",
    "SC": "Science",
    "HI": "History",
    "SO": "Society",
    "VA": "Other",
}
WASH = {"institution": "inst", "research": "res", "analyst": "ind", "writer": "ind", "essayist": "ind"}
KIND = {
    "institution": "institution",
    "research": "research paper",
    "analyst": "analyst",
    "writer": "independent writer",
    "essayist": "essayist",
}
GLYPH_WASH = {"■": "inst", "▲": "res", "◆": "ind", "●": "ind", "○": "ind"}
STATE = {"HOLDING": ("Still holds", "ok"), "STRAINED": ("Under pressure", "warn"), "TRIPPED": ("Proved wrong", "bad")}


def e(text):
    return html.escape(str(text), quote=True)


def day(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).strftime("%-d %b %Y")


def long_day(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).strftime("%A %-d %B %Y")


def sentence_case(headline):
    """Pipeline headlines are in title case; in a running sentence they read as a list of titles.
    Lower-case every word except acronyms. A real port needs the pipeline to send proper nouns."""
    words = headline.split(" ")
    out = []
    for i, w in enumerate(words):
        if i == 0:
            out.append(w)
        elif re.fullmatch(r"[A-Z]{2,}[a-z]?", w.strip(",;:")):
            out.append(w)
        else:
            out.append(w.lower())
    return " ".join(out)


def lower_first(text):
    return text[0].lower() + text[1:] if len(text) > 1 and not text[1].isupper() else text


def first_sentence(text):
    m = re.match(r"(.+?[.!?])(\s|$)", text.strip())
    return m.group(1) if m else text


def title_and_authors(title):
    if " -- by " in title:
        t, a = title.split(" -- by ", 1)
        return t.strip(" -–"), a
    return title.strip(" -–"), ""


def plural(n, one, many):
    return f"{n} {one if n == 1 else many}"


# ---------------------------------------------------------------- the edition, in reader words

EDITION_NO = edition["catalogue"]["drawer_no"]
DATE = long_day(edition["generated_at"])
counts = edition["telemetry"]

stories = []
for s in edition["soundings"]:
    if s["editorial_status"] != "READY":
        continue
    sources = s["sources"]
    stories.append(
        {
            "subj": s["catalogue_class"],
            "headline": s["headline"],
            "sentence": sentence_case(s["headline"]),
            "claim": re.sub(r"\s*\[\d+\]", "", s["claim"]),
            "quotes": [
                {
                    "text": r["quote"],
                    "kind": r["provenance_kind"],
                    "glyph": r["provenance_glyph"],
                    "source": r["source_name"],
                    "url": r["url"],
                }
                for r in s["receipts"]
                if r["verified"]
            ],
            "sources": [
                {"name": x["source_name"], "title": x["title"], "glyph": x["provenance_glyph"], "url": x["url"]}
                for x in sources
            ],
            "test": s["tripwire"]["condition"],
            "watching": s["tripwire"]["watching"],
            "state": s["tripwire"]["status"],
        }
    )

research = [
    {
        "subj": u["catalogue_class"],
        "title": title_and_authors(u["title"])[0],
        "authors": title_and_authors(u["title"])[1],
        "source": u["source_name"],
        "kind": u["provenance_kind"],
        "glyph": u["provenance_glyph"],
        "url": u["url"],
        "words": first_sentence(u["verbatim_excerpt"]),
        "ours": u["why_it_matters"],
        "overlap": u["max_blog_overlap"],
        "date": day(u["published_at"]),
    }
    for u in edition["unheard"]
]

reads = [
    {
        "subj": u["catalogue_class"],
        "title": u["title"],
        "source": u["source_name"],
        "kind": u["provenance_kind"],
        "glyph": u["provenance_glyph"],
        "url": u["url"],
        "words": u["opening_line"],
        "minutes": u["read_minutes"],
    }
    for u in edition["opening_lines"]
]

log = [
    {
        "subj": x["catalogue_class"],
        "line": x["delta_line"],
        "source": x["lead_link"]["source_name"],
        "glyph": x["lead_link"]["provenance_glyph"],
        "url": x["lead_link"].get("article_url") or x["lead_link"]["url"],
    }
    for x in stream["entries"]
]
log_sources = len({x["source"] for x in log})

pulled = edition["catalogue"]["deaccessioned"]
question_subj = {n["slug"]: n["catalogue_class"] for n in network["nodes"]}
questions = [{"q": t["question"], "subj": question_subj.get(t["slug"], "VA")} for t in threads]
connections = len(network["edges"])


def coverage(overlap):
    if overlap < 0.35:
        return "Barely covered elsewhere"
    if overlap <= 0.6:
        return "Some coverage elsewhere"
    return "Widely covered"


def per_subject():
    tally = {c: {"stories": 0, "research": 0, "reads": 0, "log": 0} for c in ORDER}
    for s in stories:
        tally[s["subj"]]["stories"] += 1
    for r in research:
        tally[r["subj"]]["research"] += 1
    for r in reads:
        tally[r["subj"]]["reads"] += 1
    for x in log:
        tally[x["subj"]]["log"] += 1
    return tally


TALLY = per_subject()


def tally_words(t):
    parts = []
    if t["stories"]:
        parts.append(plural(t["stories"], "story", "stories"))
    if t["research"]:
        parts.append(plural(t["research"], "research paper", "research papers"))
    if t["reads"]:
        parts.append(plural(t["reads"], "long read", "long reads"))
    if t["log"]:
        parts.append(plural(t["log"], "log line", "log lines"))
    return " · ".join(parts) if parts else "Nothing today"


# ---------------------------------------------------------------- shared look

BASE_CSS = """
@font-face{font-family:"Funnel Display";src:url(fonts/funnel-display-latin-wght-normal.woff2) format("woff2");font-weight:300 800;font-display:swap}
@font-face{font-family:"Funnel Sans";src:url(fonts/funnel-sans-latin-wght-normal.woff2) format("woff2");font-weight:300 800;font-display:swap}
@font-face{font-family:"Funnel Sans";src:url(fonts/funnel-sans-latin-wght-italic.woff2) format("woff2");font-weight:300 800;font-style:italic;font-display:swap}
@font-face{font-family:"Spline Sans Mono";src:url(fonts/spline-sans-mono-latin-400-normal.woff2) format("woff2");font-weight:400;font-display:swap}
@font-face{font-family:"Spline Sans Mono";src:url(fonts/spline-sans-mono-latin-500-normal.woff2) format("woff2");font-weight:500;font-display:swap}
:root{
 --desk:#f2f3f6;--paper:#fff;--ink:#15171c;--ink2:#33363f;--mute:#5b5f6e;--faint:#8a8d9a;--line:#e6e7ec;--edge:#d9dbe2;--lit:#f6f7fa;
 --ec:#a6eacb;--ec-ink:#0a7650;--gp:#d6f0a0;--gp-ink:#4d7200;--ai:#d7caff;--ai-ink:#5a3dd0;--en:#b8dcff;--en-ink:#1c62a6;
 --sc:#a3e6e6;--sc-ink:#0b6b6b;--hi:#ffc6a0;--hi-ink:#b04d12;--so:#ffbdb4;--so-ink:#b3261e;--va:#d5dae3;--va-ink:#4a5568;
 --w-inst:#cfe0ff;--w-inst-ink:#2756c8;--w-res:#ffe98c;--w-res-ink:#8a6400;--w-ind:#ffd0e0;--w-ind-ink:#bd2d62;
 --ok:#0a7650;--warn:#9a6500;--bad:#d23a2a;
 --p-bg:#15171c;--p-ink:#eef0f4;--p-mute:#a3a7b6;--p-line:#2c303b;--p-ok:#5fd6a3;--p-warn:#f2b84b;--p-bad:#ff7a6b;
 --f-disp:"Funnel Display","Helvetica Neue",Arial,sans-serif;--f-text:"Funnel Sans","Helvetica Neue",Arial,sans-serif;--f-util:"Spline Sans Mono",ui-monospace,Menlo,monospace;
 --pad:64px;
}
.c-ec{--c:var(--ec);--ci:var(--ec-ink);--slot:0}.c-gp{--c:var(--gp);--ci:var(--gp-ink);--slot:1}
.c-ai{--c:var(--ai);--ci:var(--ai-ink);--slot:2}.c-en{--c:var(--en);--ci:var(--en-ink);--slot:3}
.c-sc{--c:var(--sc);--ci:var(--sc-ink);--slot:4}.c-hi{--c:var(--hi);--ci:var(--hi-ink);--slot:5}
.c-so{--c:var(--so);--ci:var(--so-ink);--slot:6}.c-va{--c:var(--va);--ci:var(--va-ink);--slot:7}
.inst{--hl:var(--w-inst);--wi:var(--w-inst-ink)}.res{--hl:var(--w-res);--wi:var(--w-res-ink)}.ind{--hl:var(--w-ind);--wi:var(--w-ind-ink)}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;scroll-behavior:auto}
body{margin:0;background:var(--desk);color:var(--ink);font:400 18px/1.6 var(--f-text);-webkit-font-smoothing:antialiased;font-variant-numeric:lining-nums}
a{color:inherit;text-decoration-thickness:1px;text-underline-offset:.18em}
h1,h2,h3,p,blockquote,ul,ol,figure{margin:0}
ul,ol{padding:0;list-style:none}
.mono{font:400 13px/1.5 var(--f-util);color:var(--mute)}
.mono b{font-weight:500;color:var(--ink)}
.g{font-style:normal;font-family:var(--f-util);color:var(--wi,var(--mute));font-size:.8em}
.w{font-style:italic;background:var(--hl);-webkit-box-decoration-break:clone;box-decoration-break:clone;padding:.02em .2em;border-radius:1px}
.ul{text-decoration:underline;text-decoration-color:var(--c);text-decoration-thickness:.16em;text-underline-offset:.11em;text-decoration-skip-ink:none}
.ul:hover{text-decoration-color:var(--ci)}
.top{max-width:1260px;margin:0 auto;padding:22px 24px;display:flex;justify-content:space-between;align-items:center;gap:24px}
.word{font:700 25px/1 var(--f-disp);letter-spacing:-.03em;text-decoration:none;display:flex;gap:10px;align-items:center}
.word i{display:flex;gap:2px}.word i b{width:5px;height:19px;border-radius:1px;background:var(--c)}
.nav{display:flex;flex-wrap:wrap;gap:6px 22px;font-size:15px}
.nav a{text-decoration:none;color:var(--ink2)}.nav a[aria-current]{color:var(--ink);font-weight:600}
.file{max-width:1260px;margin:0 auto;padding:0 24px 96px;display:grid;grid-template-columns:minmax(0,1fr) 132px}
.paper{grid-column:1;grid-row:1;background:var(--paper);border:1px solid var(--edge);padding:var(--pad);min-width:0}
.tabs{grid-column:2;grid-row:1;position:sticky;top:24px;align-self:start;margin-top:56px;display:flex;flex-direction:column;gap:6px}
.tabs a{display:block;margin-left:-1px;padding:10px 14px 10px 16px;background:var(--lit);border:1px solid var(--edge);border-left:0;border-radius:0 8px 8px 0;font:500 14px/1.25 var(--f-text);text-decoration:none;color:var(--ink2)}
.tabs a:first-child{background:var(--paper);color:var(--ink);font-weight:600}
.tabs a:hover{color:var(--ink);background:var(--paper)}
.dateline{display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap}
.kicker{font:500 22px/1.3 var(--f-disp);letter-spacing:-.01em;color:var(--mute)}
.sec{margin-top:128px;scroll-margin-top:24px}
.sh{font:500 44px/1.08 var(--f-disp);letter-spacing:-.03em}
.sh small{font:400 18px/1 var(--f-text);letter-spacing:0;color:var(--mute);margin-left:12px;vertical-align:.5em}
.lede{font-size:19px;color:var(--ink2);max-width:40em;margin-top:12px}

/* a story is a file folder: a tab at its subject's place, a body that holds the story */
.folders{display:flex;flex-direction:column;gap:48px;margin-top:48px}
.ftab{display:inline-flex;align-items:center;gap:8px;margin-left:calc((100% - 220px) * var(--slot) / 7);min-width:220px;padding:10px 22px 8px;background:var(--c);color:var(--ink);font:600 16px/1.2 var(--f-disp);letter-spacing:-.005em;text-decoration:none;clip-path:polygon(10px 0,calc(100% - 10px) 0,100% 100%,0 100%);border-radius:6px 6px 0 0}
.fbody{border:1px solid var(--edge);border-top:4px solid var(--c);background:var(--paper);padding:36px 40px 0}
.fgrid{display:grid;grid-template-columns:minmax(0,7fr) minmax(0,5fr);gap:48px}
.fh{font:500 38px/1.1 var(--f-disp);letter-spacing:-.03em}
.fh a{text-decoration:none}.fh a:hover{text-decoration:underline;text-decoration-thickness:2px}
.claim{margin-top:16px;font-size:19px;color:var(--ink2)}
.q{font-size:20px;line-height:1.5}
.q + .q{margin-top:20px}
.cite{display:block;margin-top:8px;font:400 14px/1.4 var(--f-text);color:var(--mute);font-style:normal}
.cite a{color:var(--mute)}
.ffoot{display:flex;justify-content:space-between;align-items:center;gap:16px;flex-wrap:wrap;margin:32px -40px 0;padding:16px 40px;border-top:1px solid var(--line);font-size:15px}
.ffoot .go{font-weight:600;text-decoration:none}.ffoot .go:hover{text-decoration:underline}
.state{display:inline-flex;align-items:center;gap:8px;font-weight:600;color:var(--ok)}
.state::before{content:"";width:9px;height:9px;border-radius:50%;background:currentColor}
.state.warn{color:var(--warn)}.state.bad{color:var(--bad)}
.glyphs{letter-spacing:.2em;font-family:var(--f-util);font-size:13px}

/* the one dark panel */
.panel{background:var(--p-bg);color:var(--p-ink);margin-left:calc(var(--pad) * -1);margin-right:calc(var(--pad) * -1);padding:var(--pad)}
.panel .kicker{color:var(--p-mute)}
.panel .sh{color:var(--p-ink)}
.panel .state{color:var(--p-ok)}
.panel .state.warn{color:var(--p-warn)}.panel .state.bad{color:var(--p-bad)}
.tally{display:flex;gap:40px;flex-wrap:wrap}
.tally div{display:flex;flex-direction:column}
.tally b{font:300 64px/1 var(--f-disp);letter-spacing:-.04em}
.tally span{font-size:15px;color:var(--p-mute);margin-top:6px}
.tally .warn b{color:var(--p-warn)}.tally .bad b{color:var(--p-bad)}
.tests{margin-top:48px;display:flex;flex-direction:column;gap:40px}
.test{display:grid;grid-template-columns:200px minmax(0,1fr);gap:32px;padding-top:28px;border-top:1px solid var(--p-line)}
.test .who{font:600 15px/1.3 var(--f-disp);color:var(--c)}
.test p{font:400 26px/1.3 var(--f-disp);letter-spacing:-.015em}
.test dl{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:6px 20px;margin:16px 0 0;font-size:15px}
.test dt{color:var(--p-mute)}.test dd{margin:0}

/* the lower half: research, long reads, more to explore, how it was made */
.research{margin-top:48px;display:flex;flex-direction:column;gap:64px}
.rs{display:grid;grid-template-columns:240px minmax(0,1fr);gap:40px}
.rs .meta{display:flex;flex-direction:column;gap:10px;font-size:15px;color:var(--mute)}
.chip{display:inline-block;align-self:flex-start;padding:3px 10px;background:var(--c);color:var(--ink);font:600 13px/1.4 var(--f-disp);border-radius:4px}
.rs h3{font:500 28px/1.15 var(--f-disp);letter-spacing:-.02em}
.rs h3 a{text-decoration:none}.rs h3 a:hover{text-decoration:underline}
.rs .q{margin-top:16px}
.rs .ours{margin-top:14px;font-size:17px;color:var(--ink2)}
.cov{display:flex;align-items:center;gap:8px}
.reads{margin-top:48px;display:grid;grid-template-columns:1fr 1fr;gap:56px 64px}
.rd .q{font-size:23px;line-height:1.45}
.rd .by{margin-top:14px;font-size:15px;color:var(--mute);display:flex;flex-direction:column;gap:6px}
.rd .by a{color:var(--ink);font-weight:600;text-decoration:none}.rd .by a:hover{text-decoration:underline}
.more{margin-top:40px;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:48px}
.more a{text-decoration:none;display:block}
.more h3{font:500 30px/1.1 var(--f-disp);letter-spacing:-.02em}
.more a:hover h3{text-decoration:underline;text-decoration-thickness:2px}
.more p{margin-top:10px;font-size:16px;color:var(--ink2)}
.sbar{display:flex;height:14px;margin-top:18px;gap:2px}
.sbar i{background:var(--c);display:block}
.made{margin-top:28px;font:400 30px/1.4 var(--f-disp);letter-spacing:-.015em;max-width:30em;color:var(--ink2)}
.made b{font-weight:500;color:var(--ink)}
.pulled{margin-top:32px;display:grid;grid-template-columns:240px minmax(0,1fr);gap:40px;font-size:16px;color:var(--ink2)}
.pulled s{font:500 22px/1.3 var(--f-disp);color:var(--ink);text-decoration-thickness:2px}
.pulled p{margin-top:8px;max-width:44em}
.foot{max-width:1260px;margin:0 auto;padding:0 24px 64px;font-size:14px;color:var(--mute);display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap}

@media (max-width:1100px){
 .fgrid{grid-template-columns:1fr;gap:28px}
}
@media (max-width:860px){
 :root{--pad:20px}
 body{font-size:17px}
 .top{padding:16px;flex-direction:column;align-items:flex-start;gap:12px}
 .nav{gap:4px 16px;font-size:14px}
 .file{display:block;padding:0}
 .paper{border-left:0;border-right:0;padding-top:28px}
 .tabs{position:sticky;top:0;z-index:5;flex-direction:row;overflow-x:auto;margin:0;gap:0;padding:0 16px;background:var(--desk);border-top:1px solid var(--edge);scrollbar-width:none}
 .tabs a{margin:0 4px 0 0;border:1px solid var(--edge);border-bottom:0;border-radius:8px 8px 0 0;padding:9px 13px 8px;white-space:nowrap;font-size:13px;flex:none}
 .sec{margin-top:96px}
 .sh{font-size:34px}
 .ftab{min-width:0;margin-left:0;padding:9px 18px 7px;font-size:15px}
 .fbody{padding:24px 20px 0}
 .fh{font-size:29px}
 .claim{font-size:17px}
 .q{font-size:18px}
 .ffoot{margin:24px -20px 0;padding:14px 20px}
 .tally{gap:28px}.tally b{font-size:48px}
 .test{grid-template-columns:1fr;gap:12px}
 .test p{font-size:22px}
 .rs,.pulled{grid-template-columns:1fr;gap:14px}
 .rs .meta{flex-direction:row;flex-wrap:wrap;align-items:center;gap:8px 14px}
 .rs h3{font-size:24px}
 .reads{grid-template-columns:1fr;gap:44px}
 .rd .q{font-size:20px}
 .more{grid-template-columns:1fr;gap:36px}
 .more h3{font-size:27px}
 .made{font-size:23px}
 .foot{padding:24px 16px 48px}
}
"""


def wordmark():
    bars = "".join(f'<b class="c-{c.lower()}"></b>' for c in ["EC", "GP", "AI", "EN"])
    return f'<a class="word" href="#"><i aria-hidden="true">{bars}</i>Fathom</a>'


def topbar():
    links = ["Today", "Today’s log", "Ongoing questions", "Connections", "Past editions", "Search"]
    items = "".join(
        f'<a href="#"{" aria-current=\"page\"" if i == 0 else ""}>{e(l)}</a>' for i, l in enumerate(links)
    )
    return f'<header class="top">{wordmark()}<nav class="nav" aria-label="Site">{items}</nav></header>'


def section_tabs(tabs, extra_class=""):
    links = "".join(f'<a href="{h}"{(" class=" + chr(34) + c + chr(34)) if c else ""}>{l}</a>' for h, l, c in tabs)
    return f'<nav class="tabs {extra_class}" aria-label="On this page">{links}</nav>'


def default_tabs():
    t = [("#s-today", "Today", ""), ("#s-stories", "Stories", ""), ("#s-tests", "Tests", ""), ("#s-more", "More", "")]
    if research:
        t.append(("#s-research", "Research", ""))
    if reads:
        t.append(("#s-reads", "Long reads", ""))
    t.append(("#s-made", "How it was made", ""))
    return t


def quote(q, cls="q", cite=True):
    c = (
        f'<span class="cite"><span class="g" aria-hidden="true">{q["glyph"]}</span> '
        f'<a href="{e(q["url"])}" rel="noopener">{e(q["source"])}</a></span>'
        if cite
        else ""
    )
    return f'<blockquote class="{cls} {WASH[q["kind"]]}"><span class="w">{e(q["text"])}</span>{c}</blockquote>'


def state_label(s):
    label, tone = STATE[s]
    return f'<span class="state {tone}">{label}</span>'


def folder(s, body_extra=""):
    c = s["subj"].lower()
    quotes = "".join(quote(q) for q in s["quotes"])
    glyphs = "".join(
        f'<span class="{WASH[k]} g">{g}</span>' for k, g in [(q["kind"], q["glyph"]) for q in s["quotes"]][:0]
    )
    srcs = " ".join(x["glyph"] for x in s["sources"])
    return f"""
<article class="folder c-{c}">
 <a class="ftab" href="#">{e(NAMES[s["subj"]])}</a>
 <div class="fbody">
  <div class="fgrid">
   <div><h3 class="fh"><a href="#">{e(s["headline"])}</a></h3><p class="claim">{e(s["claim"])}</p></div>
   <div>{quotes}</div>
  </div>{body_extra}
  <div class="ffoot"><span>{plural(len(s["sources"]), "source", "sources")} <span class="glyphs" aria-hidden="true">{srcs}</span> · Test: {state_label(s["state"])}</span><a class="go" href="#">Read the story →</a></div>
 </div>
</article>"""


def tests_block():
    n = len(stories)
    warn = sum(1 for s in stories if s["state"] == "STRAINED")
    bad = sum(1 for s in stories if s["state"] == "TRIPPED")
    rows = "".join(
        f"""<div class="test c-{s["subj"].lower()}"><div class="who">{e(NAMES[s["subj"]])}<br>{state_label(s["state"])}</div>
<div><p>{e(s["test"])}.</p><dl><dt>Story</dt><dd>{e(s["headline"])}</dd><dt>We’re checking</dt><dd>{e(s["watching"])}</dd></dl></div></div>"""
        for s in stories
    )
    tally = f"""<div class="tally"><div><b>{n}</b><span>{"test" if n == 1 else "tests"}</span></div><div class="warn"><b>{warn}</b><span>under pressure</span></div><div class="bad"><b>{bad}</b><span>proved wrong</span></div></div>"""
    return tally, f'<div class="tests">{rows}</div>'


def research_block():
    items = ""
    for r in research:
        items += f"""<article class="rs c-{r["subj"].lower()} {WASH[r["kind"]]}">
 <div class="meta"><span class="chip">{e(NAMES[r["subj"]])}</span><span><span class="g">{r["glyph"]}</span> {e(r["source"])}</span><span class="cov">{coverage(r["overlap"])} <span class="mono">{r["overlap"]:.2f}</span></span></div>
 <div><h3><a href="{e(r["url"])}" rel="noopener">{e(r["title"])}</a></h3>
 <blockquote class="q"><span class="w">{e(r["words"])}</span></blockquote>
 <p class="ours">{e(r["ours"])}</p></div>
</article>"""
    return f'<div class="research">{items}</div>'


def reads_block():
    items = ""
    for r in reads:
        items += f"""<article class="rd c-{r["subj"].lower()} {WASH[r["kind"]]}">
 <blockquote class="q"><span class="w">{e(r["words"])}</span></blockquote>
 <div class="by"><a href="{e(r["url"])}" rel="noopener">{e(r["title"])}</a><span><span class="g">{r["glyph"]}</span> {e(r["source"])} · {r["minutes"]} min · <span class="chip">{e(NAMES[r["subj"]])}</span></span></div>
</article>"""
    return f'<div class="reads">{items}</div>'


def subject_bar(counter):
    total = sum(counter.values()) or 1
    return '<div class="sbar" aria-hidden="true">' + "".join(
        f'<i class="c-{c.lower()}" style="flex:{counter[c]}"></i>' for c in ORDER if counter.get(c)
    ) + "</div>"


def more_block():
    log_by = {c: sum(1 for x in log if x["subj"] == c) for c in ORDER}
    q_by = {c: sum(1 for x in questions if x["subj"] == c) for c in ORDER}
    return f"""<div class="more">
<a href="#"><h3>Today’s log</h3><p>{len(log)} lines from {log_sources} sources: everything that came in worth noting, one line each.</p>{subject_bar(log_by)}</a>
<a href="#"><h3>Ongoing questions</h3><p>{len(questions)} questions we follow for months. Every story belongs to one.</p>{subject_bar(q_by)}</a>
<a href="#"><h3>Connections map</h3><p>{len(questions)} questions on one ring, {plural(connections, "connection", "connections")} that held up.</p></a>
</div>"""


def made_block():
    p = pulled[0] if pulled else None
    pulled_html = ""
    if p:
        reason = first_sentence(p["reason"])
        pulled_html = f"""<div class="pulled"><span>Pulled before publishing</span><div><s>{e(p["headline"])}</s><p>Why: {e(reason)}</p></div></div>"""
    return f"""<p class="made">We checked <b>{counts["feeds_checked"]}</b> sources, kept <b>{counts["items_kept"]}</b> items and set <b>{counts["noise_filtered"]}</b> aside as noise. We drafted <b>{counts["stories_drafted"]}</b> {"story" if counts["stories_drafted"] == 1 else "stories"}, had each checked by a second AI model from a different company, checked <b>{counts["quotes_verified"]}</b> quotes word for word, and published <b>{len(stories)}</b>.</p>{pulled_html}"""


def lower_half(include_research=True, include_reads=True):
    out = f"""<section class="sec" id="s-more"><h2 class="sh">More to explore</h2>{more_block()}</section>"""
    if include_research and research:
        out += f"""<section class="sec" id="s-research"><h2 class="sh">Overlooked research <small>{len(research)}</small></h2>
<p class="lede">Research almost nobody else wrote about. Its own words first, then ours.</p>{research_block()}</section>"""
    if include_reads and reads:
        out += f"""<section class="sec" id="s-reads"><h2 class="sh">Long reads <small>{len(reads)}</small></h2>
<p class="lede">Long pieces worth the time, introduced only by each writer’s own first sentence.</p>{reads_block()}</section>"""
    out += f"""<section class="sec" id="s-made"><h2 class="sh">How today’s edition was made</h2>{made_block()}</section>"""
    return out


KEY = (
    '<span class="key">'
    + " ".join(
        f'<span class="{w}"><span class="g">{g}</span> {l}</span>'
        for g, w, l in [
            ("■", "inst", "institutions"),
            ("▲", "res", "research"),
            ("◆", "ind", "analysts"),
            ("●", "ind", "independent writers"),
            ("○", "ind", "essayists"),
        ]
    )
    + "</span>"
)

MISSION = "Fathom reads the primary record and the best independent writers on India and the world, follows every story as an ongoing question, and says in advance what would prove us wrong."


def page(title, desc, css, tabs_html, body, script=""):
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Fathom · {e(title)}</title>
<meta name="description" content="{e(desc)}">
<style>{BASE_CSS}{css}</style>
</head>
<body>
{topbar()}
<div class="file">
{tabs_html}
<main class="paper" id="main">
{body}
</main>
</div>
<footer class="foot"><span>Fathom · Edition {EDITION_NO} · Design mock-up v20, built from the pipeline’s real output</span><span>Our words are in plain type. Writers’ own words are in italics, highlighted.</span></footer>
{script}
</body>
</html>
"""


def dateline():
    return f"""<div class="dateline mono"><span><b>Edition {EDITION_NO}</b> · {DATE}</span><span>{plural(len(stories), "story", "stories")} published · {len(pulled)} pulled before publishing</span></div>"""


def headline_sentence(cls="say", numbered=False, tag="h1"):
    parts = []
    for i, s in enumerate(stories):
        sup = f'&#8288;<sup class="n">{i + 1}</sup>' if numbered else ""
        text = s["sentence"] if i == 0 else lower_first(s["sentence"])
        parts.append(f'<a class="ul c-{s["subj"].lower()}" href="#">{e(text)}</a>{sup}')
    if len(parts) > 1:
        text = "; ".join(parts[:-1]) + "; and " + parts[-1] + "."
    else:
        text = parts[0] + "."
    return f'<{tag} class="{cls}">{text}</{tag}>'


# ---------------------------------------------------------------- A: claim and counter

A_CSS = """
.hero .kicker{margin-top:72px}
.say{margin-top:18px;font:500 80px/1.05 var(--f-disp);letter-spacing:-.04em;max-width:13.5em}
.say .ul{text-decoration-thickness:.12em;text-underline-offset:.09em}
.about{margin-top:48px;display:grid;grid-template-columns:minmax(0,1fr) auto;gap:32px;align-items:end;font-size:18px;color:var(--ink2)}
.about p{max-width:36em}
.key{display:flex;flex-direction:column;gap:2px;font-size:14px;color:var(--mute);text-align:left}
.counter{margin-top:72px;padding-top:72px;padding-bottom:72px}
.unsay{margin-top:18px;font:400 50px/1.16 var(--f-disp);letter-spacing:-.03em;max-width:17em}
.unsay .ul{text-decoration-thickness:.12em}
.unsay .lamp{display:inline-block;width:.34em;height:.34em;border-radius:50%;background:var(--p-ok);vertical-align:.12em;margin-left:.2em;box-shadow:0 0 0 .1em rgba(95,214,163,.22)}
.counter-foot{margin-top:56px;display:grid;grid-template-columns:auto minmax(0,1fr);gap:64px;align-items:end;padding-top:32px;border-top:1px solid var(--p-line)}
.watch{display:flex;flex-direction:column;gap:14px;font-size:16px}
.watch div{display:grid;grid-template-columns:180px minmax(0,1fr);gap:20px}
.watch b{font:600 15px/1.4 var(--f-disp);color:var(--c)}
.watch span{color:var(--p-ink)}
.watch em{font-style:normal;color:var(--p-mute)}
@media (max-width:860px){
 .hero .kicker{margin-top:40px}
 .say{font-size:40px;line-height:1.08;letter-spacing:-.035em}
 .about{grid-template-columns:1fr;gap:18px;font-size:16px;margin-top:32px}
 .counter{margin-top:48px;padding-top:48px;padding-bottom:48px}
 .unsay{font-size:28px;line-height:1.22}
 .counter-foot{grid-template-columns:1fr;gap:32px}
 .watch div{grid-template-columns:1fr;gap:4px}
}
"""


def build_a():
    clauses = []
    for i, s in enumerate(stories):
        lead = "" if i == 0 else ("or if " if i == len(stories) - 1 else "if ")
        clauses.append(
            f'{lead}<a class="ul c-{s["subj"].lower()}" href="#">{e(lower_first(s["test"]))}</a>&#8288;<span class="lamp" role="img" aria-label="{STATE[s["state"]][0]}"></span>'
        )
    unsay = ("; ".join(clauses)) + "."
    tally, _ = tests_block()
    watch = "".join(
        f'<div class="c-{s["subj"].lower()}"><b>{e(NAMES[s["subj"]])}</b><span><em>We’re checking</em> {e(s["watching"])} · {state_label(s["state"])}</span></div>'
        for s in stories
    )
    body = f"""
<section class="hero" id="s-today">
 {dateline()}
 <p class="kicker">Today we say</p>
 {headline_sentence("say")}
 <div class="about"><p>{e(MISSION)}</p>{KEY}</div>
</section>
<section class="panel counter" id="s-tests" aria-labelledby="h-wrong">
 <h2 class="kicker" id="h-wrong">And we are proved wrong if</h2>
 <p class="unsay">{unsay}</p>
 <div class="counter-foot">{tally}<div class="watch">{watch}</div></div>
</section>
<section class="sec" id="s-stories"><h2 class="sh">Today’s stories <small>{len(stories)}</small></h2>
<p class="lede">Each one is a claim, the words it rests on, and the test above.</p>
<div class="folders">{"".join(folder(s) for s in stories)}</div></section>
{lower_half()}"""
    tabs = [("#s-today", "Today", ""), ("#s-tests", "Tests", ""), ("#s-stories", "Stories", "")] + [
        t for t in default_tabs() if t[0] not in ("#s-today", "#s-tests", "#s-stories")
    ]
    return page(
        "Claim and counter",
        "Direction A: today's headlines as one sentence, and the sentence that would prove it wrong.",
        A_CSS,
        section_tabs(tabs),
        body,
    )


# ---------------------------------------------------------------- B: the day's rose

B_CSS = """
.hero{margin-top:24px}
.hero figure{margin:0 auto;max-width:820px}
.hero figcaption{margin:8px auto 0;max-width:34em;text-align:center;font-size:16px;color:var(--ink2)}
.hero figcaption b{font-weight:600;color:var(--ink)}
.rose{width:100%;height:auto;display:block;overflow:visible}
.hero-text{margin-top:88px}
.rkey{display:none}
.rose .petal{stroke:#fff;stroke-width:3;transition:opacity .15s}
.rose a:hover .petal,.rose a:focus .petal{stroke:var(--ink);stroke-width:2}
.rose .lbl{font:500 17px var(--f-text);fill:var(--ink)}
.rose .cnt{font:400 14px var(--f-util);fill:var(--mute)}
.rose .hub{font:300 132px var(--f-disp);letter-spacing:-.05em;fill:var(--ink)}
.rose .hubl{font:500 15px var(--f-text);fill:var(--mute)}
.rose .pin circle{fill:var(--ink)}
.rose .pin text{font:600 16px var(--f-disp);fill:#fff}
.say{margin-top:16px;font:500 64px/1.07 var(--f-disp);letter-spacing:-.04em;max-width:14em}
.say .n{font:600 .38em/1 var(--f-disp);background:var(--ink);color:#fff;border-radius:50%;display:inline-flex;width:1.7em;height:1.7em;align-items:center;justify-content:center;vertical-align:.9em;margin-left:.15em;letter-spacing:0}
.legend{font-size:16px;color:var(--ink2)}
.legend b{font-weight:600;color:var(--ink)}
.mission{margin-top:72px;font:400 30px/1.35 var(--f-disp);letter-spacing:-.015em;max-width:30em;color:var(--ink2)}
.tests-sec{margin-top:128px}
.tests-head{display:flex;justify-content:space-between;align-items:flex-end;gap:32px;flex-wrap:wrap}
@media (max-width:860px){
 .hero{margin-top:24px}
 .say{font-size:36px}
 .hero-text{margin-top:56px}
 .rose .lbl{display:none}
 .rkey{display:grid;grid-template-columns:1fr 1fr;gap:6px 16px;margin-top:16px;font-size:14px}
 .rkey li{display:flex;align-items:center;gap:8px}
 .rkey i{width:12px;height:12px;border-radius:2px;background:var(--c);flex:none}
 .rkey span{margin-left:auto;font:400 12px var(--f-util);color:var(--mute)}
  .mission{font-size:22px;margin-top:48px}
 .tests-sec{margin-top:96px}
}
"""


def rose_svg():
    size, cx, cy = 640, 320, 320
    r_in = 104
    tot = {c: sum(TALLY[c].values()) for c in ORDER}
    biggest = max(tot.values()) or 1
    r_max = 270
    k = (r_max**2 - r_in**2) / biggest  # area-true: a petal twice as big holds twice as many
    step = 2 * math.pi / len(ORDER)
    gap = 0.012
    parts = []
    story_pins = []
    for i, c in enumerate(ORDER):
        n = tot[c]
        a0 = -math.pi / 2 + i * step + gap
        a1 = a0 + step - 2 * gap
        r_out = math.sqrt(r_in**2 + k * n) if n else r_in + 4
        def pt(r, a):
            return f"{cx + r * math.cos(a):.1f},{cy + r * math.sin(a):.1f}"
        d = (
            f"M{pt(r_in, a0)} L{pt(r_out, a0)} A{r_out:.1f},{r_out:.1f} 0 0 1 {pt(r_out, a1)} "
            f"L{pt(r_in, a1)} A{r_in},{r_in} 0 0 0 {pt(r_in, a0)}Z"
        )
        mid = (a0 + a1) / 2
        lr = max(r_out, r_in + 40) + 22
        lx, ly = cx + lr * math.cos(mid), cy + lr * math.sin(mid)
        anchor = "middle" if abs(math.cos(mid)) < 0.3 else ("start" if math.cos(mid) > 0 else "end")
        dy = 4 if abs(math.sin(mid)) < 0.5 else (14 if math.sin(mid) > 0 else -8)
        parts.append(
            f'<a href="#" class="c-{c.lower()}" aria-label="{e(NAMES[c])}: {tally_words(TALLY[c])}"><title>{e(NAMES[c])}: {tally_words(TALLY[c])}</title>'
            f'<path class="petal" d="{d}" fill="var(--c)"/></a>'
            f'<text class="lbl" x="{lx:.1f}" y="{ly + dy:.1f}" text-anchor="{anchor}">{e(SHORT[c])} <tspan class="cnt">{n}</tspan></text>'
        )
        mine = [j for j, s in enumerate(stories) if s["subj"] == c]
        for m, j in enumerate(mine):
            # several stories on one petal sit side by side across it, never on top of each other
            pr = (r_in + r_out) / 2
            pa = mid + (m - (len(mine) - 1) / 2) * min(0.2, (a1 - a0) / (len(mine) + 1))
            x, y = cx + pr * math.cos(pa), cy + pr * math.sin(pa)
            story_pins.append(
                f'<g class="pin"><circle cx="{x:.1f}" cy="{y:.1f}" r="15"/>'
                f'<text x="{x:.1f}" y="{y + 5.5:.1f}" text-anchor="middle">{j + 1}</text></g>'
            )
    hub = (
        f'<text class="hub" x="{cx}" y="{cy + 40}" text-anchor="middle">{EDITION_NO}</text>'
        f'<text class="hubl" x="{cx}" y="{cy - 56}" text-anchor="middle">Edition</text>'
    )
    total = sum(tot.values())
    return (
        f'<svg class="rose" viewBox="-70 -10 {size + 140} {size + 20}" role="img" aria-label="Today by subject: {total} items in eight petals">'
        + "".join(parts)
        + "".join(story_pins)
        + hub
        + "</svg>"
    )


def build_b():
    total = sum(sum(t.values()) for t in TALLY.values())
    rkey = '<ul class="rkey" aria-hidden="true">' + "".join(
        f'<li class="c-{c.lower()}"><i></i>{e(SHORT[c])}<span>{sum(TALLY[c].values())}</span></li>' for c in ORDER
    ) + "</ul>"
    tally, tests = tests_block()
    body = f"""
<section id="s-today">
 {dateline()}
 <div class="hero">
  <figure>{rose_svg()}{rkey}<figcaption>Everything in today’s edition and log, by subject. A petal’s area is its share of the day’s <b>{total}</b> items: {plural(len(stories), "story", "stories")}, {len(research)} overlooked research papers, {len(reads)} long reads and {len(log)} log lines. The numbered dots are the stories.</figcaption></figure>
  <div class="hero-text">
   <p class="kicker">Today’s stories</p>
   {headline_sentence("say", numbered=True)}
  </div>
 </div>
 <p class="mission">{e(MISSION)}</p>
</section>
<section class="sec" id="s-stories"><h2 class="sh">Today’s stories <small>{len(stories)}</small></h2>
<div class="folders">{"".join(folder(s) for s in stories)}</div></section>
<section class="panel tests-sec" id="s-tests"><div class="tests-head"><h2 class="sh">What would prove us wrong</h2>{tally}</div>{tests}</section>
{lower_half()}"""
    return page(
        "The day’s rose",
        "Direction B: the edition as a rose of eight subjects, each petal sized by the day's real counts.",
        B_CSS,
        section_tabs(default_tabs()),
        body,
    )


# ---------------------------------------------------------------- C: the subject index

C_CSS = """
.file{grid-template-columns:minmax(0,1fr) 172px}
.thumbs{margin-top:0;top:0;gap:0;padding-top:96px}
.thumbs a{display:flex;flex-direction:column;justify-content:center;gap:2px;height:76px;padding:0 16px 0 18px;border:0;border-radius:0 12px 12px 0;background:var(--c);color:var(--ink);font:600 16px/1.15 var(--f-disp);margin-bottom:4px;transition:transform .12s}
.thumbs a:first-child{background:var(--c)}
.thumbs a span{font:400 12px/1.3 var(--f-util);color:var(--ink2)}
.thumbs a:hover{background:var(--c);transform:translateX(6px)}
.thumbs a.none{background:var(--lit);color:var(--faint)}
.say{margin-top:56px;font:500 64px/1.07 var(--f-disp);letter-spacing:-.04em;max-width:15em}
.mission{margin-top:36px;font-size:20px;color:var(--ink2);max-width:36em}
.index{margin-top:96px}
.index-head{display:flex;justify-content:space-between;align-items:baseline;gap:24px;flex-wrap:wrap}
.band{margin-top:112px;scroll-margin-top:24px}
.bh{display:flex;justify-content:space-between;align-items:baseline;gap:24px;flex-wrap:wrap}
.bh h2{font:500 72px/1 var(--f-disp);letter-spacing:-.045em;text-decoration:underline;text-decoration-color:var(--c);text-decoration-thickness:16px;text-underline-offset:8px;text-decoration-skip-ink:none}
.bh p{font:400 14px/1.4 var(--f-util);color:var(--mute)}
.band .folders{margin-top:40px}
.entries{margin-top:44px;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:40px 56px}
.entry .what{font:500 14px/1.3 var(--f-text);color:var(--mute)}
.entry h3{margin-top:6px;font:500 24px/1.2 var(--f-disp);letter-spacing:-.02em}
.entry h3 a{text-decoration:none}.entry h3 a:hover{text-decoration:underline}
.entry .q{margin-top:12px;font-size:18px}
.entry .ours{margin-top:10px;font-size:16px;color:var(--ink2)}
.loglist{margin-top:40px;columns:2;column-gap:56px}
.loglist li{break-inside:avoid;padding:0 0 18px;font-size:16px;line-height:1.5}
.loglist .src{display:block;font:400 13px/1.4 var(--f-util);color:var(--mute);margin-bottom:2px}
.loghead{margin-top:44px;font:500 14px/1.3 var(--f-text);color:var(--mute)}
.loghead + .loglist{margin-top:14px}
.tests-sec{margin-top:128px}
.tests-head{display:flex;justify-content:space-between;align-items:flex-end;gap:32px;flex-wrap:wrap}
@media (max-width:1100px){.entries{grid-template-columns:1fr}.loglist{columns:1}}
@media (max-width:860px){
 .thumbs{padding:0 16px}
 .thumbs a{height:auto;padding:9px 14px 8px;border-radius:8px 8px 0 0;margin:0 4px 0 0;font-size:14px;flex-direction:row;align-items:baseline;gap:8px}
 .thumbs a:hover{transform:none}
 .thumbs a span{font-size:11px}
 .say{font-size:38px;margin-top:32px}
 .mission{font-size:17px}
 .index{margin-top:56px}
 .band{margin-top:88px}
 .bh h2{font-size:44px;text-decoration-thickness:11px;text-underline-offset:6px}
}
"""


def build_c():
    thumbs = "".join(
        f'<a class="c-{c.lower()}{"" if sum(TALLY[c].values()) else " none"}" href="#b-{c.lower()}">{e(SHORT[c])}<span>{sum(TALLY[c].values())} today</span></a>'
        for c in ORDER
    )
    bands = ""
    for c in ORDER:
        t = TALLY[c]
        if not sum(t.values()):
            bands += f'<section class="band c-{c.lower()}" id="b-{c.lower()}"><div class="bh"><h2>{e(NAMES[c])}</h2><p>Nothing today</p></div></section>'
            continue
        fs = "".join(folder(s) for s in stories if s["subj"] == c)
        ents = ""
        for r in research:
            if r["subj"] == c:
                ents += f"""<article class="entry {WASH[r["kind"]]}"><p class="what">Overlooked research · <span class="g">{r["glyph"]}</span> {e(r["source"])} · {coverage(r["overlap"])}</p>
<h3><a href="{e(r["url"])}" rel="noopener">{e(r["title"])}</a></h3><blockquote class="q"><span class="w">{e(r["words"])}</span></blockquote><p class="ours">{e(r["ours"])}</p></article>"""
        for r in reads:
            if r["subj"] == c:
                ents += f"""<article class="entry {WASH[r["kind"]]}"><p class="what">Long read · <span class="g">{r["glyph"]}</span> {e(r["source"])} · {r["minutes"]} min</p>
<h3><a href="{e(r["url"])}" rel="noopener">{e(r["title"])}</a></h3><blockquote class="q"><span class="w">{e(r["words"])}</span></blockquote></article>"""
        lines = "".join(
            f'<li class="{GLYPH_WASH.get(x["glyph"], "")}"><span class="src"><span class="g">{x["glyph"]}</span> {e(x["source"])}</span>{e(x["line"])}</li>'
            for x in log
            if x["subj"] == c
        )
        logs = f'<p class="loghead">From today’s log</p><ul class="loglist">{lines}</ul>' if lines else ""
        bands += f"""<section class="band c-{c.lower()}" id="b-{c.lower()}"><div class="bh"><h2>{e(NAMES[c])}</h2><p>{tally_words(t)}</p></div>
{f'<div class="folders">{fs}</div>' if fs else ""}{f'<div class="entries">{ents}</div>' if ents else ""}{logs}</section>"""
    tally, tests = tests_block()
    body = f"""
<section id="s-today">
 {dateline()}
 {headline_sentence("say")}
 <p class="mission">{e(MISSION)}</p>
</section>
<section class="panel tests-sec" id="s-tests"><div class="tests-head"><h2 class="sh">What would prove us wrong</h2>{tally}</div>{tests}</section>
<div class="index">{bands}</div>
<section class="sec" id="s-more"><h2 class="sh">More to explore</h2>{more_block()}</section>
<section class="sec" id="s-made"><h2 class="sh">How today’s edition was made</h2>{made_block()}</section>"""
    return page(
        "The subject index",
        "Direction C: the edition laid out like a thumb-indexed reference book, one band per subject.",
        C_CSS,
        f'<nav class="tabs thumbs" aria-label="Subjects">{thumbs}</nav>',
        body,
    )


# ---------------------------------------------------------------- D: in their words

D_CSS = """
.contents{margin-top:48px;font:500 30px/1.25 var(--f-disp);letter-spacing:-.02em;max-width:26em;color:var(--ink)}
.contents .lab{color:var(--mute)}
.voice{margin-top:96px}
.voice + .voice{margin-top:128px}
.voice .ftab{margin-left:0}
.vq{border-top:4px solid var(--c);padding-top:40px}
.vq .q{font-weight:400;letter-spacing:-.025em;line-height:1.12}
.vq .q .w{padding:0 .14em}
.q.xl{font-size:96px;letter-spacing:-.04em;line-height:1.04}
.q.l{font-size:64px;line-height:1.08}
.q.m{font-size:44px;line-height:1.14}
.q.s{font-size:34px;line-height:1.2}
.vq .q + .q{margin-top:40px}
.vq .cite{margin-top:18px;font:400 16px/1.4 var(--f-text);letter-spacing:0}
.ours-block{margin-top:48px;display:grid;grid-template-columns:200px minmax(0,1fr);gap:40px;padding-top:28px;border-top:1px solid var(--line)}
.ours-block .lab{font:500 15px/1.4 var(--f-text);color:var(--mute)}
.ours-block h3{font:500 34px/1.12 var(--f-disp);letter-spacing:-.03em}
.ours-block h3 a{text-decoration:none}.ours-block h3 a:hover{text-decoration:underline}
.ours-block .claim{font-size:18px}
.ours-block .foot2{margin-top:20px;display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;font-size:15px}
.ours-block .foot2 a{font-weight:600;text-decoration:none}
.tests-sec{margin-top:128px}
.tests-head{display:flex;justify-content:space-between;align-items:flex-end;gap:32px;flex-wrap:wrap}
.wall{margin-top:56px;display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:72px 48px}
.wall article{grid-column:span 6}
.wall article.wide{grid-column:span 12}
.wall .q{font-size:30px;line-height:1.28;letter-spacing:-.015em}
.wall article.wide .q{font-size:44px;line-height:1.15;letter-spacing:-.025em}
.wall .by{margin-top:16px;display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;font-size:15px;color:var(--mute)}
.wall .by a{color:var(--ink);font-weight:600;text-decoration:none}.wall .by a:hover{text-decoration:underline}
.wall .ours{margin-top:10px;font-size:16px;color:var(--ink2);max-width:40em}
@media (max-width:860px){
 .contents{font-size:22px;margin-top:32px}
 .voice{margin-top:64px}.voice + .voice{margin-top:88px}
 .vq{padding-top:28px}
 .q.xl{font-size:46px}.q.l{font-size:36px}.q.m{font-size:28px}.q.s{font-size:23px}
 .ours-block{grid-template-columns:1fr;gap:10px}
 .ours-block h3{font-size:26px}
 .tests-sec{margin-top:96px}
 .wall{grid-template-columns:1fr;gap:56px}
 .wall article,.wall article.wide{grid-column:auto}
 .wall .q,.wall article.wide .q{font-size:23px}
}
"""


def size_for(text):
    n = len(text)
    if n <= 70:
        return "xl"
    if n <= 110:
        return "l"
    if n <= 180:
        return "m"
    return "s"


def build_d():
    voices = ""
    for i, s in enumerate(stories):
        qs = ""
        for j, q in enumerate(s["quotes"]):
            sz = size_for(q["text"]) if j == 0 else {"xl": "m", "l": "m", "m": "s", "s": "s"}[size_for(q["text"])]
            qs += quote(q, cls=f"q {sz}")
        srcs = " ".join(x["glyph"] for x in s["sources"])
        voices += f"""<article class="voice c-{s["subj"].lower()}"{' id="s-stories"' if i == 0 else ""}>
 <a class="ftab" href="#">{e(NAMES[s["subj"]])}</a>
 <div class="vq">{qs}</div>
 <div class="ours-block"><p class="lab">What we make of it</p><div><h3><a href="#">{e(s["headline"])}</a></h3><p class="claim">{e(s["claim"])}</p>
 <div class="foot2"><span>{plural(len(s["sources"]), "source", "sources")} <span class="glyphs">{srcs}</span> · Test: {state_label(s["state"])}</span><a href="#">Read the story →</a></div></div></div>
</article>"""
    wall = ""
    for r in research:
        wall += f"""<article class="c-{r["subj"].lower()} {WASH[r["kind"]]}"><blockquote class="q"><span class="w">{e(r["words"])}</span></blockquote>
<div class="by"><span class="chip">{e(NAMES[r["subj"]])}</span><span>Overlooked research</span><a href="{e(r["url"])}" rel="noopener">{e(r["title"])}</a><span><span class="g">{r["glyph"]}</span> {e(r["source"])} · {coverage(r["overlap"])}</span></div><p class="ours">{e(r["ours"])}</p></article>"""
    for r in reads:
        wall += f"""<article class="c-{r["subj"].lower()} {WASH[r["kind"]]}"><blockquote class="q"><span class="w">{e(r["words"])}</span></blockquote>
<div class="by"><span class="chip">{e(NAMES[r["subj"]])}</span><span>Long read</span><a href="{e(r["url"])}" rel="noopener">{e(r["title"])}</a><span><span class="g">{r["glyph"]}</span> {e(r["source"])} · {r["minutes"]} min</span></div></article>"""
    tally, tests = tests_block()
    contents = headline_sentence("contents", tag="p")
    body = f"""
<section id="s-today">
 {dateline()}
 <h1 class="contents"><span class="lab">Today, in the writers’ words and then in ours:</span> {contents[len('<p class="contents">'):-len("</p>")]}</h1>
</section>
{voices}
<section class="panel tests-sec" id="s-tests"><div class="tests-head"><h2 class="sh">What would prove us wrong</h2>{tally}</div>{tests}</section>
<section class="sec" id="s-research"><h2 class="sh">Also in their words <small>{len(research) + len(reads)}</small></h2>
<p class="lede">Overlooked research, in its own words, and long reads, introduced by each writer’s first sentence. {e(MISSION.split(", follows")[0])}.</p>
<div class="wall">{wall}</div></section>
<section class="sec" id="s-more"><h2 class="sh">More to explore</h2>{more_block()}</section>
<section class="sec" id="s-made"><h2 class="sh">How today’s edition was made</h2>{made_block()}</section>"""
    tabs = [
        ("#s-today", "Today", ""),
        ("#s-stories", "Stories", ""),
        ("#s-tests", "Tests", ""),
        ("#s-research", "Their words", ""),
        ("#s-more", "More", ""),
        ("#s-made", "How it was made", ""),
    ]
    return page(
        "In their words",
        "Direction D: the writers' own words lead, as large as their length allows; our words answer them.",
        D_CSS,
        section_tabs(tabs),
        body,
    )


# ---------------------------------------------------------------- B2: the day's rose, second pass

B2_CSS = """
.b2 .w{background:var(--c)}
.b2 .g{color:var(--ink2)}
.rfig{margin:0;overflow:hidden}
.hero2{display:grid;grid-template-columns:minmax(0,1fr) 270px;gap:40px;align-items:center;margin-top:24px}
.rose2{width:100%;height:auto;display:block;overflow:visible}
.rose2 .tile{stroke:#fff;stroke-width:2}
.rose2 .pet{cursor:pointer;outline:none}
.rose2 .tile{transition:opacity .15s}
.rose2.dim .pet .tile,.rose2.dim .pet .rim{opacity:.25}
.rose2.dim .pet.on .tile,.rose2.dim .pet.on .rim{opacity:1}
.rose2 .pet:focus-visible .tile{stroke:var(--ink);stroke-width:4px !important}
.rose2 .pet:focus-visible .rim{text-decoration:underline}
.rose2 .rim{font:500 19px var(--f-text);fill:var(--ink)}
.rose2 .rim tspan{fill:var(--mute);font-weight:400}
.rose2 .hubl{font:500 20px var(--f-text);fill:var(--mute)}
.rose2 .hub{font:300 104px var(--f-disp);letter-spacing:-.05em;fill:var(--ink)}
.explore{align-self:stretch;display:flex;flex-direction:column;justify-content:center;min-height:420px}
.xp{display:none}
.xp.on{display:block}
.xp h2,.xp h3{font:500 30px/1.1 var(--f-disp);letter-spacing:-.025em}
.xp h3 span{text-decoration:underline;text-decoration-color:var(--c);text-decoration-thickness:8px;text-underline-offset:4px;text-decoration-skip-ink:none}
.xp .tl{margin-top:10px;font-size:15px;color:var(--mute)}
.xp ul{margin-top:20px;display:flex;flex-direction:column;gap:14px}
.xp li{font-size:15px;line-height:1.45;color:var(--ink2);display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.xp li a{color:inherit;text-decoration:none}.xp li a:hover{text-decoration:underline}
.xp li b{display:block;font:500 13px/1.4 var(--f-text);color:var(--mute)}
.xp li.st{color:var(--ink);font:500 18px/1.25 var(--f-disp)}
.xp li.st b{font-family:var(--f-text)}
.xp .more-x{margin-top:16px;font-size:15px}
.xp p.cap{margin-top:14px;font-size:16px;color:var(--ink2)}
.xp p.hint{margin-top:14px;font-size:15px;color:var(--mute)}
.rkey{display:none}
.sw{display:inline-block;width:.9em;height:.9em;border-radius:2px;background:var(--c);vertical-align:-.1em;margin:0 .35em 0 .15em}
.sw.st{background:var(--cs)}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.b2 [class*="c-"]{--cs:color-mix(in oklab,var(--c) 45%,var(--ci))}
.say-wrap{margin-top:72px}
.say{margin-top:14px;font:500 66px/1.06 var(--f-disp);letter-spacing:-.04em;max-width:14.5em}
.say.busy{font-size:52px}.say.crowded{font-size:42px;line-height:1.12;max-width:17em}
.mission{margin-top:40px;font-size:19px;color:var(--ink2);max-width:38em}

.stories{margin-top:56px;display:flex;flex-direction:column;gap:112px}
.story .ftab{min-width:240px;margin-left:calc((100% - 240px) * var(--slot) / 7)}
.story .rule{height:5px;background:var(--c)}
.sgrid{display:grid;grid-template-columns:184px minmax(0,1fr);gap:48px;margin-top:36px}
.shead h3{font:500 52px/1.05 var(--f-disp);letter-spacing:-.04em;max-width:15em}
.shead h3 a{text-decoration:underline;text-decoration-color:var(--c);text-decoration-thickness:.12em;text-underline-offset:.09em;text-decoration-skip-ink:none}
.shead h3 a:hover{text-decoration-thickness:.2em}
.mini{width:184px;height:184px;display:block}
.mini .tile{stroke:#fff}
.mini .ghost .tile{fill:#eef0f4}
.emb{display:flex;flex-direction:column;gap:4px;font-size:14px;color:var(--mute)}
.sbody{margin-top:24px}
.sbody .claim{margin:0;font-size:21px;line-height:1.55;color:var(--ink2);max-width:36em}
.qs{margin-top:32px;display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:24px 40px}
.qs .q{font-size:22px;line-height:1.45}
.qs .q + .q{margin-top:0}
.sfoot{margin-top:32px;display:flex;flex-wrap:wrap;gap:8px 28px;align-items:center;font-size:16px;color:var(--ink2)}
.sfoot .go{margin-left:auto;font-weight:600;color:var(--ink);text-decoration:none}
.sfoot .go:hover{text-decoration:underline}

.tests-sec{margin-top:128px}
.tests-head{display:flex;justify-content:space-between;align-items:flex-end;gap:32px;flex-wrap:wrap}
.tally .zero b{color:var(--p-mute)}
.t2{display:grid;grid-template-columns:220px minmax(0,1fr);gap:40px;padding-top:28px;border-top:1px solid var(--p-line)}
.t2 .who{font:600 17px/1.3 var(--f-disp);color:var(--c);display:flex;flex-direction:column;gap:8px}
.t2 p{font:400 30px/1.25 var(--f-disp);letter-spacing:-.02em}
.t2 .chk{margin-top:14px;font-size:16px;color:var(--p-mute)}
.t2 .chk span{color:var(--p-ink)}
.t2 p.of{margin-top:10px;font:400 16px/1.4 var(--f-text);letter-spacing:0;color:var(--p-mute)}
.t2 .of a{color:var(--p-mute);text-decoration-color:var(--c)}.t2 .of a:hover{color:var(--p-ink)}

.more2{margin-top:40px;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:48px}
.more2 a{text-decoration:none;display:block}
.more2 h3{font:500 30px/1.1 var(--f-disp);letter-spacing:-.02em}
.more2 a:hover h3{text-decoration:underline;text-decoration-thickness:2px}
.more2 p{margin-top:10px;font-size:16px;color:var(--ink2)}

@media (max-width:1100px){
 .sgrid{grid-template-columns:120px minmax(0,1fr);gap:32px}
 .mini{width:120px;height:120px}
 .hero2{grid-template-columns:1fr;gap:16px}
 .rose2{margin-left:0;max-width:640px}
 .explore{min-height:0}
 .say{font-size:52px}
 .say.busy{font-size:44px}.say.crowded{font-size:36px}
}
@media (max-width:860px){
 .rose2 .rim{display:none}
 .rose2{width:122%;max-width:none;margin:-8% 0 -8% -11%}
 #s-today{display:flex;flex-direction:column}
 #s-today .say-wrap{order:1;margin-top:32px}
 #s-today .hero2{order:2;margin-top:40px}
 #s-today .mission{order:3}
 .rkey{display:grid;grid-template-columns:1fr 1fr;gap:0 16px;margin-top:18px}
 .rkey button{all:unset;cursor:pointer;display:flex;align-items:center;gap:8px;font-size:15px;min-height:44px}
 .rkey button:focus-visible{outline:2px solid var(--ink);outline-offset:2px}
 .rkey button[aria-pressed="true"]{font-weight:600}
 .rkey .all{grid-column:1 / -1}
 .rkey i{width:12px;height:12px;border-radius:2px;background:var(--c);flex:none}
 .rkey span{margin-left:auto;color:var(--mute)}
 .say{font-size:38px;letter-spacing:-.035em}
 .say.busy{font-size:31px}.say.crowded{font-size:26px;line-height:1.15}
 .mission{font-size:17px}
 .stories{gap:80px;margin-top:40px}
 .story .ftab{min-width:0;margin-left:0}
 .sgrid{grid-template-columns:1fr;gap:16px;margin-top:22px}
 .shead h3{font-size:33px}
 .mini{width:104px;height:104px}
 .emb{flex-direction:row;align-items:center;gap:14px}
 .sbody{margin-top:16px}
 .sbody .claim{font-size:17px}.qs .q{font-size:19px}
 .sfoot .go{margin-left:0}
 .t2{grid-template-columns:1fr;gap:10px}
 .t2 p{font-size:23px}
 .more2{grid-template-columns:1fr;gap:36px}
}
"""


def _items(c):
    """A subject's items in the order the rose draws them, hub outward."""
    out = [("story", s["sentence"], f"#story-{i + 1}") for i, s in enumerate(stories) if s["subj"] == c]
    out += [("research", r["title"], "#s-research") for r in research if r["subj"] == c]
    out += [("read", r["title"], "#s-reads") for r in reads if r["subj"] == c]
    out += [("log", x["line"], "#") for x in log if x["subj"] == c]
    return out


def _arc(cx, cy, r, a0, a1, sweep=1):
    p0 = f"{cx + r * math.cos(a0):.1f},{cy + r * math.sin(a0):.1f}"
    p1 = f"{cx + r * math.cos(a1):.1f},{cy + r * math.sin(a1):.1f}"
    return p0, p1, f"A{r:.1f},{r:.1f} 0 0 {sweep} {p1}"


def _tile(cx, cy, r0, r1, a0, a1):
    o0, _, outer = _arc(cx, cy, r1, a0, a1, 1)
    i1 = f"{cx + r0 * math.cos(a1):.1f},{cy + r0 * math.sin(a1):.1f}"
    i0 = f"{cx + r0 * math.cos(a0):.1f},{cy + r0 * math.sin(a0):.1f}"
    return f"M{i0} L{o0} {outer} L{i1} A{r0:.1f},{r0:.1f} 0 0 0 {i0}Z"


def rose2_svg(mini_for=None, mini_story=None):
    """The day's rose: eight petals, one tile per item, each tile the same area.
    Stories are the deep tiles at the heart of their petal."""
    mini = mini_for is not None
    cx = cy = 400
    r_in, r_max = (70, 330) if mini else (112, 300)
    counts = {c: len(_items(c)) for c in ORDER}
    k = (r_max**2 - r_in**2) / (max(counts.values()) or 1)
    step = 2 * math.pi / len(ORDER)
    gap = 0.016 if not mini else 0.03
    out = []
    for i, c in enumerate(ORDER):
        a0 = -math.pi / 2 + i * step + gap
        a1 = a0 + step - 2 * gap
        items = _items(c)
        tiles = ""
        for j, (kind, _text, _href) in enumerate(items):
            r0 = math.sqrt(r_in**2 + k * j)
            r1 = math.sqrt(r_in**2 + k * (j + 1))
            if mini:
                fill = ("var(--cs)" if j == mini_story else "var(--c)") if c == mini_for else "none"
            else:
                fill = "var(--cs)" if kind == "story" else "var(--c)"
            stroke = min(4 if mini else 2, (r1 - r0) * 0.25)
            tiles += f'<path class="tile" d="{_tile(cx, cy, r0, r1, a0, a1)}" fill="{fill}" style="stroke-width:{stroke:.2f}px"/>'
        if not items:
            tiles = f'<path class="tile" d="{_tile(cx, cy, r_in, r_in + 6, a0, a1)}" fill="var(--line)"/>'
        if mini:
            out.append(f'<g class="c-{c.lower()}{"" if c == mini_for else " ghost"}">{tiles}</g>')
            continue
        label = f"{e(NAMES[c])} <tspan>{len(items)}</tspan>"
        mid = (a0 + a1) / 2
        bottom = math.sin(mid) > 0.2
        rl = r_max + (44 if bottom else 26)
        if bottom:
            p0, _, arc = _arc(cx, cy, rl, a1 + gap, a0 - gap, 0)
        else:
            p0, _, arc = _arc(cx, cy, rl, a0 - gap, a1 + gap, 1)
        out.append(
            f'<a class="pet c-{c.lower()}" href="#x-{c.lower()}" data-s="{c.lower()}" aria-controls="x-{c.lower()}" aria-label="{e(NAMES[c])}: {tally_words(TALLY[c])}">'
            f"<title>{e(NAMES[c])}: {tally_words(TALLY[c])}</title>{tiles}"
            f'<path id="arc-{c.lower()}" d="M{p0} {arc}" fill="none"/>'
            f'<text class="rim"><textPath href="#arc-{c.lower()}" startOffset="50%" text-anchor="middle">{label}</textPath></text></a>'
        )
    if mini:
        return f'<svg class="mini" viewBox="60 60 680 680" aria-hidden="true">{"".join(out)}</svg>'
    total = sum(counts.values())
    hub = (
        f'<text class="hub" x="{cx}" y="{cy + 22}" text-anchor="middle">{total}</text>'
        f'<text class="hubl" x="{cx}" y="{cy + 60}" text-anchor="middle">{"item" if total == 1 else "items"} today</text>'
    )
    return (
        f'<svg class="rose2" viewBox="20 20 760 760" role="group" aria-label="Today by subject: {total} items in eight petals, one tile each. Choose a subject to list its items.">'
        + "".join(out)
        + hub
        + "</svg>"
    )


KIND_WORD = {"story": "Story", "research": "Overlooked research", "read": "Long read", "log": "Log"}


def explorer():
    key = '<button class="all" data-s="all" type="button" aria-pressed="true">All subjects</button>' + "".join(
        f'<button class="c-{c.lower()}" data-s="{c.lower()}" type="button" aria-pressed="false" aria-controls="x-{c.lower()}">'
        f"<i></i>{e(NAMES[c])}<span>{len(_items(c))}</span></button>"
        for c in ORDER
    )
    panels = """<div class="xp on" id="x-all"><h2>Today, by subject</h2>
<p class="cap">Each tile is one item: <i class="sw st c-va"></i>a story, <i class="sw c-va"></i>anything else (research, a long read, a log line). A petal’s size is how much came in on that subject.</p>
<p class="hint">Point at a petal, or tap it, to see what’s in it.</p></div>"""
    for c in ORDER:
        items = _items(c)
        lis = ""
        for kind, text, href in items[:5]:
            cls = ' class="st"' if kind == "story" else ""
            lis += f'<li{cls}><b>{KIND_WORD[kind]}</b><a href="{href}">{e(text)}</a></li>'
        rest = items[5:]
        more = ""
        if rest:
            left = [(k, sum(1 for x in rest if x[0] == k)) for k in KIND_WORD]
            names = {"story": ("story", "stories"), "research": ("research paper", "research papers"),
                     "read": ("long read", "long reads"), "log": ("log line", "log lines")}
            words = ", ".join(plural(n, *names[k]) for k, n in left if n)
            more = f'<p class="more-x"><a href="#">{len(rest)} more: {words} →</a></p>'
        if items:
            body = f'<p class="tl">{tally_words(TALLY[c])}</p><ul>{lis}</ul>{more}'
        else:
            body = '<p class="tl">Nothing came in on this subject today.</p>'
        panels += f'<div class="xp c-{c.lower()}" id="x-{c.lower()}"><h3><span>{e(NAMES[c])}</span></h3>{body}</div>'
    return f'<div class="explore">{panels}<div class="rkey" role="group" aria-label="Subjects">{key}</div><p class="sr" aria-live="polite" id="x-say"></p></div>'


def story2(s):
    c = s["subj"].lower()
    quotes = "".join(quote(q) for q in s["quotes"])
    label, tone = STATE[s["state"]]
    n_subject = len(_items(s["subj"]))
    nth = next(i for i, x in enumerate(x for x in stories if x["subj"] == s["subj"]) if x is s)
    anchor = next(i for i, x in enumerate(stories) if x is s)
    return f"""
<article class="story c-{c}" id="story-{anchor + 1}">
 <a class="ftab" href="#">{e(NAMES[s["subj"]])}</a>
 <div class="rule"></div>
 <div class="sgrid">
  <div class="emb">{rose2_svg(mini_for=s["subj"], mini_story=nth)}<span>One of {n_subject} items on {e(NAMES[s["subj"]].lower() if s["subj"] != "AI" else NAMES[s["subj"]])} today</span></div>
  <div>
   <div class="shead"><h3><a href="#">{e(s["sentence"])}</a></h3></div>
   <div class="sbody"><p class="claim">{e(s["claim"])}</p><div class="qs">{quotes}</div></div>
   <div class="sfoot"><span>{plural(len(s["sources"]), "source", "sources")}</span><span class="state {tone}">Test {label.lower()}</span><a class="go" href="#">Read the story →</a></div>
  </div>
 </div>
</article>"""


def tests2():
    n = len(stories)
    warn = sum(1 for s in stories if s["state"] == "STRAINED")
    bad = sum(1 for s in stories if s["state"] == "TRIPPED")
    tally = (
        f'<div class="tally"><div><b>{n}</b><span>{"test" if n == 1 else "tests"}</span></div>'
        f'<div class="{"warn" if warn else "zero"}"><b>{warn}</b><span>under pressure</span></div>'
        f'<div class="{"bad" if bad else "zero"}"><b>{bad}</b><span>proved wrong</span></div></div>'
    )
    order = {"TRIPPED": 0, "STRAINED": 1, "HOLDING": 2}
    ranked = sorted(enumerate(stories), key=lambda p: order[p[1]["state"]])
    rows = "".join(
        f"""<div class="t2 c-{s["subj"].lower()}"><div class="who">{e(NAMES[s["subj"]])}{state_label(s["state"])}</div>
<div><p>{e(s["test"])}.</p><p class="chk">We’re checking <span>{e(s["watching"])}</span></p>
<p class="of">From the story <a href="#story-{i + 1}">{e(s["sentence"])}</a></p></div></div>"""
        for i, s in ranked
    )
    return tally, f'<div class="tests">{rows}</div>'


def more2():
    return f"""<div class="more2">
<a href="#"><h3>Today’s log</h3><p>{len(log)} lines from {log_sources} sources: everything that came in worth noting, one line each.</p></a>
<a href="#"><h3>Ongoing questions</h3><p>{len(questions)} questions we follow for months. Every story belongs to one.</p></a>
<a href="#"><h3>Connections map</h3><p>{len(questions)} questions on one ring, {plural(connections, "connection", "connections")} that held up.</p></a>
</div>"""


B2_JS = """<script>
(function(){
  var rose=document.querySelector('.rose2'), panels=document.querySelectorAll('.xp'),
      keys=document.querySelectorAll('.rkey button'), say=document.getElementById('x-say'), pinned=null;
  function show(id){
    panels.forEach(function(p){p.classList.toggle('on', p.id==='x-'+id);});
    rose.classList.toggle('dim', id!=='all');
    rose.querySelectorAll('.pet').forEach(function(a){a.classList.toggle('on', a.dataset.s===id);});
    keys.forEach(function(b){b.setAttribute('aria-pressed', b.dataset.s===id ? 'true' : 'false');});
  }
  function pin(id){
    pinned = id==='all' ? null : id;
    show(id);
    var p=document.getElementById('x-'+id), h=p.querySelector('h3'), tl=p.querySelector('.tl');
    say.textContent = h ? h.textContent+': '+tl.textContent : 'All subjects';
  }
  rose.querySelectorAll('.pet').forEach(function(a){
    a.addEventListener('mouseenter',function(){show(a.dataset.s);});
    a.addEventListener('focus',function(){pin(a.dataset.s);});
    a.addEventListener('click',function(ev){ev.preventDefault();pin(pinned===a.dataset.s ? 'all' : a.dataset.s);});
  });
  rose.addEventListener('mouseleave',function(){show(pinned||'all');});
  keys.forEach(function(b){b.addEventListener('click',function(){pin(b.dataset.s);});});
  document.addEventListener('keydown',function(ev){if(ev.key==='Escape'&&pinned){pin('all');}});
})();
</script>"""


def say_class():
    n = len(stories)
    return "say" + (" crowded" if n > 5 else " busy" if n > 3 else "")


def build_b2():
    tally, tests = tests2()
    research_sec = reads_sec = ""
    if research:
        research_html = re.sub(r' <span class="mono">[0-9.]+</span>', "", research_block())
        research_sec = f"""<section class="sec" id="s-research"><h2 class="sh">Overlooked research</h2>
<p class="lede">Research almost nobody else wrote about. Its own words first, then ours.</p>{research_html}</section>"""
    if reads:
        reads_sec = f"""<section class="sec" id="s-reads"><h2 class="sh">Long reads</h2>
<p class="lede">Long pieces worth the time, introduced only by each writer’s own first sentence.</p>{reads_block()}</section>"""
    body = f"""
<div class="b2">
<section id="s-today">
 {dateline()}
 <div class="hero2"><figure class="rfig">{rose2_svg()}</figure>{explorer()}</div>
 <div class="say-wrap"><p class="kicker">Today we say</p>{headline_sentence(say_class())}</div>
 <p class="mission">{e(MISSION)}</p>
</section>
<section class="sec" id="s-stories"><h2 class="sh">The stories</h2>
<div class="stories">{"".join(story2(s) for s in stories)}</div></section>
<section class="panel tests-sec" id="s-tests"><div class="tests-head"><h2 class="sh">What would prove us wrong</h2>{tally}</div>{tests}</section>
{research_sec}{reads_sec}
<section class="sec" id="s-more"><h2 class="sh">More to explore</h2>{more2()}</section>
<section class="sec" id="s-made"><h2 class="sh">How today’s edition was made</h2>{made_block()}</section>
</div>"""
    tabs = [
        ("#s-stories", "Stories", ""),
        ("#s-tests", "Tests", ""),
        *([("#s-research", "Research", "")] if research else []),
        *([("#s-reads", "Long reads", "")] if reads else []),
        ("#s-more", "More", ""),
        ("#s-made", "How it was made", ""),
    ]
    return page(
        "The day’s rose, second pass",
        "Direction B, second pass: the rose built from one tile per item, and opened by subject.",
        B2_CSS,
        section_tabs(tabs),
        body,
        B2_JS,
    )


if __name__ == "__main__":
    for name, fn in [("a-counter", build_a), ("b-rose", build_b), ("c-index", build_c), ("d-words", build_d), ("b2-rose", build_b2)]:
        (OUT / f"{name}.html").write_text(fn())
        print("wrote", name)
