"""Round four: white / near-black grounds, Newsreader + Schibsted Grotesk, chart insets per piece, real editorial layouts."""
import math
import re
import sys

sys.argv = sys.argv[:2]
import gen2 as g  # data + contour tracing helpers (also regenerates round two; harmless)

e, S, ed, threads, DEPTH, LABEL, ICON = g.e, g.S, g.ed, g.threads, g.DEPTH, g.LABEL, g.ICON
out = g.root / "design/v4"
out.mkdir(parents=True, exist_ok=True)
W, H = 1440, 860
SLOTS = [(150, 330), (600, 250), (720, 520), (170, 650), (1010, 690)]


def cites_html(md):
    # adjacent citations [1][2] read as one mark "1,2"
    return re.sub(r"\s*((?:\[\d+\])+)", lambda m: f'<sup class="cn">{",".join(re.findall(r"\d+", m.group(1)))}</sup>', e(md))


# ───────────────────────── master chart ─────────────────────────
def chart():
    P2P = {"NBER Working Papers": "economics", "CEPR / VoxEU": "economics", "RBI Speeches": "central-banks", "RBI Press Releases": "central-banks"}
    clusters = [(s["beat"], "s", s["headline"], [(DEPTH[x["ui_icon"]], x["ui_icon"], x["source_name"]) for x in s["sources"]], k, s) for k, s in enumerate(S, 1)]
    clusters += [(P2P.get(p["source_name"], "economics"), "p", p["source_name"], [(DEPTH[p["ui_icon"]], p["ui_icon"], p["source_name"])], None, p) for p in ed["paper_to_pulse"]]
    clusters += [(p.get("beat") or "economics", "p", p["source_name"], [(DEPTH[p["ui_icon"]], p["ui_icon"], p["source_name"])], None, p) for p in ed["slow_desk"]]
    placed, anchors, regions = [], {}, []
    for c in [c for c in clusters if c[1] == "s"]:
        cx, cy = SLOTS[c[4] - 1]
        n = len(c[3])
        pts = [(cx + (38 if n > 1 else 0) * math.cos(math.pi * (m + 1) / (n + 1) + math.pi / 2),
                cy - (38 if n > 1 else 0) * math.sin(math.pi * (m + 1) / (n + 1) + math.pi / 2), *c[3][m]) for m in range(n)]
        placed.append((c, cx, cy, pts))
        anchors.setdefault(c[0], (cx, cy))
        if c[0] not in [r[0] for r in regions]:
            regions.append((c[0], cx, cy))
    OPEN, used = [(1230, 470), (470, 790)], {}
    for c in [c for c in clusters if c[1] != "s"]:
        if c[0] in anchors:
            ax, ay = anchors[c[0]]
            k = used.get(c[0], 0)
            used[c[0]] = k + 1
            offs = [(70, 130), (240, 130), (70, 215)] if ax < 300 else [(-90, 115), (-250, 140), (-250, 230), (-110, 215)]
            cx, cy = ax + offs[k % len(offs)][0], ay + offs[k % len(offs)][1]
        else:
            cx, cy = OPEN.pop(0)
            regions.append((c[0], cx, cy))
            anchors[c[0]] = (cx, cy)
        placed.append((c, cx, cy, [(cx, cy, *c[3][0])]))

    step = 8
    nx, ny = W // step + 1, H // step + 1
    sig2 = 2 * 70 ** 2
    allpts = [p for pl in placed for p in pl[3]]
    field = [[-1.0 if i in (0, nx - 1) or j in (0, ny - 1) else
              sum({4: 1.25, 3: 0.9}.get(d, -0.55) * math.exp(-((i * step - px) ** 2 + (j * step - py) ** 2) / sig2) for px, py, d, _, _ in allpts)
              for i in range(nx)] for j in range(ny)]
    rect = f"M0,0H{W}V{H}H0Z"
    tint, iso = "", ""
    for n, lvl in enumerate([0.05, 0.13, 0.22, 0.33, 0.46, 0.6, 0.76, 0.94, 1.14, 1.36]):
        d = "".join(g.smooth(l) for l in g.marching(field, nx, ny, step, lvl))
        if d:
            if n < 5:
                tint += f'<path class="tint" fill-rule="evenodd" d="{rect}{d}"/>'
            iso += f'<path class="iso{" major" if n in (1, 4, 8) else ""}" d="{d}"/>'

    marks, buoys, names = "", "", ""
    for c, cx, cy, pts in placed:
        for px, py, d, icon, name in pts:
            if d <= 1:
                marks += f'<g class="hazard"><circle cx="{px:.1f}" cy="{py:.1f}" r="16"/><path d="M{px-5:.1f},{py:.1f}h10M{px:.1f},{py-5:.1f}v10"/></g>'
                names += f'<text class="hz" x="{px:.1f}" y="{py+32:.1f}" text-anchor="middle">{"preview only" if icon == "paywall-lock" else "abstract only"}</text>'
            else:
                marks += f'<text class="snd" x="{px:.1f}" y="{py+6:.1f}" text-anchor="middle">{d}</text>'
        if c[1] == "s":
            k, s = c[4], c[5]
            buoys += f'<circle class="buoy-ring" cx="{cx}" cy="{cy}" r="17"/><circle class="buoy" cx="{cx}" cy="{cy}" r="12"/><text class="buoyn" x="{cx}" y="{cy+4.5}" text-anchor="middle">{k}</text>'
            tx = cx + 56
            names += f'<a href="#s{k}" class="anch"><text class="feat" x="{tx}" y="{cy-10}">' + "".join(
                f'<tspan x="{tx}" dy="{0 if i == 0 else 25}">{e(l)}</tspan>' for i, l in enumerate(g.wrap(c[2], 25))) + "</text></a>"
            rt = s.get("running_thread")
            if rt:
                y = cy + 64
                buoys += f'<path class="course" d="M{cx},{cy+18} Q{cx+30},{y} {cx+120},{y} L{W-70},{y}"/><path class="coursehead" d="M{W-70},{y-6} l14,6 l-14,6z"/>'
                names += f'<text class="coursel" x="{W-80}" y="{y-10}" text-anchor="end">to the Plot · {rt["operation"].lower()} · export controls</text>'
        else:
            names += f'<text class="minor" x="{cx:.1f}" y="{cy+26:.1f}" text-anchor="middle">{e(c[2])}</text>'
    names += "".join(f'<text class="region" x="{rx-6:.0f}" y="{ry-64:.0f}">{e(r.replace("-", " ").upper())}</text>' for r, rx, ry in regions)

    grad = ""
    for k, x in enumerate(range(14, W - 14, 48)):
        if k % 2 == 0:
            grad += f'<rect class="gr" x="{x}" y="8" width="48" height="4"/><rect class="gr" x="{x}" y="{H-12}" width="48" height="4"/>'
    for k, y in enumerate(range(14, H - 14, 48)):
        if k % 2 == 0:
            grad += f'<rect class="gr" x="8" y="{y}" width="4" height="48"/><rect class="gr" x="{W-12}" y="{y}" width="4" height="48"/>'
    frame = f'<rect class="nl" x="8" y="8" width="{W-16}" height="{H-16}"/><rect class="nl" x="12" y="12" width="{W-24}" height="{H-24}"/>{grad}'

    # The wordmark block: a lead line hangs from the title, marked at each fathom of evidence.
    bx, by, bw, bh = 1018, 48, 372, 244
    ticks = "".join(f'<line class="lt" x1="{bx+44+i*71}" x2="{bx+44+i*71}" y1="{by+150}" y2="{by+(160 if i % 2 else 164)}"/><text class="ltn" x="{bx+44+i*71}" y="{by+180}" text-anchor="middle">{i}</text>' for i in range(5))
    block = f'''<g class="block"><rect class="bbg" x="{bx}" y="{by}" width="{bw}" height="{bh}"/><rect class="bln" x="{bx+5}" y="{by+5}" width="{bw-10}" height="{bh-10}"/>
<text class="bk" x="{bx+44}" y="{by+44}">CHART OF THE EDITION</text><text class="bk r" x="{bx+bw-44}" y="{by+44}" text-anchor="end">No. 2026·11·28</text>
<text class="wm" x="{bx+bw/2}" y="{by+124}" text-anchor="middle">Fathom</text>
<line class="ll" x1="{bx+44}" x2="{bx+328}" y1="{by+150}" y2="{by+150}"/>{ticks}
<text class="bsub" x="{bx+bw/2}" y="{by+216}" text-anchor="middle">Soundings in fathoms of evidence · Saturday 28 November</text></g>'''
    sx, sy = 600, H - 86
    legend = f'<g class="legend"><text class="bk" x="{sx}" y="{sy}">HOW TO READ THE CHART</text><text class="lg" x="{sx}" y="{sy+22}">Numerals: how deeply Fathom read each source — 4 a full PDF, 3 a full article.</text><text class="lg" x="{sx}" y="{sy+42}">White water: well-read evidence agrees. Dotted rings: claims resting on previews or abstracts.</text></g>'
    base = f'<g id="sheet"><rect class="water" width="{W}" height="{H}"/>{tint}{iso}{marks}{buoys}</g>'
    return f'''<svg class="chart" viewBox="0 0 {W} {H}" role="img" aria-labelledby="ct"><title id="ct">Chart of today’s edition: five Soundings and the sources beneath them, shaded by how deeply Fathom read each one.</title>
{base}{names}{block}{legend}{frame}</svg>'''


