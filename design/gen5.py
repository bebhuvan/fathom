"""Round five: four masthead options replacing the contour map; per-piece lead-line marks replace the map insets."""
import math
import re
import sys

sys.argv = sys.argv[:2]
import gen4 as g4  # page, sections and CSS from round four (regenerates v4 as a side effect)

g = g4.g
e, S, ed, threads, DEPTH, LABEL, ICON = g.e, g.S, g.ed, g.threads, g.DEPTH, g.LABEL, g.ICON
out = g.root / "design/v5"
out.mkdir(parents=True, exist_ok=True)
W = 1440
DWORD = {4: "full PDF", 3: "full article", 1: "preview / abstract"}


def h01(s, salt=""):
    return g.h01(s, salt)


def masthead_row(sub="Chart of the edition · No. 2026·11·28"):
    return f'''<div class="mrow"><p class="wm">Fathom</p><p class="msub"><span>{e(sub)}</span><span>Soundings in fathoms of evidence</span></p></div>'''


# ───────────────── A · lead lines ─────────────────
def leadlines():
    top, unit, H = 70, 100, 700
    col = (W - 380) / 5
    y = lambda d: top + d * unit
    guides = ""
    for d in range(5):
        guides += f'<line class="gd{" s" if d == 0 else ""}" x1="40" x2="{W-40}" y1="{y(d)}" y2="{y(d)}"/>'
        if d:
            guides += f'<text class="gdl" x="40" y="{y(d)-8}">{d} — {DWORD.get(d, "")}</text>' if d in DWORD else f'<text class="gdl" x="40" y="{y(d)-8}">{d}</text>'
    guides += f'<text class="gdl" x="40" y="{top-12}">SURFACE</text>'
    body = ""
    for k, s in enumerate(S, 1):
        x = 190 + col * (k - 1)
        deep = max(DEPTH[x_["ui_icon"]] for x_ in s["sources"])
        bottom = y(deep)
        body += f'<line class="ln" x1="{x:.0f}" x2="{x:.0f}" y1="{top}" y2="{bottom}"/>'
        # fathom marks along the line, as on a real lead line
        for d in range(1, deep):
            body += f'<line class="fm" x1="{x-5:.0f}" x2="{x+5:.0f}" y1="{y(d)}" y2="{y(d)}"/>'
        for i, src in enumerate(s["sources"]):
            d = DEPTH[src["ui_icon"]]
            ty = y(d) - 14 - 26 * i if d == deep else y(d)
            pay = src["ui_icon"] == "paywall-lock"
            body += f'<circle class="tag{" pay" if pay else ""}" cx="{x:.0f}" cy="{ty:.0f}" r="4"/><line class="tl" x1="{x+4:.0f}" x2="{x+16:.0f}" y1="{ty:.0f}" y2="{ty:.0f}"/>'
            body += f'<text class="tg" x="{x+20:.0f}" y="{ty+4:.0f}">{e(src["source_name"])}{" · preview only" if pay else ""}</text>'
        # the lead itself
        body += f'<path class="wt" d="M{x-7:.0f},{bottom} h14 l-3,34 h-8z"/>'
        body += f'<a href="#s{k}" class="anch"><text class="kn" x="{x-7:.0f}" y="{bottom+72}">{k:02d}</text>'
        body += f'<text class="hl" x="{x-7:.0f}" y="{bottom+100}">' + "".join(f'<tspan x="{x-7:.0f}" dy="{0 if i == 0 else 25}">{e(l)}</tspan>' for i, l in enumerate(g.wrap(s["headline"], 21))) + "</text></a>"
        if s.get("running_thread"):
            body += f'<text class="thl" x="{x-7:.0f}" y="{bottom+212}">→ running thread · twist</text>'
    svg = f'<svg class="mast" viewBox="0 0 {W} {H}" role="img" aria-label="Five lead lines, one per Sounding, dropped to the depth of evidence beneath each">{guides}{body}</svg>'
    return masthead_row() + f'<div class="mscroll">{svg}</div>'


