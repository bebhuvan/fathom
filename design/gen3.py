"""Round three: one merged direction ("Admiralty") — full-bleed chart masthead, one-ink print, argument depth profiles."""
import math
import re
import sys

import gen2 as g  # data, helpers, contour tracing

e, S, ed, threads, DEPTH, LABEL, ICON = g.e, g.S, g.ed, g.threads, g.DEPTH, g.LABEL, g.ICON
out = g.root / "design/v3"
out.mkdir(parents=True, exist_ok=True)
SRC_DEPTH_WORD = {4: "full PDF", 3: "full article", 1: "preview only"}


# ───────────────────────── hero chart ─────────────────────────
def hero():
    W, H = 1440, 880
    P2P_REGION = {"NBER Working Papers": "economics", "CEPR / VoxEU": "economics", "RBI Speeches": "central-banks", "RBI Press Releases": "central-banks"}
    clusters = []
    for k, s in enumerate(S, 1):
        clusters.append((s["beat"], "sounding", s["headline"], [(DEPTH[x["ui_icon"]], x["ui_icon"], x["source_name"]) for x in s["sources"]], k, s))
    for p in ed["paper_to_pulse"]:
        clusters.append((P2P_REGION.get(p["source_name"], "economics"), "paper", p["source_name"], [(DEPTH[p["ui_icon"]], p["ui_icon"], p["source_name"])], None, p))
    for p in ed["slow_desk"]:
        clusters.append((p.get("beat") or "economics", "essay", p["source_name"], [(DEPTH[p["ui_icon"]], p["ui_icon"], p["source_name"])], None, p))
    SLOTS = [(150, 330), (600, 250), (720, 520), (170, 650), (1010, 700)]
    placed, anchors, regions = [], {}, []
    for c in [c for c in clusters if c[1] == "sounding"]:
        cx, cy = SLOTS[c[4] - 1]
        n = len(c[3])
        pts = []
        for m in range(n):
            a = math.pi * (m + 1) / (n + 1) + math.pi / 2
            r = 38 if n > 1 else 0
            pts.append((cx + r * math.cos(a), cy - r * math.sin(a), *c[3][m]))
        placed.append((c, cx, cy, pts))
        anchors.setdefault(c[0], (cx, cy))
        if c[0] not in [r[0] for r in regions]:
            regions.append((c[0], cx, cy))
    OPEN = [(1230, 470), (470, 800)]
    used = {}
    for c in [c for c in clusters if c[1] != "sounding"]:
        if c[0] in anchors:
            ax, ay = anchors[c[0]]
            k = used.get(c[0], 0)
            used[c[0]] = k + 1
            offs = [(70, 130), (240, 130), (70, 215)] if ax < 300 else [(-90, 115), (-250, 140), (-250, 230), (-110, 215)]
            dx, dy = offs[k % len(offs)]
            cx, cy = ax + dx, ay + dy
        else:
            cx, cy = OPEN.pop(0)
            regions.append((c[0], cx, cy))
            anchors[c[0]] = (cx, cy)
        placed.append((c, cx, cy, [(cx, cy, *c[3][0])]))

    step = 8
    nx, ny = W // step + 1, H // step + 1
    sig2 = 2 * 70 ** 2
    allpts = [p for pl in placed for p in pl[3]]
    field = []
    for j in range(ny):
        row = []
        for i in range(nx):
            if i in (0, nx - 1) or j in (0, ny - 1):
                row.append(-1.0)
                continue
            x, y = i * step, j * step
            f = 0.0
            for px, py, d, icon, _ in allpts:
                f += {4: 1.25, 3: 0.9}.get(d, -0.55) * math.exp(-((x - px) ** 2 + (y - py) ** 2) / sig2)
            row.append(f)
        field.append(row)
    rect = f"M0,0H{W}V{H}H0Z"
    tint, lines = "", ""
    for n, lvl in enumerate([0.05, 0.13, 0.22, 0.33, 0.46, 0.6, 0.76, 0.94, 1.14, 1.36]):
        d = "".join(g.smooth(l) for l in g.marching(field, nx, ny, step, lvl))
        if not d:
            continue
        # shallower water is darker on a chart: tint everything outside each isobath
        if n < 5:
            tint += f'<path class="tint" fill-rule="evenodd" d="{rect}{d}"/>'
        lines += f'<path class="iso{" major" if n in (1, 4, 8) else ""}" d="{d}"/>'

    # cartouche: the masthead lives inside the chart
    cx0, cy0, cw, chh = 1010, 44, 380, 236
    cart = f'''<g class="cart"><rect class="cbg" x="{cx0}" y="{cy0}" width="{cw}" height="{chh}"/><rect class="cr" x="{cx0+6}" y="{cy0+6}" width="{cw-12}" height="{chh-12}"/><rect class="cr thin" x="{cx0+10}" y="{cy0+10}" width="{cw-20}" height="{chh-20}"/>
<text class="c-small" x="{cx0+cw/2}" y="{cy0+48}" text-anchor="middle">CHART OF THE EDITION · No. 2026-11-28</text>
<text class="c-title" x="{cx0+cw/2}" y="{cy0+112}" text-anchor="middle" textLength="{cw-80}" lengthAdjust="spacing">FATHOM</text>
<line class="cr" x1="{cx0+90}" x2="{cx0+cw-90}" y1="{cy0+140}" y2="{cy0+140}"/>
<text class="c-it" x="{cx0+cw/2}" y="{cy0+164}" text-anchor="middle">Saturday, the 28th of November, 2026</text>
<text class="c-it sm" x="{cx0+cw/2}" y="{cy0+192}" text-anchor="middle">Soundings in fathoms of evidence</text>
<text class="c-it sm" x="{cx0+cw/2}" y="{cy0+212}" text-anchor="middle">Five soundings · four notices · four passages</text></g>'''

    grad = ""
    for k, x in enumerate(range(14, W - 14, 48)):
        if k % 2 == 0:
            grad += f'<rect class="gr" x="{x}" y="8" width="48" height="5"/><rect class="gr" x="{x}" y="{H-13}" width="48" height="5"/>'
    for k, y in enumerate(range(14, H - 14, 48)):
        if k % 2 == 0:
            grad += f'<rect class="gr" x="8" y="{y}" width="5" height="48"/><rect class="gr" x="{W-13}" y="{y}" width="5" height="48"/>'
    frame = f'<rect class="nl" x="8" y="8" width="{W-16}" height="{H-16}"/><rect class="nl" x="13" y="13" width="{W-26}" height="{H-26}"/>{grad}'

    labels = "".join(f'<text class="region" x="{rx-6:.0f}" y="{ry-64:.0f}">{e(r.replace("-", " ").upper())}</text>' for r, rx, ry in regions)
    marks, names = "", ""
    for c, cx, cy, pts in placed:
        for px, py, d, icon, name in pts:
            if d <= 1:
                marks += f'<g class="hazard"><circle cx="{px:.1f}" cy="{py:.1f}" r="16"/><path d="M{px-5:.1f},{py:.1f}h10M{px:.1f},{py-5:.1f}v10"/></g><text class="hz" x="{px:.1f}" y="{py+32:.1f}" text-anchor="middle">{"Preview only" if icon == "paywall-lock" else "Abstract only"}</text>'
            else:
                marks += f'<text class="snd" x="{px:.1f}" y="{py+6:.1f}" text-anchor="middle">{d}</text>'
        if c[1] == "sounding":
            k, s = c[4], c[5]
            lines_ = g.wrap(c[2], 25)
            tx = cx + 56
            names += f'<a href="#s{k}" class="anch"><circle class="buoy-ring" cx="{cx:.1f}" cy="{cy:.1f}" r="17"/><circle class="buoy" cx="{cx:.1f}" cy="{cy:.1f}" r="12"/><text class="buoyn" x="{cx:.1f}" y="{cy+4.5:.1f}" text-anchor="middle">{k}</text>'
            names += f'<text class="feat" x="{tx:.1f}" y="{cy-10:.1f}">' + "".join(f'<tspan x="{tx:.1f}" dy="{0 if i == 0 else 25}">{e(l)}</tspan>' for i, l in enumerate(lines_)) + "</text></a>"
            rt = s.get("running_thread")
            if rt:
                y = cy + 64
                names += f'<path class="course" d="M{cx:.1f},{cy+18:.1f} Q{cx+30:.1f},{y:.1f} {cx+120:.1f},{y:.1f} L{W-70},{y:.1f}"/><path class="coursehead" d="M{W-70},{y-6:.1f} l14,6 l-14,6z"/>'
                names += f'<text class="coursel" x="{W-80}" y="{y-10:.1f}" text-anchor="end">To the Plot · {rt["operation"].title()} · Export controls</text>'
        else:
            names += f'<text class="minor" x="{cx:.1f}" y="{cy+26:.1f}" text-anchor="middle">{e(c[2])}</text>'

    sx, sy = 610, H - 96
    scale = f'''<g class="scale"><text class="c-small" x="{sx}" y="{sy}">FATHOMS OF EVIDENCE</text>''' + "".join(
        f'<rect x="{sx+i*80}" y="{sy+12}" width="80" height="5" class="{"gr" if i % 2 == 0 else "gw"}"/><text class="sc-t" x="{sx+i*80}" y="{sy+36}">{lab}</text>'
        for i, lab in enumerate(["1 preview", "3 article", "4 full PDF"])) + \
        f'<text class="sc-n" x="{sx}" y="{sy+58}">Numerals: how deeply Fathom read each source. Dotted rings: claims resting on thin or paywalled evidence.</text></g>'
    return f'''<svg class="chart" viewBox="0 0 {W} {H}" role="img" aria-labelledby="chart-t"><title id="chart-t">Chart of today’s edition. Five soundings, their sources marked by how deeply Fathom read them; shoals mark thin or paywalled evidence.</title>
<rect class="water" width="{W}" height="{H}"/>{tint}{lines}{labels}{marks}{names}{cart}{scale}{frame}</svg>'''