def inset(k, size, label=True):
    r = size / 2
    # keep the crop on the sheet; the buoy may then sit off-centre, which reads like a real chart inset
    cx = min(max(SLOTS[k - 1][0], r + 8), W - r - 8)
    cy = min(max(SLOTS[k - 1][1], r + 8), H - r - 8)
    gr = "".join(f'<rect class="gr" x="{cx-r+x}" y="{cy-r}" width="{size/8}" height="2.5"/><rect class="gr" x="{cx-r+x}" y="{cy+r-2.5}" width="{size/8}" height="2.5"/>' for x in [i * size / 4 for i in range(4)])
    return f'''<svg class="inset" viewBox="{cx-r} {cy-r} {size} {size}" role="img" aria-label="Detail of today’s chart around Sounding {k}"><use href="#sheet"/>
<rect class="nl" x="{cx-r+.5}" y="{cy-r+.5}" width="{size-1}" height="{size-1}"/>{gr}</svg>'''


# ───────────────────────── text blocks ─────────────────────────
def kicker(k, s):
    pv = "".join(f'<span class="pv" title="{e(x["source_name"])}: {LABEL[x["ui_icon"]]}">{ICON[x["ui_icon"]]}</span>' for x in s["sources"])
    return f'<p class="kick"><span class="no">{k:02d}</span><span class="bt">{e(s["beat"].replace("-", " "))}</span><span class="pvs">{pv}</span></p>'