# ───────────────── B · echo-sounder strip ─────────────────
def echo():
    pings = []  # (group, label, depth, paywall, sounding_no)
    for k, s in enumerate(S, 1):
        for src in s["sources"]:
            pings.append(("Soundings", src["source_name"], DEPTH[src["ui_icon"]], src["ui_icon"] == "paywall-lock", k))
    for p in ed["paper_to_pulse"]:
        pings.append(("Notices", p["source_name"], DEPTH[p["ui_icon"]], False, None))
    for p in ed["slow_desk"]:
        pings.append(("Passages", p["source_name"], DEPTH[p["ui_icon"]], False, None))
    seen = set()
    for c in ed["outbound_convergence"]:
        for w in c["cited_by"]:
            key = (w["source_name"], w["post_title"])
            if key not in seen:
                seen.add(key)
                pings.append(("Writers citing shared sources", w["source_name"], DEPTH[w["ui_icon"]], w["ui_icon"] == "paywall-lock", None))
    H, top, unit = 430, 86, 64
    left, right = 70, W - 40
    n = len(pings)
    step = (right - left) / n
    y = lambda d: top + d * unit
    paper = "".join(f'<line class="pg" x1="{left + step*i:.1f}" x2="{left + step*i:.1f}" y1="{top}" y2="{y(4)+18}"/>' for i in range(n + 1))
    paper += "".join(f'<line class="pgh" x1="{left}" x2="{right}" y1="{y(d)}" y2="{y(d)}"/><text class="gdl" x="{left-10}" y="{y(d)+4}" text-anchor="end">{d}</text>' for d in range(1, 5))
    paper += f'<line class="surf" x1="{left}" x2="{right}" y1="{top}" y2="{top}"/>'
    trace, returns, marks = [], "", ""
    for i, (grp, lab, d, pay, k) in enumerate(pings):
        cx = left + step * (i + .5)
        by = y(d)
        trace.append((cx, by))
        for j in range(9):
            w = step * (0.82 - j * 0.06)
            op = 1 - j * 0.1
            returns += f'<line class="ret{" pay" if pay else ""}" x1="{cx-w/2:.1f}" x2="{cx+w/2:.1f}" y1="{by + j*3.2:.1f}" y2="{by + j*3.2:.1f}" opacity="{op:.2f}"/>'
        if k and (i == 0 or pings[i - 1][4] != k):
            marks += f'<a href="#s{k}"><circle class="buoy" cx="{cx:.1f}" cy="{top-26}" r="11"/><text class="buoyn" x="{cx:.1f}" y="{top-21.5}" text-anchor="middle">{k}</text></a>'
    d = f"M{trace[0][0]:.1f},{trace[0][1]:.1f}" + "".join(f" C{(a[0]+b[0])/2:.1f},{a[1]:.1f} {(a[0]+b[0])/2:.1f},{b[1]:.1f} {b[0]:.1f},{b[1]:.1f}" for a, b in zip(trace, trace[1:]))
    groups, start = "", 0
    for i in range(1, n + 1):
        if i == n or pings[i][0] != pings[start][0]:
            x0, x1 = left + step * start, left + step * i
            groups += f'<line class="gb" x1="{x0+2:.1f}" x2="{x1-2:.1f}" y1="{H-46}" y2="{H-46}"/><text class="gl" x="{x0+2:.1f}" y="{H-24}">{e(pings[start][0].upper())} · {i-start}</text>'
            start = i
    svg = f'<svg class="mast" viewBox="0 0 {W} {H}" role="img" aria-label="Echo-sounder reading of today’s edition: one ping per source, the return drawn at the depth Fathom read it">{paper}<path class="trace" d="{d}"/>{returns}{marks}{groups}</svg>'
    heads = "".join(f'<li><a href="#s{k}"><span>{k}</span>{e(s["headline"])}</a></li>' for k, s in enumerate(S, 1))
    return masthead_row("Echo sounding of the edition · No. 2026·11·28") + f'<div class="mscroll">{svg}</div><ol class="echo-heads">{heads}</ol>'