# ───────────────────────── argument profile ─────────────────────────
def sentences(md):
    flat = md.replace("\n\n", " ")
    return [x for x in re.split(r'(?<=[.!?])\s+(?=[A-Z"“‘])', flat) if x.strip()]


def profile(k, s):
    W, H, top = 1000, 150, 22
    src = {x["idx"]: x for x in s["sources"]}
    sents = sentences(s["body_markdown"])
    total = sum(len(x) for x in sents)
    x0, segs = 0.0, []
    for i, t in enumerate(sents):
        cites = sorted({int(n) for n in re.findall(r"\[(\d+)\]", t)})
        d = max((DEPTH[src[n]["ui_icon"]] for n in cites if n in src), default=0.7)
        w = W * len(t) / total
        segs.append((x0, w, d, cites, t))
        x0 += w
    y = lambda d: top + d * 28
    # seabed: shelves joined by smooth slopes
    pts = []
    for (sx, w, d, _, _) in segs:
        pad = min(26, w * 0.22)
        pts += [(sx + pad, y(d)), (sx + w - pad, y(d))]
    p = f"M0,{H} L0,{pts[0][1]:.1f} L{pts[0][0]:.1f},{pts[0][1]:.1f}"
    for a, b in zip(pts, pts[1:]):
        if a[1] == b[1]:
            p += f" L{b[0]:.1f},{b[1]:.1f}"
        else:
            mx = (a[0] + b[0]) / 2
            p += f" C{mx:.1f},{a[1]:.1f} {mx:.1f},{b[1]:.1f} {b[0]:.1f},{b[1]:.1f}"
    p += f" L{W},{pts[-1][1]:.1f} L{W},{H} Z"
    ticks = "".join(f'<line class="pt" x1="{sx:.1f}" x2="{sx:.1f}" y1="{top-8}" y2="{top}"/>' for (sx, *_r) in segs[1:])
    hits, notes = "", ""
    for i, (sx, w, d, cites, t) in enumerate(segs):
        if cites:
            why = "; ".join(f'{e(src[n]["source_name"])}, {SRC_DEPTH_WORD[DEPTH[src[n]["ui_icon"]]]}' for n in cites if n in src)
            lab = f"Rests on {why}"
        else:
            lab = "No citation in this sentence: Fathom’s own connective reasoning"
        num = f'<text class="pd" x="{sx + w/2:.1f}" y="{y(d)-8:.1f}" text-anchor="middle">{d if cites else ""}</text>'
        if any(src[n]["ui_icon"] == "paywall-lock" for n in cites if n in src):
            num += f'<circle class="phz" cx="{sx + w/2:.1f}" cy="{y(d)-12:.1f}" r="9"/>'
        hits += f'{num}<rect class="hit" x="{sx:.1f}" y="0" width="{w:.1f}" height="{H}" tabindex="0" data-i="{i}"><title>{e(lab)}</title></rect>'
        notes += f'<li data-i="{i}" hidden><span class="n-l">{e(lab)}.</span> “{e(g.plain(t))}”</li>'
    return f'''<figure class="prof" id="prof{k}"><svg viewBox="0 0 {W} {H}" role="img" aria-label="Seabed profile of the argument: one shelf per sentence, deeper where the sentence cites a source Fathom read in full.">
<line class="surf" x1="0" x2="{W}" y1="{top}" y2="{top}"/>{ticks}<path class="bed" d="{p}"/><path class="bedline" d="{p}"/>{hits}</svg>
<figcaption><span class="pc-k">Seabed of the argument · {len(segs)} sentences</span><ol class="pc">{notes}<li class="idle">Each shelf is one sentence. Deep where it cites a source Fathom read in full; shallow where it is the writer’s own connective reasoning. Point at a shelf to read it.</li></ol></figcaption></figure>'''