def thread_line(s):
    rt = s.get("running_thread")
    if not rt:
        return ""
    th = next(t for t in threads if t["slug"] == rt["slug"])
    nodes = list(reversed(th["nodes"]))
    glyphs = ""
    for i, n in enumerate(nodes):
        x = 6 + i * 22
        cls = "on" if i == len(nodes) - 1 else ""
        glyphs += (f'<rect class="tn {cls}" x="{x-4}" y="2" width="8" height="8" transform="rotate(45 {x} 6)"/>' if n["transition_type"] == "TWIST"
                   else f'<circle class="tn {cls}" cx="{x}" cy="6" r="4.2"/>')
    return f'''<a class="thread" href="#"><svg viewBox="0 0 {12 + 22*(len(nodes)-1)} 12" aria-hidden="true"><line x1="6" x2="{6 + 22*(len(nodes)-1)}" y1="6" y2="6"/>{glyphs}</svg>
<span><b>Running thread · {rt["operation"].lower()} {sum(1 for n in nodes if n["transition_type"] == "TWIST")} of {len(nodes)}</b>{e(rt["question"])}</span></a>'''


def lead(s):
    rec = next((r for r in s["receipts"] if r["ui_icon"] != "paywall-lock"), s["receipts"][0])
    para = s["body_markdown"].split("\n\n")[0]
    return f'''<article class="lead" id="s1"><div class="lt-col">{kicker(1, s)}
<h2><a href="#">{e(s["headline"])}</a></h2><p class="first">{cites_html(para)}</p><a class="more" href="#">Read the sounding</a></div>
<aside class="lr-col"><figure>{inset(1, 380)}<figcaption>Detail from today’s chart. Buoy 1 sits on two sources; the dotted ring is a paywalled preview Fathom could only half read.</figcaption></figure>
<div class="wcs"><p class="lab">What changes the story</p><p>{e(s["what_changes_the_story"])}</p></div>
<blockquote class="rcpt"><p>“{e(rec["quote"])}”</p><footer>{ICON[rec["ui_icon"]]} {e(rec["source_name"])} · verified verbatim</footer></blockquote></aside></article>'''