# ───────────────── C · field of numerals ─────────────────
def numerals():
    H = 560
    stations = [(110 + (W - 420) * i / 4, 250 + (90 if i % 2 else -40)) for i in range(5)]
    boxes = [(sx - 30, sy - 40, sx + 250, sy + 110) for sx, sy in stations]
    pts = []
    for k, s in enumerate(S, 1):
        for src in s["sources"]:
            pts.append((DEPTH[src["ui_icon"]], src["ui_icon"] == "paywall-lock", src["source_name"] + str(k)))
    for p in ed["paper_to_pulse"] + ed["slow_desk"]:
        pts.append((DEPTH[p["ui_icon"]], False, p["source_name"] + p["title"]))
    for c in ed["outbound_convergence"]:
        for w in c["cited_by"]:
            pts.append((DEPTH[w["ui_icon"]], False, w["source_name"] + w["post_title"] + c["external_url"]))
    placed = []
    for depth, pay, key in pts:
        for attempt in range(60):
            x = 40 + (W - 80) * h01(key, f"x{attempt}")
            y = 40 + (H - 80) * h01(key, f"y{attempt}")
            if any(a <= x <= c and b <= y <= d_ for a, b, c, d_ in boxes):
                continue
            if any((x - px) ** 2 + (y - py) ** 2 < 46 ** 2 for px, py, *_ in placed):
                continue
            placed.append((x, y, depth, pay))
            break
    nums = ""
    for x, y, d, pay in placed:
        nums += (f'<g class="hz"><circle cx="{x:.0f}" cy="{y-5:.0f}" r="12"/><text x="{x:.0f}" y="{y:.0f}" text-anchor="middle">{d}</text></g>' if pay
                 else f'<text class="nm d{d}" x="{x:.0f}" y="{y:.0f}" text-anchor="middle">{d}</text>')
    st = ""
    for k, ((sx, sy), s) in enumerate(zip(stations, S), 1):
        st += f'<a href="#s{k}" class="anch"><text class="bign" x="{sx:.0f}" y="{sy+20:.0f}">{k}</text><text class="hl" x="{sx+56:.0f}" y="{sy-4:.0f}">' + "".join(
            f'<tspan x="{sx+56:.0f}" dy="{0 if i == 0 else 25}">{e(l)}</tspan>' for i, l in enumerate(g.wrap(s["headline"], 20))) + "</text></a>"
    svg = f'<svg class="mast" viewBox="0 0 {W} {H}" role="img" aria-label="Today’s sources as chart soundings: each numeral is one source, given as how deeply Fathom read it">{nums}{st}</svg>'
    return masthead_row() + f'<div class="mscroll">{svg}</div><p class="mnote">Each small numeral is one source behind today’s edition, written as how deeply Fathom read it (4 a full PDF, 3 a full article). Ringed numerals rest on a paywalled preview.</p>'


# ───────────────── D · typographic ─────────────────
def typographic():
    items = ""
    for k, s in enumerate(S, 1):
        deep = max(DEPTH[x["ui_icon"]] for x in s["sources"])
        pay = any(x["ui_icon"] == "paywall-lock" for x in s["sources"])
        items += f'''<li><a href="#s{k}"><span class="tn">{k}</span><span class="tt">{e(s["headline"])}</span><span class="td">{"".join('<i class="on"></i>' if d < deep else '<i></i>' for d in range(4))}{" ◌" if pay else ""}</span></a></li>'''
    ticks = "".join(f'<span style="left:{i*25}%"><b>{i}</b></span>' for i in range(5))
    return f'''<div class="tmast"><div class="tm-l"><p class="tm-k">Saturday 28 November 2026 · No. 2026·11·28</p><h1 class="tm-wm">Fathom</h1>
<div class="ruler">{ticks}</div><p class="tm-s">An edition in fathoms of evidence: soundings, running threads and field guides, read to the bottom.</p></div>
<ol class="tm-c">{items}</ol></div>'''


# ───────────────── per-piece mark replacing the map inset ─────────────────
def mark(k, size):
    s = S[k - 1]
    h = 150 if size > 200 else 112
    unit = (h - 26) / 4
    deep = max(DEPTH[x["ui_icon"]] for x in s["sources"])
    x = 26
    o = f'<svg class="lmark" viewBox="0 0 120 {h}" role="img" aria-label="Lead line for Sounding {k}: deepest source read to {DWORD[deep]}">'
    o += f'<line class="surfm" x1="4" x2="116" y1="8" y2="8"/>'
    for d in range(1, 5):
        o += f'<line class="gm" x1="4" x2="116" y1="{8+d*unit:.1f}" y2="{8+d*unit:.1f}"/>'
    o += f'<line class="ln" x1="{x}" x2="{x}" y1="8" y2="{8+deep*unit:.1f}"/><path class="wt" d="M{x-5},{8+deep*unit:.1f} h10 l-2,16 h-6z"/>'
    for i, src in enumerate(s["sources"]):
        d = DEPTH[src["ui_icon"]]
        yy = 8 + d * unit - (10 + 12 * i if d == deep else 0)
        o += f'<circle class="tag{" pay" if src["ui_icon"] == "paywall-lock" else ""}" cx="{x}" cy="{yy:.1f}" r="3.2"/>'
    o += f'<text class="mk-k" x="{x+14}" y="{8+deep*unit+14:.1f}">{deep} fm</text></svg>'
    return o