# ───────────────────────── numbers ─────────────────────────
def spark(svg_src, idx):
    paths = re.findall(r'<path d="([^"]+)"', svg_src)
    pts = [tuple(map(float, m)) for m in re.findall(r"([\d.]+),([\d.]+)", paths[idx])]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    W, H = 220, 54
    sx = lambda v: 2 + (v - min(xs)) / ((max(xs) - min(xs)) or 1) * (W - 4)
    sy = lambda v: 4 + (v - min(ys)) / ((max(ys) - min(ys)) or 1) * (H - 8)
    d = "M" + " L".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in pts)
    lx, ly = sx(xs[-1]), sy(ys[-1])
    return f'<svg class="spark" viewBox="0 0 {W} {H}" aria-hidden="true"><path d="{d}"/><circle cx="{lx:.1f}" cy="{ly:.1f}" r="3"/></svg>'


def numbers():
    outp, seen = "", set()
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
        base = sb["baseline"].split("(")[-1].rstrip(")")
        outp += f'''<div class="num"><p class="big">{(f"{float(val):.2f}" if float(val) < 1 else f"{float(val):,.4g}")}</p><p class="unit">{e(unit)}</p>{spark(v["svg"], i)}
<p class="lab"><span class="sc">{e(place)}</span> · {e(what)}, {base}–{year}</p><p class="q"><a href="#">{e(t["question"])}</a></p></div>'''
    return outp