def card(k, s):
    return f'''<article class="card" id="s{k}">{inset(k, 230)}<div>{kicker(k, s)}<h3><a href="#">{e(s["headline"])}</a></h3>
<p class="dek">{e(g.first_sentence(s["body_markdown"]))}</p>
<p class="wcs-s"><span>What changes the story</span>{e(s["what_changes_the_story"])}</p>{thread_line(s)}</div></article>'''


def notices():
    rows = ""
    for i, p in enumerate(ed["paper_to_pulse"], 1):
        finding = e(p["finding"])
        m = re.match(r"(Yes|No|Partly|Mostly)\.\s*(.*)", p["finding"])
        if m:
            finding = f'<strong>{m.group(1)}.</strong> {e(m.group(2))}'
        rows += f'''<article class="notice"><div class="n-src"><span class="no">N{i}</span><span class="who">{e(p["source_name"])}</span><span class="pv">{ICON[p["ui_icon"]]} {LABEL[p["ui_icon"]]}</span></div>
<h3><a href="{e(p["url"])}">{e(p["question"])}</a></h3><div class="n-ans"><p>{finding}</p><p class="why"><span>Why it matters</span>{e(p["why_it_matters"])}</p></div></article>'''
    return rows


def passages():
    out_ = ""
    for p in ed["slow_desk"]:
        q = p["verbatim_quote"].strip()
        out_ += f'''<article class="passage"><blockquote>{e(q)}</blockquote><div class="p-meta"><p class="who">{e(p["source_name"])}</p>
<h3><a href="{e(p["url"])}">{e(p["title"])}</a></h3><p class="hook">{e(p["hook"])}</p>
<p class="len"><span class="rbar" style="--m:{p["read_minutes"]}"></span>{p["read_minutes"]} minute read · {LABEL[p["ui_icon"]]}</p></div></article>'''
    return out_


def spark(svg_src, idx):
    paths = re.findall(r'<path d="([^"]+)"', svg_src)
    pts = [tuple(map(float, m)) for m in re.findall(r"([\d.]+),([\d.]+)", paths[idx])]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    sx = lambda v: 2 + (v - min(xs)) / ((max(xs) - min(xs)) or 1) * 216
    sy = lambda v: 4 + (v - min(ys)) / ((max(ys) - min(ys)) or 1) * 40
    d = "M" + " L".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in pts)
    return f'<svg class="spark" viewBox="0 0 220 48" aria-hidden="true"><path d="{d}"/><circle cx="{sx(xs[-1]):.1f}" cy="{sy(ys[-1]):.1f}" r="3"/></svg>'


