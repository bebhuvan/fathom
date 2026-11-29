"""Build design/directions.html: four design directions rendered from real site_cache data."""
import html, json, re, sys
from pathlib import Path

root = Path(sys.argv[1])
ed = json.loads((root / "data/site_cache/latest_edition.json").read_text())
threads = {t["slug"]: t for t in json.loads((root / "data/site_cache/threads.json").read_text())["threads"]}

s = ed["soundings"][1]  # chip-war piece: belongs to a running thread
paywalled = ed["soundings"][0]["receipts"][1]
thread = threads[s["running_thread"]["slug"]]
src = {x["idx"]: x for x in s["sources"]}
rec = {r["idx"]: r for r in s["receipts"]}
e = html.escape

ICON = {
    "pdf-verified": '<svg class="mk" viewBox="0 0 14 16" aria-hidden="true"><path d="M2 1h7l3 3v11H2z M9 1v3h3" /><path d="M4.5 10l2 2 3.5-4" /></svg>',
    "open-article": '<svg class="mk" viewBox="0 0 14 16" aria-hidden="true"><path d="M2 1h10v14H2z" /><path d="M4.5 5h5M4.5 8h5M4.5 11h3" /></svg>',
    "abstract-only": '<svg class="mk" viewBox="0 0 14 16" aria-hidden="true"><path d="M2 1h10v14H2z" stroke-dasharray="0" /><path d="M4.5 5h5" /><path d="M4.5 8.5h5M4.5 11.5h5" stroke-dasharray="1 1.6" /></svg>',
    "paywall-lock": '<svg class="mk" viewBox="0 0 14 16" aria-hidden="true"><path d="M2.5 7.5h9v7h-9z" /><path d="M4.5 7.5V5a2.5 2.5 0 0 1 5 0v2.5" /></svg>',
}
LABEL = {
    "pdf-verified": "Full PDF read",
    "open-article": "Full article read",
    "abstract-only": "Abstract only",
    "paywall-lock": "Subscriber preview",
}
DEPTH = {"pdf-verified": 4, "open-article": 3, "abstract-only": 1, "paywall-lock": 1}


def paras(cls_cite):
    out = []
    for p in s["body_markdown"].split("\n\n"):
        t = e(p)
        seen = []
        def rep(m):
            n = int(m.group(1))
            if n not in seen:
                seen.append(n)
            return f'<a class="{cls_cite}" href="#{{dir}}-r{n}" data-cite="{n}">{n}</a>'
        t = re.sub(r"\[(\d+)\]", rep, t)
        out.append((t, seen))
    return out


def date(iso):
    import datetime as dt
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).strftime("%-d %b")


nodes = list(reversed(thread["nodes"]))  # oldest first
here = s["running_thread"]["operation"]
twists = sum(1 for n in nodes if n["transition_type"] == "TWIST")

# ---------- A: Lead line ----------
def depth_gauge(icon):
    d = DEPTH[icon]
    ticks = "".join(f'<i class="{"f" if i < d else ""}"></i>' for i in range(4))
    return f'<span class="gauge" title="{LABEL[icon]}">{ticks}</span>'


def note_a(n, first=True):
    r, x = rec[n], src[n]
    return f'''<details class="note" id="a-r{n}" data-receipt="{n}" open><summary><span class="num">{n}</span> {e(x["source_name"])}</summary>
<div class="nb"><p class="src"><span class="num">{n}</span> {e(x["source_name"])} · {date(x["published_at"])}</p>
<blockquote>“{e(r["quote"])}”</blockquote>
<p class="prov">{depth_gauge(r["ui_icon"])}{ICON[r["ui_icon"]]} {LABEL[r["ui_icon"]]} · verified verbatim</p></div></details>'''


def section_a():
    ps = paras("cite")
    rows = []
    shown = set()
    for i, (t, seen) in enumerate(ps):
        notes = "".join(note_a(n) for n in seen if n not in shown)
        shown |= set(seen)
        if i == len(ps) - 1:
            notes += f'''<div class="thr"><p class="lbl">Thread · {here.lower()} {twists} of {len(nodes)}</p>
<p class="q"><a href="#">{e(thread["question"])}</a></p>
<p class="line">{"".join(f'<span class="{n["transition_type"].lower()}" title="{e(n["headline"])}"></span>' for n in nodes)}</p></div>'''
        rows.append(f'<div class="row"><p>{t.replace("{dir}", "a")}</p><aside>{notes}</aside></div>')
    key = "".join(f'<li>{depth_gauge(k)}{ICON[k]} {LABEL[k]}</li>' for k in ICON)
    return f'''<article class="A">
<header><p class="kick">Sounding 2 of 5 · {e(s["beat"])} · 28 Nov 2026</p>
<h1>{e(s["headline"])}</h1></header>
{"".join(rows)}
<div class="row"><p class="wcs"><span class="lbl">What changes the story</span> {e(s["what_changes_the_story"])}</p><aside></aside></div>
<div class="row"><div class="key"><p class="lbl">How deep Fathom read each source</p><ul>{key}</ul>
<p class="paynote">{ICON["paywall-lock"]} e.g. {e(paywalled["source_name"])}: only the free preview was read, so quotes stay under 160 characters and the claim cannot stand alone.</p></div><aside></aside></div>
</article>'''