def lead(s):
    rec = next((r for r in s["receipts"] if r["ui_icon"] != "paywall-lock"), s["receipts"][0])
    para = s["body_markdown"].split("\n\n")[0]
    srcs = "".join(f'<li><span class="dbar">{"".join("<i class=on></i>" if d < DEPTH[x["ui_icon"]] else "<i></i>" for d in range(4))}</span><b>{e(x["source_name"])}</b> {LABEL[x["ui_icon"]]}</li>' for x in s["sources"])
    return f'''<article class="lead" id="s1"><div class="lt-col">{g4.kicker(1, s)}
<h2><a href="#">{e(s["headline"])}</a></h2><p class="first">{g4.cites_html(para)}</p><a class="more" href="#">Read the sounding</a></div>
<aside class="lr-col"><div class="wcs"><p class="lab">What changes the story</p><p>{e(s["what_changes_the_story"])}</p></div>
<blockquote class="rcpt"><p>“{e(rec["quote"])}”</p><footer>{ICON[rec["ui_icon"]]} {e(rec["source_name"])} · verified verbatim</footer></blockquote>
<div class="srclist"><p class="lab">Sources, by depth read</p><ul>{srcs}</ul></div></aside></article>'''


CSS5 = """
.optbar{display:flex;gap:6px;align-items:center;padding:8px 28px;background:var(--ink);color:var(--paper);font:500 12.5px Grot,sans-serif;overflow-x:auto;white-space:nowrap}
.optbar b{margin-right:10px;font-weight:700}.optbar a{padding:4px 10px;border:1px solid transparent;opacity:.7}.optbar a[aria-current]{border-color:currentColor;opacity:1}
.mrow{display:flex;justify-content:space-between;align-items:flex-end;gap:24px;padding:26px 40px 10px;flex-wrap:wrap}
.mrow .wm{font:250 clamp(56px,7vw,104px)/.85 News,serif;letter-spacing:-.03em;margin:0}
.msub{display:flex;flex-direction:column;align-items:flex-end;gap:4px;margin:0 0 6px;font:600 11px Grot,sans-serif;letter-spacing:.18em;text-transform:uppercase;color:var(--chart)}
.msub span+span{font:italic 400 15px News,serif;letter-spacing:0;text-transform:none;color:var(--ink2)}
.mscroll{overflow-x:auto;border-bottom:1px solid var(--rule)}
.mast{width:100%;height:auto;display:block}
.gd{stroke:var(--chart);stroke-width:.6;opacity:.35;stroke-dasharray:2 5}.gd.s{stroke-dasharray:none;opacity:1;stroke-width:1.2}
.gdl{font:600 10.5px Grot,sans-serif;letter-spacing:.14em;fill:var(--chart);opacity:.85}
.ln{stroke:var(--ink);stroke-width:1.3}.fm{stroke:var(--ink);stroke-width:1.3}
.tag{fill:var(--paper);stroke:var(--ink);stroke-width:1.3}.tag.pay{stroke:var(--over);stroke-dasharray:1.5 2}
.tl{stroke:var(--ink3);stroke-width:.8}.tg{font:italic 400 14px News,serif;fill:var(--ink2)}
.wt{fill:var(--ink)}
.kn{font:700 12px Grot,sans-serif;fill:var(--over);letter-spacing:.1em}
.hl{font:italic 350 22px News,serif;fill:var(--ink)}.anch:hover .hl{fill:var(--over)}
.thl{font:italic 400 15px News,serif;fill:var(--over)}
/* echo */
.pg{stroke:var(--chart);stroke-width:.4;opacity:.25}.pgh{stroke:var(--chart);stroke-width:.5;opacity:.35}.surf{stroke:var(--chart);stroke-width:1.2}
.ret{stroke:var(--ink);stroke-width:2.2}.ret.pay{stroke:var(--over);stroke-dasharray:2 2}
.trace{fill:none;stroke:var(--chart);stroke-width:1;opacity:.7}
.buoy{fill:var(--over)}.buoyn{font:700 12px Grot,sans-serif;fill:#fff}
.gb{stroke:var(--ink);stroke-width:1.2}.gl{font:600 10.5px Grot,sans-serif;letter-spacing:.12em;fill:var(--ink2)}
.echo-heads{list-style:none;margin:0;padding:18px 40px 4px;display:grid;grid-template-columns:repeat(5,1fr);gap:24px;border-bottom:1px solid var(--rule)}
.echo-heads a{display:block;font:italic 350 20px/1.2 News,serif;padding-bottom:18px}.echo-heads a:hover{color:var(--over)}
.echo-heads span{display:block;font:700 12px Grot,sans-serif;font-style:normal;color:var(--over);margin-bottom:6px}
/* numerals */
.nm{font:italic 300 21px News,serif;fill:var(--chart)}.nm.d4{font-weight:500}
.hz circle{fill:none;stroke:var(--over);stroke-dasharray:1.2 3}.hz text{font:italic 300 21px News,serif;fill:var(--over)}
.bign{font:200 64px News,serif;fill:var(--over)}
.mnote{max-width:1280px;margin:12px auto 0;padding:0 40px;font:italic 400 15px News,serif;color:var(--ink2)}
/* typographic */
.tmast{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:64px;padding:48px 40px 56px;border-bottom:1px solid var(--rule);align-items:end}
.tm-k{font:600 11px Grot,sans-serif;letter-spacing:.18em;text-transform:uppercase;color:var(--chart);margin:0 0 28px}
.tm-wm{font:200 clamp(110px,15vw,230px)/.86 News,serif;letter-spacing:-.045em;margin:0 0 30px;margin-left:-.04em}
.ruler{position:relative;height:30px;border-top:1.5px solid var(--ink);margin:0 0 20px}
.ruler span{position:absolute;top:0;border-left:1.5px solid var(--ink);height:10px}.ruler span:nth-child(odd){height:14px}
.ruler b{position:absolute;top:16px;left:-4px;font:italic 400 14px News,serif;color:var(--ink2)}
.ruler span:last-child b{left:-10px}
.tm-s{font:italic 400 20px/1.4 News,serif;color:var(--ink2);margin:0;max-width:30em}
.tm-c{list-style:none;margin:0;padding:0;border-top:1px solid var(--ink)}
.tm-c a{display:grid;grid-template-columns:34px 1fr auto;gap:14px;align-items:baseline;padding:13px 0;border-bottom:1px solid var(--rule);font:400 20px/1.25 News,serif}
.tm-c a:hover .tt{color:var(--over)}.tn{font:700 12px Grot,sans-serif;color:var(--over)}
.td{display:flex;gap:3px;align-items:center;color:var(--over);font-size:13px}.td i,.dbar i{display:inline-block;width:12px;height:5px;border:1px solid var(--ink3)}.td i.on,.dbar i.on{background:var(--ink);border-color:var(--ink)}
/* per-piece lead line */
.lmark{width:120px;height:auto;overflow:visible}.surfm{stroke:var(--chart);stroke-width:1.2}.gm{stroke:var(--chart);stroke-width:.5;opacity:.35;stroke-dasharray:2 4}
.mk-k{font:italic 400 13px News,serif;fill:var(--ink2)}
.card{grid-template-columns:120px 1fr}
.srclist{margin-top:26px;border-top:1px solid var(--rule);padding-top:16px}.srclist ul{list-style:none;margin:6px 0 0;padding:0;font-size:16px}.srclist li{display:flex;gap:12px;align-items:center;padding:5px 0;color:var(--ink2)}.srclist b{color:var(--ink);font-weight:500}
.dbar{display:inline-flex;gap:2px}
@media (max-width:760px){
 .mast{min-width:900px}.mrow{padding:18px 16px 8px}.msub{align-items:flex-start}.echo-heads{grid-template-columns:1fr;padding:12px 16px}.mnote{padding:0 16px}
 .tmast{grid-template-columns:1fr;gap:32px;padding:28px 16px 36px}.card{grid-template-columns:84px 1fr}.lmark{width:84px}
}
"""

VARIANTS = [("leadlines", "A · Lead lines", leadlines), ("echo", "B · Echo sounder", echo), ("numerals", "C · Numerals", numerals), ("type", "D · Typographic", typographic)]
g4.CSS += CSS5
g4.lead = lead
g4.inset = mark
for slug, label, fn in VARIANTS:
    g4.chart = fn
    html = g4.page()
    bar = '<div class="optbar"><b>Masthead options</b>' + "".join(f'<a href="{s}.html"{" aria-current=page" if s == slug else ""}>{e(l)}</a>' for s, l, _ in VARIANTS) + "</div>"
    html = html.replace("<body>", "<body>" + bar, 1)
    html = html.replace('<div class="chartscroll">', '<div class="hero">', 1)
    (out / f"{slug}.html").write_text(html)
print("ok")