def numbers():
    o, seen = "", set()
    for t in threads:
        v = t.get("visual")
        if not v or v["title"] in seen:
            continue
        seen.add(v["title"])
        i, sb = max(enumerate(v["scoreboard"]), key=lambda r: abs(r[1]["delta"]))
        val, rest = sb["latest"].split(" ", 1)
        year = re.search(r"\((\d{4})\)", rest).group(1)
        unit = re.sub(r"\s*\(\d{4}\)", "", rest)
        place, what = sb["label"].split(" · ", 1)
        f = float(val)
        big = f"{f:.2f}" if f < 1 else f"{f:,.4g}"
        o += f'''<div class="num"><p class="lab"><b>{e(place)}</b> {e(what)}</p><p class="big">{big}</p><p class="unit">{e(unit)} · {year}</p>{spark(v["svg"], i)}
<p class="q"><a href="#">{e(t["question"])}</a></p></div>'''
    return o


def page():
    fonts = (g.ff("News", "Newsreader.ttf", weight="200 800") + g.ff("News", "Newsreader-Italic.ttf", weight="200 800", style="italic")
             + g.ff("Grot", "SchibstedGrotesk.ttf", weight="400 900") + g.ff("Grot", "SchibstedGrotesk-Italic.ttf", weight="400 900", style="italic"))
    css = CSS
    body = f'''<header class="bar"><p class="date">Saturday 28 November 2026</p><nav aria-label="Sections"><a href="#" aria-current="page">Today</a><a href="#">Threads</a><a href="#">Field Guides</a><a href="#">Archive</a></nav><button class="theme" type="button" aria-pressed="false">Dark</button></header>
<div class="chartscroll">{chart()}</div>
<main>
<section class="sec"><header class="sh"><h2>Soundings</h2><p>Five readings taken this morning from primary research and independent writers</p></header>
{lead(S[0])}<div class="cards">{"".join(card(k, s) for k, s in enumerate(S[1:], 2))}</div></section>
<section class="under"><div class="in"><header class="sh"><h2>Under the stories</h2><p>The slow numbers the running threads are arguing about</p></header><div class="nums">{numbers()}</div></div></section>
<section class="sec"><header class="sh"><h2>Notices</h2><p>Working papers and central-bank releases that moved, and that almost nobody mentioned</p></header>{notices()}</section>
<section class="sec"><header class="sh"><h2>Passages</h2><p>Long reads worth the time, introduced in the writer’s own words</p></header><div class="passages">{passages()}</div></section>
</main><footer class="foot"><p>Fathom · every quotation verified against its source · <a href="#">RSS</a></p></footer>
<script>
const b=document.querySelector('.theme'),r=document.documentElement;const set=d=>{{r.dataset.theme=d?'dark':'light';b.textContent=d?'Light':'Dark';b.setAttribute('aria-pressed',d)}};
set(r.dataset.theme==='dark');b.onclick=()=>{{const d=r.dataset.theme!=='dark';set(d);try{{localStorage.setItem('fathom-theme',d?'dark':'light')}}catch(_){{}}}};
</script>'''
    html = g.shell("v4", "Round four", fonts, css, body)
    # the mock nav from earlier rounds isn't wanted here: this page carries its own header
    html = re.sub(r'<nav class="mocknav".*?</nav>', "", html, flags=re.S)
    return re.sub(r"<script>document.getElementById\('theme'\).*?</script>", "", html, flags=re.S)