# ---------- B: Rubric ----------
def section_b():
    ps = paras("cite")
    rows, shown = [], set()
    for i, (t, seen) in enumerate(ps):
        notes = ""
        for n in seen:
            if n in shown:
                continue
            r, x = rec[n], src[n]
            notes += f'''<details class="note" id="b-r{n}" data-receipt="{n}" open><summary>{n} · {e(x["source_name"])}</summary>
<div class="nb"><p><span class="num">{n}</span><span class="sc">{e(x["source_name"])}</span>, “{e(x["title"])}”, {date(x["published_at"])}. {ICON[r["ui_icon"]]}<span class="pl">{LABEL[r["ui_icon"]].lower()}</span></p>
<p class="qt">“{e(r["quote"])}”</p></div></details>'''
        shown |= set(seen)
        rows.append(f'<div class="row"><p>{t.replace("{dir}", "b")}</p><aside>{notes}</aside></div>')
    key = " ".join(f'<span class="k">{ICON[k]} {LABEL[k].lower()}</span>' for k in ICON)
    return f'''<article class="B">
<p class="rh"><span class="sc">From the thread</span> <a href="#">{e(thread["question"])}</a> <span class="pt">¶ plot twist {twists}</span></p>
<h1>{e(s["headline"])}</h1>
<p class="kick"><span class="sc">{e(s["beat"])}</span> · the second of five soundings · 28 November 2026</p>
{"".join(rows)}
<div class="row"><p class="wcs"><span class="sc">What would change the story.</span> {e(s["what_changes_the_story"])}</p><aside></aside></div>
<p class="key">{key}</p>
</article>'''


# ---------- C: The Plot ----------
def section_c():
    ps = paras("cite")
    # one axis for thread nodes and for this piece's sources, 10 Nov → 30 Nov
    import datetime as dt
    t0, t1 = dt.date(2026, 11, 10), dt.date(2026, 11, 30)
    def x(iso):
        d = dt.date.fromisoformat(iso[:10])
        return 4 + 92 * (d - t0).days / (t1 - t0).days
    marks = ""
    for n in s["sources"]:
        marks += f'<a class="srcmark" href="#c-r{n["idx"]}" data-cite="{n["idx"]}" style="left:{x(n["published_at"]):.1f}%"><span>{n["idx"]}</span></a>'
    nodes_html = ""
    for j, n in enumerate(nodes):
        cls = n["transition_type"].lower()
        last = " here" if j == len(nodes) - 1 else ""
        nodes_html += f'<li class="{cls}{last}"><span class="glyph"></span><span class="tt">{n["transition_type"].replace("_", " ").title()}</span> {e(n["headline"])}</li>'
    rows, shown = [], set()
    for t, seen in ps:
        notes = ""
        for n in seen:
            if n in shown:
                continue
            r, xs = rec[n], src[n]
            notes += f'''<details class="note" id="c-r{n}" data-receipt="{n}" open><summary>{n} {e(xs["source_name"])}</summary>
<div class="nb"><p class="src"><b>{n}</b> {e(xs["source_name"])} <span class="d">{date(xs["published_at"])}</span></p><p class="qt">{e(r["quote"])}</p><p class="prov">{ICON[r["ui_icon"]]} {LABEL[r["ui_icon"]]}</p></div></details>'''
        shown |= set(seen)
        rows.append(f'<div class="row"><p>{t.replace("{dir}", "c")}</p><aside>{notes}</aside></div>')
    return f'''<article class="C">
<div class="plot">
<p class="lbl">The plot so far · <a href="#">{e(thread["question"])}</a></p>
<ol class="nodes">{nodes_html}</ol>
<div class="axis"><span class="tick" style="left:4%">10 Nov</span><span class="tick" style="left:96%">30 Nov</span><span class="today" style="left:{x("2026-11-28"):.1f}%">today</span>{marks}</div>
<p class="axlbl">Where this piece's sources sit in time</p>
</div>
<h1>{e(s["headline"])}</h1>
{"".join(rows)}
<div class="row"><p class="wcs"><span class="lbl">Watch for</span> {e(s["what_changes_the_story"])}</p><aside></aside></div>
</article>'''


# ---------- D: Letter ----------
def section_d():
    ps = paras("cite")
    out, shown = [], set()
    for t, seen in ps:
        out.append(f"<p>{t.replace('{dir}', 'd')}</p>")
        for n in seen:
            if n in shown:
                continue
            r, x = rec[n], src[n]
            out.append(f'''<div class="note" id="d-r{n}" data-receipt="{n}" hidden><p><b>[{n}]</b> {e(x["source_name"])} — {ICON[r["ui_icon"]]} {LABEL[r["ui_icon"]].lower()}, {date(x["published_at"])}</p><p class="qt">“{e(r["quote"])}”</p></div>''')
        shown |= set(seen)
    return f'''<article class="D">
<p class="meta">28 Nov 2026 — Sounding 2/5 — {e(s["beat"])}</p>
<p class="thr">§ Part of a running thread, twist {twists} of {len(nodes)}: <a href="#">{e(thread["question"])}</a></p>
<h1>{e(s["headline"])}</h1>
{"".join(out)}
<p class="wcs"><b>What changes the story:</b> {e(s["what_changes_the_story"])}</p>
<p class="key">{" ".join(f"<span>{ICON[k]} {LABEL[k].lower()}</span>" for k in ICON)}</p>
</article>'''


tpl = (Path(__file__).parent / "tpl.html").read_text()
out = tpl.replace("{{A}}", section_a()).replace("{{B}}", section_b()).replace("{{C}}", section_c()).replace("{{D}}", section_d())
(root / "design/directions.html").write_text(out)
print("ok")