# ───────────────────────── page ─────────────────────────
ROMAN = ["I", "II", "III", "IV", "V"]


def page():
    rows = ""
    for k, s in enumerate(S, 1):
        rt = s.get("running_thread")
        thr = f'<p class="thr"><svg class="ci" viewBox="0 0 40 10" aria-hidden="true"><path d="M0,5 H32"/><path d="M32,1 l7,4 l-7,4z"/></svg> On course for the Plot: <a href="#">{e(rt["question"])}</a></p>' if rt else ""
        srcs = " &nbsp;·&nbsp; ".join(f'{ICON[x["ui_icon"]]} {e(x["source_name"])} <i>{LABEL[x["ui_icon"]]}</i>' for x in s["sources"])
        rows += f'''<article class="sdg" id="s{k}"><p class="numeral" aria-hidden="true">{k}</p><div class="body">
<p class="kick"><span class="sc">Sounding {ROMAN[k-1]}</span> · {e(s["beat"].replace("-", " "))}</p>
<h2><a href="#">{e(s["headline"])}</a></h2><p class="dek">{e(g.first_sentence(s["body_markdown"]))}</p>
{profile(k, s)}<p class="srcs">{srcs}</p>{thr}</div></article>'''
    notices = ""
    for i, p in enumerate(ed["paper_to_pulse"], 1):
        notices += f'''<article class="notice"><p class="kick"><span class="sc">Notice {i}</span> · {e(p["source_name"])} · {ICON[p["ui_icon"]]} <i>{LABEL[p["ui_icon"]]}</i></p>
<h3><a href="{e(p["url"])}">{e(p["question"])}</a></h3><p>{e(p["finding"])}</p></article>'''
    passages = ""
    for p in ed["slow_desk"]:
        passages += f'''<article class="passage"><p class="kick"><span class="sc">{e(p["source_name"])}</span> · {p["read_minutes"]} minute passage</p>
<h3><a href="{e(p["url"])}">{e(p["title"])}</a></h3><p>{e(p["hook"])}</p></article>'''
    fonts = (g.ff("Disp", "NotoSerifDisplay-Thin.ttf", weight=100) + g.ff("Disp", "NotoSerifDisplay-Light.ttf", weight=300)
             + g.ff("Disp", "NotoSerifDisplay-LightItalic.ttf", weight=300, style="italic") + g.ff("Disp", "NotoSerifDisplay-Regular.ttf", weight=400)
             + g.ff("Disp", "NotoSerifDisplay-Italic.ttf", weight=400, style="italic")
             + g.ff("Text", "source-serif-4-400-normal-latin.woff2") + g.ff("Text", "source-serif-4-400-italic-latin.woff2", style="italic")
             + g.ff("Text", "source-serif-4-500-normal-latin.woff2", weight="500 700"))
    css = """
:root{--paper:#F4F6FA;--ink:#17307A;--soft:#5068A6;--faint:#B3C0DE;--hair:#D6DEEE;--over:#C21F5B;--bedfill:#17307A}
[data-theme=dark]{--paper:#0C2461;--ink:#EDF2FC;--soft:#A8BBE6;--faint:#41599A;--hair:#22397A;--over:#FF8DB8;--bedfill:#EDF2FC}
body{background:var(--paper);color:var(--ink);font:18px/1.6 Text,Georgia,serif;-webkit-font-smoothing:antialiased;font-variant-numeric:oldstyle-nums}
::selection{background:var(--over);color:#fff}
a{text-decoration-color:var(--faint);text-underline-offset:.18em}a:hover{text-decoration-color:var(--over)}
.sc{letter-spacing:.16em;text-transform:uppercase;font-size:.78em}
/* chart */
.chartscroll{overflow-x:auto;-webkit-overflow-scrolling:touch}
.chart{width:100%;min-width:0;height:auto}
.water{fill:var(--paper)}
.tint{fill:var(--ink);opacity:.045}
.iso{fill:none;stroke:var(--ink);stroke-width:.55;opacity:.38}.iso.major{stroke-width:.9;opacity:.55}
.nl{fill:none;stroke:var(--ink);stroke-width:1}.gr{fill:var(--ink)}.gw{fill:var(--paper);stroke:var(--ink);stroke-width:.6}
.region{font:400 15px Disp,serif;fill:var(--soft);letter-spacing:.5em;word-spacing:.5em}
.snd{font:italic 300 19px Disp,serif;fill:var(--ink)}
.hazard circle{fill:none;stroke:var(--ink);stroke-width:1;stroke-dasharray:1.2 3.2}.hazard path{stroke:var(--ink);stroke-width:1.1}
.hz{font:italic 300 13px Disp,serif;fill:var(--ink)}
.buoy{fill:var(--over)}.buoy-ring{fill:none;stroke:var(--over);stroke-width:.8}
.buoyn{font:400 14px Disp,serif;fill:var(--paper)}
.feat{font:italic 300 23px Disp,serif;fill:var(--ink)}
.anch:hover .feat,.anch:focus .feat{fill:var(--over)}.anch{outline:none}
.minor{font:italic 300 14px Disp,serif;fill:var(--soft)}
.course{fill:none;stroke:var(--over);stroke-width:1.3;stroke-dasharray:10 6}.coursehead{fill:var(--over)}
.coursel{font:italic 400 15px Disp,serif;fill:var(--over);letter-spacing:.02em}
.cbg{fill:var(--paper)}.cr{fill:none;stroke:var(--ink);stroke-width:1.2}.cr.thin{stroke-width:.5}
.c-title{font:100 70px Disp,serif;fill:var(--ink)}
.c-small{font:400 11.5px Disp,serif;fill:var(--ink);letter-spacing:.3em}
.c-it{font:italic 300 17px Disp,serif;fill:var(--ink)}.c-it.sm{font-size:14px;fill:var(--soft)}
.sc-t{font:italic 300 13px Disp,serif;fill:var(--soft)}.sc-n{font:italic 300 13px Disp,serif;fill:var(--soft)}
/* sections */
.wrap{max-width:1240px;margin:auto;padding:0 28px}
.sh{display:grid;grid-template-columns:1fr auto 1fr;gap:28px;align-items:center;margin:110px 0 18px}
.sh::before,.sh::after{content:"";border-top:1px solid var(--ink);border-bottom:1px solid var(--ink);height:3px}
.sh h2{font:400 15px Disp,serif;letter-spacing:.5em;margin:0;text-transform:uppercase;text-align:center}
.sh-sub{text-align:center;font:italic 300 19px Disp,serif;color:var(--soft);margin:0 0 30px}
.sdg{display:grid;grid-template-columns:210px minmax(0,1fr);gap:0 36px;padding:44px 0 56px;border-bottom:1px solid var(--hair)}
.numeral{font:100 250px/.74 Disp,serif;margin:0;letter-spacing:-.04em;color:var(--ink)}
.kick{font:italic 300 16px Disp,serif;color:var(--soft);margin:0 0 10px}.kick .sc{font-style:normal;color:var(--ink)}
.sdg h2{font:italic 300 clamp(34px,3.6vw,52px)/1.06 Disp,serif;margin:0 0 18px;max-width:20em;letter-spacing:-.005em}
.sdg h2 a,.notice h3 a,.passage h3 a{text-decoration:none}.sdg h2 a:hover,.notice h3 a:hover,.passage h3 a:hover{color:var(--over)}
.dek{max-width:38em;margin:0 0 26px;font-size:19.5px}
.prof{margin:0 0 18px}
.prof svg{width:100%;height:auto;overflow:visible}
.surf{stroke:var(--ink);stroke-width:1}.pt{stroke:var(--ink);stroke-width:1}
.bed{fill:url(#hatch)}.bedline{fill:none;stroke:var(--ink);stroke-width:1.4}
.pd{font:italic 300 15px Disp,serif;fill:var(--ink)}.phz{fill:none;stroke:var(--ink);stroke-dasharray:1 3}
.hit{fill:transparent;cursor:crosshair;outline:none}.hit:hover,.hit:focus{fill:var(--over);opacity:.09}
figcaption{display:grid;grid-template-columns:200px 1fr;gap:20px;margin-top:10px;font-size:15.5px;line-height:1.5}
.pc-k{font:italic 300 14px Disp,serif;color:var(--soft)}
.pc{list-style:none;margin:0;padding:0;min-height:4.5em;color:var(--soft)}.pc li:not(.idle){color:var(--ink)}
.n-l{font-style:italic;color:var(--over)}
.srcs{font-size:14.5px;color:var(--soft);margin:12px 0 0}.srcs i{font-family:Disp,serif;font-weight:300}
.thr{font:italic 300 17px Disp,serif;color:var(--over);margin:14px 0 0}.thr a{color:var(--over)}
.ci{width:40px;height:10px;display:inline-block;vertical-align:middle;margin-right:6px}.ci path{stroke:var(--over);fill:var(--over);stroke-dasharray:5 3}.ci path+path{stroke-dasharray:none}
/* numbers: the one full-bleed print in reverse */
.under{background:var(--ink);color:var(--paper);margin-top:110px;padding:20px 0 70px}
.under .sh::before,.under .sh::after{border-color:var(--paper)}
.under .sh-sub{color:var(--paper);opacity:.75}
.nums{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:40px 36px}@media (max-width:1100px){.nums{grid-template-columns:repeat(auto-fit,minmax(200px,1fr))}}
.num .big{font:100 clamp(56px,5.4vw,80px)/.9 Disp,serif;margin:0;letter-spacing:-.03em;font-variant-numeric:lining-nums}
.num .unit{font:italic 300 15px Disp,serif;margin:6px 0 10px;opacity:.85}
.spark{width:100%;height:54px}.spark path{fill:none;stroke:var(--paper);stroke-width:1.3}.spark circle{fill:var(--over)}
.num .lab{font-size:15px;margin:8px 0 6px}.num .q{font:italic 300 15px/1.4 Disp,serif;margin:0;opacity:.8}.num a{color:inherit;text-decoration-color:currentColor}
/* notices & passages */
.two{display:grid;grid-template-columns:1fr 1fr;gap:0 64px}
.notice,.passage{padding:26px 0 30px;border-top:1px solid var(--hair)}
.notice h3,.passage h3{font:italic 300 28px/1.15 Disp,serif;margin:0 0 10px}
.notice p:last-child,.passage p:last-child{margin:0;font-size:17px}
.foot{text-align:center;font:italic 300 15px Disp,serif;color:var(--soft);padding:90px 0 70px}
@media (max-width:860px){
 .chart{min-width:980px}.chartscroll::after{content:"Drag to explore the chart →";display:block;font:italic 300 14px Disp,serif;color:var(--soft);padding:8px 16px}
 .wrap{padding:0 16px}.sdg{grid-template-columns:1fr}.numeral{font-size:140px;margin-bottom:10px}
 figcaption{grid-template-columns:1fr;gap:4px}.two{grid-template-columns:1fr}.sh{gap:12px}.sh h2{letter-spacing:.3em}
}
"""
    defs = '<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs><pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="6" height="6" fill="var(--paper)"/><line x1="0" y1="0" x2="0" y2="6" stroke="var(--bedfill)" stroke-width="1.6"/></pattern></defs></svg>'
    script = """<script>
document.querySelectorAll('.prof').forEach(f=>{const lis=f.querySelectorAll('.pc li[data-i]'),idle=f.querySelector('.idle');
 const show=i=>{lis.forEach(l=>l.hidden=l.dataset.i!==i);idle.hidden=i!==null};
 f.querySelectorAll('.hit').forEach(r=>{['mouseenter','focus'].forEach(t=>r.addEventListener(t,()=>show(r.dataset.i)))});
 f.addEventListener('mouseleave',()=>{if(!f.contains(document.activeElement))show(null)});f.addEventListener('focusout',e=>{if(!f.contains(e.relatedTarget))show(null)})});
</script>"""
    body = f'''{defs}<header class="chartscroll">{hero()}</header>
<main class="wrap"><div class="sh"><h2>Soundings</h2></div><p class="sh-sub">Five readings taken this morning, deepest evidence first named</p>{rows}</main>
<section class="under"><div class="wrap"><div class="sh"><h2>Under the stories</h2></div><p class="sh-sub">The slow numbers the running threads are arguing about</p><div class="nums">{numbers()}</div></div></section>
<div class="wrap"><div class="two"><section><div class="sh"><h2>Notices</h2></div><p class="sh-sub">Papers that moved and nobody mentioned</p>{notices}</section>
<section><div class="sh"><h2>Passages</h2></div><p class="sh-sub">Long reads worth the voyage</p>{passages}</section></div>
<p class="foot">Printed in one ink from data/site_cache · every quotation verified against its source</p></div>{script}'''
    return g.shell("admiralty", "Admiralty", fonts, css, body)


g.NAV[:] = [("admiralty", "Admiralty (round 3)"), ("../v2/chart", "Round 2: Chart Room"), ("../v2/cyanotype", "Round 2: Cyanotype")]
(out / "index.html").write_text(page().replace('href="admiralty.html"', 'href="index.html"'))
print("ok")