CSS = """
:root{--paper:#FFFFFF;--ink:#101216;--ink2:#4B505A;--ink3:#8B909A;--rule:#E3E5E9;--chart:#1B3D91;--water:#FFFFFF;--over:#D7265F;--band:#101216;--bandink:#F4F4F2}
[data-theme=dark]{--paper:#0D0E11;--ink:#F1F1EE;--ink2:#A8ACB5;--ink3:#6C717B;--rule:#25272D;--chart:#86A8F7;--water:#0D0E11;--over:#FF5C8F;--band:#16181D;--bandink:#F1F1EE}
body{background:var(--paper);color:var(--ink);font:400 19px/1.58 News,Georgia,serif;font-optical-sizing:auto;-webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}
::selection{background:var(--over);color:#fff}
a{color:inherit;text-decoration:none}
h2,h3{margin:0;font-weight:400}
.mk{width:.78em;height:.9em}
/* top bar */
.bar{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;padding:14px 28px;font:500 13px/1 Grot,sans-serif;border-bottom:1px solid var(--rule)}
.bar .date{margin:0;color:var(--ink2)}
.bar nav{display:flex;gap:28px}.bar nav a{color:var(--ink2);padding:4px 0;border-bottom:1.5px solid transparent}.bar nav a:hover{color:var(--ink)}.bar nav a[aria-current]{color:var(--ink);border-color:var(--ink)}
.theme{justify-self:end;font:500 13px Grot,sans-serif;background:none;border:1px solid var(--rule);color:var(--ink);padding:6px 12px;border-radius:0;cursor:pointer}.theme:hover{border-color:var(--ink)}
/* chart */
.chartscroll{overflow-x:auto}
.chart{width:100%;height:auto;display:block}
.water{fill:var(--water)}.tint{fill:var(--chart);opacity:.05}
.iso{fill:none;stroke:var(--chart);stroke-width:.6;opacity:.45}.iso.major{stroke-width:1;opacity:.7}
.nl{fill:none;stroke:var(--chart);stroke-width:1}.gr{fill:var(--chart)}
.region{font:600 11.5px Grot,sans-serif;fill:var(--chart);letter-spacing:.38em;opacity:.8}
.snd{font:italic 300 19px News,serif;fill:var(--chart)}
.hazard circle{fill:none;stroke:var(--chart);stroke-width:1;stroke-dasharray:1.2 3.2}.hazard path{stroke:var(--chart);stroke-width:1.1}
.hz{font:italic 400 13px News,serif;fill:var(--chart)}
.buoy{fill:var(--over)}.buoy-ring{fill:none;stroke:var(--over);stroke-width:.8}.buoyn{font:700 13px Grot,sans-serif;fill:#fff}
.feat{font:italic 350 23px News,serif;fill:var(--ink)}.anch:hover .feat{fill:var(--over)}
.minor{font:italic 400 14px News,serif;fill:var(--chart)}
.course{fill:none;stroke:var(--over);stroke-width:1.3;stroke-dasharray:10 6}.coursehead{fill:var(--over)}
.coursel{font:italic 400 15px News,serif;fill:var(--over)}
.bbg{fill:var(--paper)}.bln{fill:none;stroke:var(--chart);stroke-width:.8}
.bk{font:600 10.5px Grot,sans-serif;letter-spacing:.2em;fill:var(--chart)}
.wm{font:300 86px News,serif;fill:var(--ink);letter-spacing:-.02em;font-variation-settings:"opsz" 72}
.ll{stroke:var(--ink);stroke-width:1.2}.lt{stroke:var(--ink);stroke-width:1.2}.ltn{font:italic 400 13px News,serif;fill:var(--ink2)}
.bsub{font:italic 400 14px News,serif;fill:var(--ink2)}
.lg{font:italic 400 14px News,serif;fill:var(--ink2)}
/* sections */
main{max-width:1280px;margin:0 auto;padding:0 32px}
.sec{padding-top:96px}
.sh{display:grid;grid-template-columns:240px 1fr;gap:32px;align-items:baseline;border-top:2px solid var(--ink);padding-top:14px;margin-bottom:40px}
.sh h2{font:700 13px Grot,sans-serif;letter-spacing:.16em;text-transform:uppercase}
.sh p{margin:0;font:italic 400 20px News,serif;color:var(--ink2)}
.kick{display:flex;gap:14px;align-items:baseline;margin:0 0 14px;font:600 12px Grot,sans-serif;letter-spacing:.1em;text-transform:uppercase}
.kick .no{color:var(--over);font-weight:700}.kick .bt{color:var(--ink2)}.kick .pvs{color:var(--ink3);letter-spacing:0;display:flex;gap:4px}
/* lead */
.lead{display:grid;grid-template-columns:minmax(0,7fr) minmax(0,5fr);gap:64px;padding-bottom:64px;border-bottom:1px solid var(--rule)}
.lead h2{font:300 clamp(40px,5vw,72px)/1.02 News,serif;letter-spacing:-.022em;margin:0 0 28px;text-wrap:balance}
.lead h2 a:hover,.card h3 a:hover,.notice h3 a:hover,.passage h3 a:hover{color:var(--over)}
.first{font-size:21px;line-height:1.6;margin:0 0 24px;max-width:34em}
.first::first-letter{font:300 4.1em/.8 News,serif;float:left;margin:.07em .09em 0 0;color:var(--ink)}
.cn{font:600 .55em Grot,sans-serif;color:var(--over);margin-left:.1em}
.more{font:600 13px Grot,sans-serif;letter-spacing:.06em;text-transform:uppercase;border-bottom:1.5px solid var(--over);padding-bottom:2px}
.lr-col figure{margin:0 0 28px}.inset{width:100%;height:auto;display:block}
.lr-col figcaption{font:italic 400 15px/1.45 News,serif;color:var(--ink2);margin-top:10px}
.wcs{border-left:2px solid var(--over);padding:2px 0 2px 18px;margin-bottom:28px}
.lab{font:700 11px Grot,sans-serif;letter-spacing:.14em;text-transform:uppercase;color:var(--over);margin:0 0 6px}
.wcs p:last-child{margin:0;font:italic 400 21px/1.4 News,serif}
.rcpt{margin:0;padding:18px 0 0;border-top:1px solid var(--rule)}.rcpt p{margin:0 0 10px;font:400 17px/1.5 News,serif;color:var(--ink2)}
.rcpt footer{font:500 12.5px Grot,sans-serif;color:var(--ink3)}
/* cards */
.cards{display:grid;grid-template-columns:1fr 1fr;gap:0 64px}
.card{display:grid;grid-template-columns:150px 1fr;gap:28px;padding:40px 0;border-bottom:1px solid var(--rule)}
.card .inset{width:150px}
.card h3{font:400 30px/1.1 News,serif;letter-spacing:-.012em;margin:0 0 12px;text-wrap:balance}
.dek{margin:0 0 16px;color:var(--ink2);font-size:18px}
.wcs-s{margin:0;font:italic 400 17px/1.45 News,serif}.wcs-s span{display:block;font:700 10.5px Grot,sans-serif;font-style:normal;letter-spacing:.14em;text-transform:uppercase;color:var(--over);margin-bottom:3px}
.thread{display:grid;grid-template-columns:auto 1fr;gap:12px;align-items:start;margin-top:18px;padding-top:14px;border-top:1px solid var(--rule);font:italic 400 16px/1.4 News,serif}
.thread svg{width:58px;height:14px;margin-top:4px;overflow:visible}.thread line{stroke:var(--over);stroke-width:1}
.tn{fill:var(--paper);stroke:var(--over);stroke-width:1.2}.tn.on{fill:var(--over)}
.thread b{display:block;font:700 10.5px Grot,sans-serif;font-style:normal;letter-spacing:.14em;text-transform:uppercase;color:var(--over);margin-bottom:2px}
.thread:hover span{text-decoration:underline;text-decoration-color:var(--over)}
/* numbers band */
.under{background:var(--band);color:var(--bandink);margin:96px calc(50% - 50vw) 0;padding:0 0 72px}
.under .in{max-width:1280px;margin:auto;padding:0 32px}
.under .sh{border-top-color:var(--bandink);padding-top:14px}.under .sh p{color:color-mix(in srgb,var(--bandink) 65%,transparent)}
.under{padding-top:72px}
.nums{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:40px}
.num .lab{font:500 13px/1.35 Grot,sans-serif;color:color-mix(in srgb,var(--bandink) 70%,transparent);letter-spacing:0;text-transform:none;margin:0 0 10px;min-height:2.7em}
.num .lab b{color:var(--bandink);font-weight:700}
.num .big{font:200 clamp(52px,5.2vw,80px)/.9 News,serif;margin:0;letter-spacing:-.03em;font-variant-numeric:lining-nums tabular-nums}
.num .unit{font:italic 400 15px News,serif;margin:8px 0 14px;opacity:.7}
.spark{width:100%;height:48px;overflow:visible}.spark path{fill:none;stroke:var(--bandink);stroke-width:1.3}.spark circle{fill:var(--over)}
.num .q{font:italic 400 15px/1.4 News,serif;margin:14px 0 0;opacity:.8}.num .q a:hover{text-decoration:underline}
/* notices */
.notice{display:grid;grid-template-columns:240px minmax(0,1.1fr) minmax(0,1fr);gap:32px;padding:30px 0 34px;border-bottom:1px solid var(--rule)}
.n-src{display:flex;flex-direction:column;gap:4px;font:500 13px/1.35 Grot,sans-serif}
.n-src .no{font:700 12px Grot,sans-serif;color:var(--over);letter-spacing:.1em}.n-src .who{font-weight:700}.n-src .pv{color:var(--ink3)}
.notice h3{font:italic 350 27px/1.18 News,serif;letter-spacing:-.008em;text-wrap:balance}
.n-ans p{margin:0 0 12px;font-size:17.5px;line-height:1.55}.n-ans strong{font:700 1em Grot,sans-serif;color:var(--over)}
.why{color:var(--ink2)}.why span{display:block;font:700 10.5px Grot,sans-serif;letter-spacing:.14em;text-transform:uppercase;color:var(--ink3);margin-bottom:2px}
/* passages */
.passages{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:0 40px;row-gap:48px}
.passage{display:grid;grid-row:span 2;grid-template-rows:subgrid;row-gap:0;border-top:1px solid var(--ink);padding-top:22px}
.passage blockquote{margin:0 0 24px;font:italic 300 23px/1.32 News,serif;letter-spacing:-.005em;}
.passage blockquote::before{content:"“";display:block;height:.42em;font:300 76px/1 News,serif;color:var(--over)}
.p-meta .who{font:700 12px Grot,sans-serif;letter-spacing:.1em;text-transform:uppercase;margin:0 0 6px}
.passage h3{font:500 20px/1.2 News,serif;margin:0 0 10px}
.hook{font-size:16px;color:var(--ink2);margin:0 0 14px;display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical;overflow:hidden}
.len{font:500 12.5px Grot,sans-serif;color:var(--ink3);margin:0;display:flex;align-items:center;gap:10px}
.rbar{display:inline-block;height:6px;width:calc(var(--m) * 10px);background:repeating-linear-gradient(90deg,var(--over) 0 8px,transparent 8px 10px)}
.foot{max-width:1280px;margin:110px auto 0;padding:22px 32px 60px;border-top:1px solid var(--rule);font:500 13px Grot,sans-serif;color:var(--ink3)}
.foot a{border-bottom:1px solid currentColor}
@media (max-width:1100px){.nums{grid-template-columns:repeat(3,1fr)}.passages{grid-template-columns:1fr 1fr;gap:40px}.cards{grid-template-columns:1fr}}
@media (max-width:760px){
 body{font-size:18px}.bar{grid-template-columns:1fr auto;padding:12px 16px}.bar nav{grid-column:1/-1;grid-row:2;gap:20px;margin-top:12px;overflow-x:auto}
 .chart{min-width:960px}main{padding:0 16px}.under .in{padding:0 16px}
 .sh{grid-template-columns:1fr;gap:6px}.lead{grid-template-columns:1fr;gap:36px}
 .card{grid-template-columns:96px 1fr;gap:18px}.card .inset{width:96px}.card h3{font-size:25px}
 .nums{grid-template-columns:1fr 1fr;gap:32px 20px}.notice{grid-template-columns:1fr;gap:12px}.passages{grid-template-columns:1fr}
}
"""

(out / "index.html").write_text(page())
print("ok")
