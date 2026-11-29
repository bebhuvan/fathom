"""Round-two homepage mockups: four directions, each with a visual system drawn from real site_cache data."""
import datetime as dt
import hashlib
import html
import json
import math
import re
import sys
import textwrap
from pathlib import Path

root = Path(sys.argv[1])
out = root / "design/v2"
ed = json.loads((root / "data/site_cache/latest_edition.json").read_text())
threads = json.loads((root / "data/site_cache/threads.json").read_text())["threads"]
TODAY = dt.date(2026, 11, 28)
e = html.escape
S = ed["soundings"]
DEPTH = {"pdf-verified": 4, "open-article": 3, "abstract-only": 1, "paywall-lock": 1}
LABEL = {"pdf-verified": "full PDF read", "open-article": "full article read", "abstract-only": "abstract only", "paywall-lock": "subscriber preview"}


def h01(s, salt=""):
    return int(hashlib.sha1((salt + s).encode()).hexdigest()[:8], 16) / 0xFFFFFFFF


def plain(md):
    return re.sub(r"\s*\[\d+\]", "", md)


def first_sentence(md):
    t = plain(md.split("\n\n")[0])
    m = re.match(r"(.{60,}?[.!?])\s", t)
    return m.group(1) if m else t[:220]


def wrap(text, width):
    return textwrap.wrap(text, width)


def svg_lines(lines, x, y, lh, cls):
    return f'<text class="{cls}" x="{x}" y="{y}">' + "".join(
        f'<tspan x="{x}" dy="{0 if i == 0 else lh}">{e(l)}</tspan>' for i, l in enumerate(lines)) + "</text>"


ICON = {
    "pdf-verified": '<svg class="mk" viewBox="0 0 14 16" aria-hidden="true"><path d="M2 1h7l3 3v11H2z M9 1v3h3"/><path d="M4.5 10l2 2 3.5-4"/></svg>',
    "open-article": '<svg class="mk" viewBox="0 0 14 16" aria-hidden="true"><path d="M2 1h10v14H2z"/><path d="M4.5 5h5M4.5 8h5M4.5 11h3"/></svg>',
    "abstract-only": '<svg class="mk" viewBox="0 0 14 16" aria-hidden="true"><path d="M2 1h10v14H2z"/><path d="M4.5 5h5"/><path d="M4.5 8.5h5M4.5 11.5h5" stroke-dasharray="1 1.6"/></svg>',
    "paywall-lock": '<svg class="mk" viewBox="0 0 14 16" aria-hidden="true"><path d="M2.5 7.5h9v7h-9z"/><path d="M4.5 7.5V5a2.5 2.5 0 0 1 5 0v2.5"/></svg>',
}


def marks(s):
    return " ".join(f'<span class="pv" title="{e(x["source_name"])}: {LABEL[x["ui_icon"]]}">{ICON[x["ui_icon"]]}</span>' for x in s["sources"])


NAV = [("chart", "1 · Chart Room"), ("strings", "2 · Strings"), ("poster", "3 · Poster"), ("cyanotype", "4 · Cyanotype")]


def shell(slug, title, fonts, css, body):
    nav = "".join(f'<a href="{s}.html"{" aria-current=page" if s == slug else ""}>{e(t)}</a>' for s, t in NAV)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Fathom — {e(title)}</title>
<script>try{{if(localStorage.getItem('fathom-theme')==='dark')document.documentElement.dataset.theme='dark'}}catch(_){{}}</script>
<style>{fonts}
*{{box-sizing:border-box}}html,body{{margin:0}}img,svg{{display:block}}a{{color:inherit}}
.mocknav{{display:flex;gap:18px;align-items:center;padding:8px 16px;font:12px/1.2 system-ui,sans-serif;background:#000;color:#999;overflow-x:auto;white-space:nowrap}}
.mocknav a{{text-decoration:none;color:#999}}.mocknav a[aria-current]{{color:#fff}}.mocknav button{{margin-left:auto;font:inherit;background:none;border:1px solid #555;color:#ddd;padding:3px 10px;cursor:pointer}}
.mk{{width:.8em;height:.92em;display:inline-block;vertical-align:-.08em;fill:none;stroke:currentColor;stroke-width:1.2;stroke-linecap:round;stroke-linejoin:round}}
{css}</style></head><body>
<nav class="mocknav" aria-label="Mockups">{nav}<button id="theme" type="button">Light / dark</button></nav>
{body}
<script>document.getElementById('theme').onclick=()=>{{const r=document.documentElement,d=r.dataset.theme!=='dark';r.dataset.theme=d?'dark':'light';try{{localStorage.setItem('fathom-theme',d?'dark':'light')}}catch(_){{}}}}</script>
</body></html>"""


def ff(name, file, **kw):
    extra = "".join(f"font-{k}:{v};" for k, v in kw.items())
    return f'@font-face{{font-family:"{name}";src:url(fonts/{file});{extra}font-display:swap}}'


# ─────────────────────────────── 1 · CHART ROOM ───────────────────────────────
def marching(field, nx, ny, step, level):
    """Closed iso-lines of `level` as lists of points (field border is forced below level)."""
    def v(i, j):
        return field[j][i]
    segs = []
    def pt(edge):
        kind, i, j = edge
        if kind == "h":
            a, b = v(i, j), v(i + 1, j)
            t = (level - a) / (b - a)
            return ((i + t) * step, j * step)
        a, b = v(i, j), v(i, j + 1)
        t = (level - a) / (b - a)
        return (i * step, (j + t) * step)
    for j in range(ny - 1):
        for i in range(nx - 1):
            c = (v(i, j) > level) * 8 + (v(i + 1, j) > level) * 4 + (v(i + 1, j + 1) > level) * 2 + (v(i, j + 1) > level)
            T, R, B, L = ("h", i, j), ("v", i + 1, j), ("h", i, j + 1), ("v", i, j)
            table = {1: [(L, B)], 2: [(B, R)], 3: [(L, R)], 4: [(T, R)], 5: [(T, L), (B, R)], 6: [(T, B)], 7: [(T, L)],
                     8: [(T, L)], 9: [(T, B)], 10: [(T, R), (L, B)], 11: [(T, R)], 12: [(L, R)], 13: [(B, R)], 14: [(L, B)]}
            segs += table.get(c, [])
    adj = {}
    for a, b in segs:
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    loops, seen = [], set()
    for start in adj:
        if start in seen:
            continue
        loop, prev, cur = [start], None, start
        seen.add(start)
        while True:
            nxt = [n for n in adj[cur] if n != prev and n not in seen]
            if not nxt:
                break
            prev, cur = cur, nxt[0]
            seen.add(cur)
            loop.append(cur)
        if len(loop) > 3:
            loops.append([pt(ed_) for ed_ in loop])
    return loops


def smooth(pts):
    """Closed Catmull-Rom spline through every second point, as an SVG path."""
    p = pts[::2] if len(pts) > 12 else pts
    n = len(p)
    d = f"M{p[0][0]:.1f},{p[0][1]:.1f}"
    for k in range(n):
        p0, p1, p2, p3 = p[k - 1], p[k], p[(k + 1) % n], p[(k + 2) % n]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d += f"C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}"
    return d + "Z"


def chart_room():
    W, H = 1200, 640
    P2P_REGION = {"NBER Working Papers": "economics", "CEPR / VoxEU": "economics", "RBI Speeches": "central-banks", "RBI Press Releases": "central-banks"}
    clusters = []  # (region, kind, label, points[(depth, icon, name)], ref)
    for k, s in enumerate(S, 1):
        clusters.append((s["beat"], "sounding", s["headline"], [(DEPTH[x["ui_icon"]], x["ui_icon"], x["source_name"]) for x in s["sources"]], k, s))
    for p in ed["paper_to_pulse"]:
        clusters.append((P2P_REGION.get(p["source_name"], "economics"), "paper", p["source_name"], [(DEPTH[p["ui_icon"]], p["ui_icon"], p["source_name"])], None, p))
    for p in ed["slow_desk"]:
        clusters.append((p.get("beat") or "economics", "essay", p["source_name"], [(DEPTH[p["ui_icon"]], p["ui_icon"], p["source_name"])], None, p))
    # Soundings sit at fixed anchorages with room for their names; minor items moor near the Sounding of the same beat.
    SLOTS = [(110, 175), (560, 150), (610, 345), (130, 440), (800, 520)]
    placed, anchors, regions = [], {}, []
    for c in [c for c in clusters if c[1] == "sounding"]:
        cx, cy = SLOTS[c[4] - 1]
        n = len(c[3])
        pts = [(cx - 34 * math.cos(math.pi * (m + 1) / (n + 1) - math.pi / 2) * (1 if n > 1 else 0), cy + 34 * math.sin(math.pi * (m + 1) / (n + 1) - math.pi / 2) * (1 if n > 1 else 0), *c[3][m]) for m in range(n)]
        placed.append((c, cx, cy, pts))
        anchors.setdefault(c[0], (cx, cy))
        if c[0] not in [r[0] for r in regions]:
            regions.append((c[0], cx, cy))
    OPEN = [(980, 300), (1010, 110), (420, 580), (330, 300), (900, 610)]
    used = {}
    for c in [c for c in clusters if c[1] != "sounding"]:
        if c[0] in anchors:
            ax, ay = anchors[c[0]]
            k = used.get(c[0], 0)
            used[c[0]] = k + 1
            offs = [(60, 110), (200, 110), (60, 195)] if ax < 300 else [(-80, 95), (-210, 120), (-210, 195), (-90, 180)]
            dx, dy = offs[k % len(offs)]
            cx, cy = ax + dx, ay + dy
        else:
            cx, cy = OPEN.pop(0)
            regions.append((c[0], cx, cy))
            anchors[c[0]] = (cx, cy)
        cx, cy = min(max(cx, 60), W - 220), min(max(cy, 90), H - 80)
        placed.append((c, cx, cy, [(cx, cy, *c[3][0])]))
    step = 8
    nx, ny = W // step + 1, H // step + 1
    sig2 = 2 * 62 ** 2
    allpts = [p for pl in placed for p in pl[3]]
    field = []
    for j in range(ny):
        row = []
        for i in range(nx):
            x, y = i * step, j * step
            if i in (0, nx - 1) or j in (0, ny - 1):
                row.append(-1.0)
                continue
            f = 0.0
            for px, py, d, icon, _ in allpts:
                w = {4: 1.15, 3: 0.85}.get(d, -0.5)
                f += w * math.exp(-((x - px) ** 2 + (y - py) ** 2) / sig2)
            row.append(f)
        field.append(row)
    fills = ""
    for lvl, cls in ((0.16, "w1"), (0.42, "w2"), (0.8, "w3")):
        loops = marching(field, nx, ny, step, lvl)
        d = "".join(smooth(l) for l in loops)
        fills += f'<path class="{cls}" fill-rule="evenodd" d="{d}"/><path class="ct" d="{d}"/>'
    # neat-line border with alternating graduation, as on a printed chart
    grad = ""
    for k, x in enumerate(range(12, W - 12, 40)):
        if k % 2 == 0:
            grad += f'<rect class="gr" x="{x}" y="6" width="40" height="6"/><rect class="gr" x="{x}" y="{H-12}" width="40" height="6"/>'
    for k, y in enumerate(range(12, H - 12, 40)):
        if k % 2 == 0:
            grad += f'<rect class="gr" x="6" y="{y}" width="6" height="40"/><rect class="gr" x="{W-12}" y="{y}" width="6" height="40"/>'
    frame = f'<rect class="nl" x="6" y="6" width="{W-12}" height="{H-12}"/><rect class="nl" x="12" y="12" width="{W-24}" height="{H-24}"/>{grad}'
    labels = ""
    for r, rx, ry in regions:
        labels += f'<text class="region" x="{rx-8:.0f}" y="{ry-52:.0f}">{e(r.replace("-", " ").upper())}</text>'
    marks_svg, names = "", ""
    for c, cx, cy, pts in placed:
        for px, py, d, icon, name in pts:
            if d <= 1:
                marks_svg += f'<g class="hazard"><circle cx="{px:.1f}" cy="{py:.1f}" r="15"/><path d="M{px-5:.1f},{py:.1f}h10M{px:.1f},{py-5:.1f}v10"/></g><text class="hz" x="{px:.1f}" y="{py+30:.1f}" text-anchor="middle">{"PREVIEW ONLY" if icon == "paywall-lock" else "ABSTRACT ONLY"}</text>'
            else:
                marks_svg += f'<text class="snd" x="{px:.1f}" y="{py+5:.1f}" text-anchor="middle">{d}</text>'
        if c[1] == "sounding":
            k = c[4]
            lines = wrap(c[2], 24)
            tx = cx + 52 if cx < W - 300 else cx - 52
            anchor = "start" if tx > cx else "end"
            names += f'<a href="#s{k}"><circle class="buoy" cx="{cx:.1f}" cy="{cy:.1f}" r="11"/><text class="buoyn" x="{cx:.1f}" y="{cy+4:.1f}" text-anchor="middle">{k}</text>'
            names += f'<text class="feat" text-anchor="{anchor}" x="{tx:.1f}" y="{cy-8:.1f}">' + "".join(f'<tspan x="{tx:.1f}" dy="{0 if i == 0 else 21}">{e(l)}</tspan>' for i, l in enumerate(lines)) + "</text></a>"
            rt = c[5].get("running_thread")
            if rt:
                names += f'<path class="course" d="M{cx+12:.1f},{cy+46:.1f} L{W-60},{cy+46:.1f}"/><path class="coursehead" d="M{W-60},{cy+40:.1f} l12,6 l-12,6z"/>'
                names += f'<text class="coursel" x="{W-70}" y="{cy+38:.1f}" text-anchor="end">COURSE TO THREAD · {e(rt["operation"])} · EXPORT CONTROLS</text>'
        else:
            names += f'<text class="minor" x="{cx:.1f}" y="{cy+24:.1f}" text-anchor="middle">{e(c[2].upper())}</text>'
    scale = f'<g class="scale"><text x="{W-300}" y="{H-58}">FATHOMS OF EVIDENCE</text>' + "".join(
        f'<rect x="{W-300+i*70}" y="{H-48}" width="70" height="6" class="{"gr" if i%2==0 else "gw"}"/><text x="{W-300+i*70}" y="{H-28}">{lab}</text>'
        for i, lab in enumerate(["1 · thin", "3 · article", "4 · PDF", ""])) + "</g>"
    svg = f'<svg class="chart" viewBox="0 0 {W} {H}" role="img" aria-label="Chart of today\'s edition: each number is a source, giving how deeply Fathom read it; shaded shoals mark thin or paywalled evidence."><rect class="w0" width="{W}" height="{H}"/>{fills}{labels}{marks_svg}{names}{scale}{frame}</svg>'

    rows = ""
    for k, s in enumerate(S, 1):
        rt = s.get("running_thread")
        thr = f'<p class="thr">Course → <a href="#">{e(rt["question"])}</a></p>' if rt else ""
        rows += f'''<article id="s{k}" class="snd-row"><span class="buoy-h">{k}</span><div>
<p class="beat">{e(s["beat"].replace("-", " ").upper())} · {marks(s)}</p>
<h2><a href="#">{e(s["headline"])}</a></h2><p class="dek">{e(first_sentence(s["body_markdown"]))}</p>{thr}</div></article>'''
    fonts = ff("Narrow", "NimbusSansNarrow-Regular.otf") + ff("Narrow", "NimbusSansNarrow-Bold.otf", weight=700) + \
        ff("Disp", "NotoSerifDisplay-Italic.ttf", style="italic") + ff("Disp", "NotoSerifDisplay-Light.ttf", weight=300) + \
        ff("Body", "NotoSerif-Regular.ttf") + ff("Body", "NotoSerif-Italic.ttf", style="italic")
    css = """
:root{--paper:#FBFDFE;--ink:#0B1420;--ink-muted:#4A5A6A;--ink-faint:#8796A5;--rule:#B9CCD8;--accent:#B5126E;
 --w0:#9CCBE0;--w1:#C6E2EE;--w2:#E6F3F8;--w3:#FFFFFF;--ct:#5E93AE}
[data-theme=dark]{--paper:#070C14;--ink:#D5DEE8;--ink-muted:#8EA0B3;--ink-faint:#5C6E80;--rule:#1F3045;--accent:#F06BB5;
 --w0:#0E2236;--w1:#0B1A2B;--w2:#091522;--w3:#070C14;--ct:#2C5878}
body{background:var(--paper);color:var(--ink);font:17px/1.55 Body,Georgia,serif}
.top{display:flex;justify-content:space-between;align-items:end;gap:24px;flex-wrap:wrap;padding:28px 24px 18px;max-width:1260px;margin:auto;font-family:Narrow,sans-serif}
.top h1{font:700 64px/0.9 Narrow,sans-serif;letter-spacing:.32em;margin:0;text-transform:uppercase}
.top p{margin:0;font-size:14px;letter-spacing:.14em;text-transform:uppercase;color:var(--ink-muted);text-align:right}
.top p b{color:var(--accent);font-weight:700}
.chartwrap{max-width:1260px;margin:auto;padding:0 12px}
.chart{width:100%;height:auto}
.w0{fill:var(--w0)}.w1{fill:var(--w1)}.w2{fill:var(--w2)}.w3{fill:var(--w3)}
.ct{fill:none;stroke:var(--ct);stroke-width:.8}
.nl{fill:none;stroke:var(--ink);stroke-width:1}.gr{fill:var(--ink)}.gw{fill:var(--paper);stroke:var(--ink);stroke-width:.6}
.region{font:15px Narrow,sans-serif;fill:var(--ink-muted);letter-spacing:.42em;word-spacing:.6em;font-style:italic}
.snd{font:italic 15px Disp,serif;fill:var(--ink)}
.hazard circle{fill:none;stroke:var(--ink);stroke-width:1;stroke-dasharray:1.5 3}.hazard path{stroke:var(--ink);stroke-width:1.2}
.hz{font:10px Narrow,sans-serif;letter-spacing:.12em;fill:var(--ink)}
.buoy{fill:var(--accent)}.buoyn{font:700 13px Narrow,sans-serif;fill:#fff}
.feat{font:italic 19px Disp,serif;fill:var(--ink)}
a:hover .feat,a:focus .feat{fill:var(--accent)}
.minor{font:10.5px Narrow,sans-serif;letter-spacing:.1em;fill:var(--ink-muted)}
.course{stroke:var(--accent);stroke-width:1.4;stroke-dasharray:9 5;fill:none}.coursehead{fill:var(--accent)}
.coursel{font:700 11px Narrow,sans-serif;letter-spacing:.14em;fill:var(--accent)}
.scale text{font:11px Narrow,sans-serif;letter-spacing:.1em;fill:var(--ink-muted)}
.legend{max-width:1260px;margin:10px auto 0;padding:0 24px;font:14px/1.45 Narrow,sans-serif;color:var(--ink-muted);letter-spacing:.02em}
.list{max-width:1260px;margin:56px auto 100px;padding:0 24px;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,520px),1fr));gap:0 64px}
.snd-row{display:grid;grid-template-columns:44px 1fr;border-top:1.5px solid var(--ink);padding:18px 0 30px}
.buoy-h{width:28px;height:28px;border-radius:50%;background:var(--accent);color:#fff;font:700 15px/28px Narrow,sans-serif;text-align:center}
.beat{font:12px Narrow,sans-serif;letter-spacing:.16em;color:var(--ink-muted);margin:2px 0 6px}
h2{font:italic 31px/1.12 Disp,serif;margin:0 0 10px}h2 a{text-decoration:none}h2 a:hover{color:var(--accent)}
.dek{margin:0;color:var(--ink-muted)}
.thr{font:700 13px/1.4 Narrow,sans-serif;letter-spacing:.06em;color:var(--accent);margin:12px 0 0}.thr a{font-weight:400}
@media (max-width:700px){.top h1{font-size:40px}.top p{text-align:left}.feat{font-size:24px}.region{font-size:20px}}
"""
    body = f'''<header class="top"><h1>Fathom</h1><p>Chart of the edition · No. 2026-11-28<br><b>5 soundings</b> · 4 papers · 4 long reads</p></header>
<div class="chartwrap">{svg}</div>
<p class="legend">How to read it: every number is a source Fathom read, given in “fathoms of evidence” (4 = full PDF, 3 = full article). White water is where several deeply-read sources agree; blue shoals and dotted hazards mark claims resting on abstracts or paywalled previews. Regions are beats. Magenta buoys are today’s Soundings; the dashed course leads into a running Thread.</p>
<section class="list">{rows}</section>'''
    return shell("chart", "Chart Room", fonts, css, body)


# ─────────────────────────────── 2 · STRINGS ───────────────────────────────
def doc_label(url):
    host = re.sub(r"^www\.", "", url.split("/")[2])
    tail = url.rstrip("/").split("/")[-1]
    tail = re.sub(r"\.(pdf|html?)$", "", tail)
    if host == "arxiv.org":
        return host, f"arXiv {tail}"
    words = tail.replace("-", " ").replace("_", " ").strip()
    words = re.sub(r"\bai\b", "AI", words)
    words = re.sub(r"\bllms\b", "LLMs", words)
    return host, (words[:1].upper() + words[1:])[:46]


def strings():
    conv = ed["outbound_convergence"]
    docs = []
    pairs = {}
    for c in conv:
        host, lab = doc_label(c["external_url"])
        docs.append((c["external_url"], host, lab, c["distinct_source_count"]))
        for w in c["cited_by"]:
            pairs[(w["source_name"], c["external_url"])] = pairs.get((w["source_name"], c["external_url"]), 0) + 1
    writers = {}
    for (w, u), n in pairs.items():
        writers[w] = writers.get(w, 0) + 1
    wl = sorted(writers, key=lambda w: (-writers[w], w))
    W, H = 1200, max(len(wl), len(docs)) * 50 + 60
    wy = {w: 40 + (H - 80) * (i + 0.5) / len(wl) for i, w in enumerate(wl)}
    dy = {d[0]: 40 + (H - 80) * (i + 0.5) / len(docs) for i, d in enumerate(docs)}
    hot = {d[0] for d in docs if d[3] >= 3}
    paths = ""
    for (w, u), n in sorted(pairs.items(), key=lambda kv: kv[0][1] in hot):
        x1, y1, x2, y2 = 300, wy[w], 760, dy[u]
        paths += f'<path class="str{" hot" if u in hot else ""}" data-w="{e(w)}" data-u="{e(u)}" stroke-width="{0.9 + 0.9*n:.1f}" d="M{x1},{y1:.1f} C{x1+230},{y1:.1f} {x2-230},{y2:.1f} {x2},{y2:.1f}"/>'
    wlab = "".join(f'<g class="wn" data-w="{e(w)}" tabindex="0"><circle cx="300" cy="{wy[w]:.1f}" r="3.5"/><text x="284" y="{wy[w]+5:.1f}" text-anchor="end">{e(w)}</text></g>' for w in wl)
    dlab = "".join(f'<g class="dn{" hot" if d[0] in hot else ""}" data-u="{e(d[0])}"><circle cx="760" cy="{dy[d[0]]:.1f}" r="{3 + 2*d[3]}"/><a href="{e(d[0])}"><text x="{782 + 2*d[3]}" y="{dy[d[0]]-1:.1f}" class="dt">{e(d[2])}</text><text x="{782 + 2*d[3]}" y="{dy[d[0]]+18:.1f}" class="dh">{e(d[1])} · {d[3]} independent writers</text></a></g>' for d in docs)
    svg = f'<svg class="strings" viewBox="0 0 {W} {H}" role="img" aria-label="Which outside documents several independent writers cited this week">{paths}{wlab}{dlab}</svg>'
    lead, rest = S[0], S[1:]
    def item(k, s, big=False):
        rt = s.get("running_thread")
        t = f'<p class="thr">Part of a running thread → <a href="#">{e(rt["question"])}</a></p>' if rt else ""
        return f'<article class="{"lead" if big else "it"}"><p class="no">{k:02d} <span>{e(s["beat"].replace("-", " "))}</span> {marks(s)}</p><h2><a href="#">{e(s["headline"])}</a></h2><p class="dek">{e(first_sentence(s["body_markdown"]))}</p>{t}</article>'
    fonts = ff("Fr", "fraunces-normal-latin.woff2", weight="100 900") + ff("Fr", "fraunces-italic-latin.woff2", style="italic", weight="100 900") + \
        ff("SS", "source-serif-4-400-normal-latin.woff2") + ff("SS", "source-serif-4-400-italic-latin.woff2", style="italic") + ff("SS", "source-serif-4-500-normal-latin.woff2", weight="500 700")
    css = """
:root{--paper:#FFFFFF;--ink:#0D0D0D;--ink-muted:#5B5B5B;--ink-faint:#A3A3A3;--rule:#E3E3E3;--accent:#E33A12}
[data-theme=dark]{--paper:#0A0A0A;--ink:#F3F1ED;--ink-muted:#A9A6A0;--ink-faint:#5E5C58;--rule:#262626;--accent:#FF6A3D}
body{background:var(--paper);color:var(--ink);font:18px/1.55 SS,Georgia,serif}
.mast{max-width:1280px;margin:auto;padding:22px 24px 0;display:flex;align-items:baseline;justify-content:space-between;gap:20px;border-bottom:4px solid var(--ink);flex-wrap:wrap}
.mast h1{font:900 clamp(64px,13vw,168px)/.8 Fr,serif;font-variation-settings:"SOFT" 100,"WONK" 1,"opsz" 144;letter-spacing:-.045em;margin:0 0 -.06em}
.mast p{font:italic 18px/1.3 SS,serif;color:var(--ink-muted);margin:0 0 14px;text-align:right}
.fig{max-width:1280px;margin:auto;padding:34px 24px 10px;display:grid;grid-template-columns:1fr;gap:12px}.fig>div{display:grid;grid-template-columns:minmax(0,420px) minmax(0,560px);gap:40px;align-items:end}
.fig h2{font:600 34px/1.05 Fr,serif;font-variation-settings:"SOFT" 100,"opsz" 72;margin:0 0 14px;letter-spacing:-.02em}
.fig .cap{font-size:16px;color:var(--ink-muted)}.fig .cap b{color:var(--accent);font-weight:500}
.strings{width:100%;height:auto;overflow:visible}
.str{fill:none;stroke:var(--ink-faint);opacity:.75;transition:stroke .15s,opacity .15s}.str.hot{stroke:var(--accent);opacity:.9}
.wn text{font:19px SS,serif;fill:var(--ink)}.wn circle{fill:var(--ink)}.wn{cursor:pointer;outline:none}
.dn circle{fill:var(--paper);stroke:var(--ink);stroke-width:1.5}.dn.hot circle{fill:var(--accent);stroke:var(--accent)}
.dt{font:600 22px Fr,serif;fill:var(--ink);font-variation-settings:"opsz" 24}.dh{font:italic 15px SS,serif;fill:var(--ink-muted)}
.strings.focus .str{opacity:.08}.strings.focus .str.on{opacity:1;stroke:var(--ink)}.strings.focus .str.hot.on{stroke:var(--accent)}
.strings.focus .wn:not(.on) text{fill:var(--ink-faint)}
.ed{max-width:1280px;margin:30px auto 100px;padding:0 24px;display:grid;grid-template-columns:1.25fr 1fr 1fr;gap:0 40px;border-top:1px solid var(--ink)}
.lead{grid-row:span 2;padding-right:40px;border-right:1px solid var(--rule)}
.lead h2{font:800 clamp(38px,4.4vw,62px)/.98 Fr,serif;font-variation-settings:"SOFT" 100,"WONK" 1,"opsz" 144;letter-spacing:-.03em;margin:.15em 0 .3em}
.it{padding-bottom:26px;border-bottom:1px solid var(--rule)}
.it h2{font:700 27px/1.08 Fr,serif;font-variation-settings:"SOFT" 100,"opsz" 48;letter-spacing:-.015em;margin:.2em 0 .35em}
h2 a{text-decoration:none}h2 a:hover{color:var(--accent)}
.no{font:600 14px SS,serif;color:var(--accent);margin:22px 0 0;letter-spacing:.04em}.no span{color:var(--ink-muted);font-weight:400;font-style:italic}.no .pv{color:var(--ink-muted)}
.dek{margin:0;font-size:17px;color:var(--ink-muted)}.lead .dek{font-size:20px;color:var(--ink)}
.thr{font:italic 15px SS,serif;color:var(--accent);margin:10px 0 0}
@media (max-width:900px){.fig>div{grid-template-columns:1fr;gap:0}.ed{grid-template-columns:1fr}.lead{border-right:0;padding-right:0}.wn text,.dt{font-size:22px}.dh{font-size:17px}}
"""
    body = f'''<header class="mast"><h1>Fathom</h1><p>Saturday 28 November 2026<br>What the careful internet read this week</p></header>
<section class="fig"><div><h2>Ten things everyone kept citing</h2><p class="cap">Left: independent writers Fathom read this week. Right: the outside papers and posts they linked to. A string is one writer citing one thing. <b>Red</b> means three or more writers, who don’t share an employer or newsletter, landed on the same source. Hover or tab to a writer to isolate their strings.</p></div>{svg}</section>
<section class="ed">{item(1, lead, True)}{"".join(item(k, s) for k, s in enumerate(rest, 2))}</section>
<script>const sv=document.querySelector('.strings');document.querySelectorAll('.wn').forEach(g=>{{const on=v=>{{sv.classList.toggle('focus',v);g.classList.toggle('on',v);sv.querySelectorAll('.str').forEach(p=>p.classList.toggle('on',v&&p.dataset.w===g.dataset.w))}};['mouseenter','focus'].forEach(t=>g.addEventListener(t,()=>on(true)));['mouseleave','blur'].forEach(t=>g.addEventListener(t,()=>on(false)))}})</script>'''
    return shell("strings", "Strings", fonts, css, body)


# ─────────────────────────────── 3 · POSTER ───────────────────────────────
def poster():
    COL = {"tech": ("#1F33D6", "#fff"), "economics": ("#F2441D", "#fff"), "central-banks": ("#0B7A55", "#fff"), "geopolitics-china": ("#F5C518", "#111"), "india": ("#7A2BC9", "#fff")}
    blocks = ""
    for k, s in enumerate(S, 1):
        bg, fg = COL.get(s["beat"], ("#111", "#fff"))
        rt = s.get("running_thread")
        thr = f'<p class="thr">Thread · {e(rt["operation"])} → <a href="#">{e(rt["question"])}</a></p>' if rt else ""
        blocks += f'''<article class="blk b{k}" style="--bg:{bg};--fg:{fg}"><span class="num">{k:02d}</span><div class="txt">
<p class="beat">{e(s["beat"].replace("-", " "))} {marks(s)}</p><h2><a href="#">{e(s["headline"])}</a></h2><p class="dek">{e(first_sentence(s["body_markdown"]))}</p>{thr}</div></article>'''
    nums = ""
    seen = set()
    for t in threads:
        v = t.get("visual")
        if not v:
            continue
        if v["title"] in seen:
            continue
        seen.add(v["title"])
        # one figure per indicator: the series that moved most since its baseline
        for sb in [max(v["scoreboard"], key=lambda r: abs(r["delta"]))]:
            val, unit_year = sb["latest"].split(" ", 1)
            year = re.search(r"\((\d{4})\)", unit_year)
            unit = re.sub(r"\s*\(\d{4}\)", "", unit_year)
            place, what = sb["label"].split(" · ", 1)
            sign = "+" if sb["delta"] > 0 else "−"
            nums += f'<div class="n"><p class="big">{float(val):,.4g}</p><p class="u">{e(unit)}</p><p class="l"><b>{e(place)}</b> · {e(what)}, {year.group(1) if year else ""}</p><p class="d">{sign}{abs(sb["delta"]):g} since {e(sb["baseline"].split("(")[-1].rstrip(")"))}</p><p class="q">{e(t["question"])}</p></div>'
    fonts = ff("Cond", "NimbusSansNarrow-Bold.otf", weight=700) + ff("Cond", "NimbusSansNarrow-Regular.otf") + ff("School", "C059-Roman.otf") + ff("School", "C059-Italic.otf", style="italic")
    css = """
:root{--paper:#FFFFFF;--ink:#111;--ink-muted:#555}
[data-theme=dark]{--paper:#0C0C0C;--ink:#F4F4F0;--ink-muted:#A0A09A}
body{background:var(--paper);color:var(--ink);font:18px/1.5 School,serif}
.mast{display:grid;grid-template-columns:1fr auto;align-items:end;padding:18px 24px 14px;border-bottom:10px solid var(--ink);gap:16px}
.mast h1{font:700 clamp(72px,17vw,250px)/.78 Cond,sans-serif;letter-spacing:-.03em;margin:0;text-transform:uppercase}
.mast p{font:700 16px/1.15 Cond,sans-serif;text-transform:uppercase;letter-spacing:.06em;margin:0 0 8px;text-align:right}
.grid{display:grid;grid-template-columns:repeat(6,1fr)}
.blk{background:var(--bg);color:var(--fg);padding:22px 24px 34px;display:grid;grid-template-columns:auto 1fr;gap:0 22px;min-height:340px}
.b1{grid-column:span 6;min-height:440px}.b2,.b3{grid-column:span 3}.b4,.b5{grid-column:span 3}
.num{font:700 clamp(110px,15vw,230px)/.74 Cond,sans-serif;letter-spacing:-.05em}
.b1 .num{font-size:clamp(150px,24vw,380px)}
.beat{font:700 15px Cond,sans-serif;text-transform:uppercase;letter-spacing:.1em;margin:4px 0 10px}
.blk h2{font:700 clamp(30px,3.4vw,50px)/.98 Cond,sans-serif;letter-spacing:-.01em;margin:0 0 16px;max-width:16em}
.b1 h2{font-size:clamp(44px,6.6vw,104px);max-width:12em}
.blk h2 a{text-decoration:none}.blk h2 a:hover{text-decoration:underline;text-decoration-thickness:4px}
.dek{margin:0;max-width:34em;font-size:18px}.b1 .dek{font-size:22px}
.thr{font:700 16px/1.3 Cond,sans-serif;text-transform:uppercase;letter-spacing:.04em;margin:18px 0 0;border-top:3px solid currentColor;padding-top:8px;max-width:40em}
.thr a{text-transform:none;font-family:School,serif;font-style:italic;font-weight:400;letter-spacing:0}
.numbers{background:var(--ink);color:var(--paper);padding:26px 24px 40px}
.numbers h3{font:700 clamp(40px,6vw,84px)/.9 Cond,sans-serif;text-transform:uppercase;margin:0 0 22px;letter-spacing:-.01em}
.nrow{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:0;border-top:3px solid var(--paper)}
.n{padding:14px 18px 22px 0;border-right:1px solid color-mix(in srgb,var(--paper) 30%,transparent);margin-right:18px}
.n .big{font:700 clamp(64px,7vw,108px)/.85 Cond,sans-serif;margin:0;letter-spacing:-.03em}
.n .u{font:700 15px Cond,sans-serif;text-transform:uppercase;letter-spacing:.08em;margin:6px 0 10px}
.n .l{margin:0;font-size:16px}.n .d{font:700 15px Cond,sans-serif;margin:6px 0;color:#F5C518}
.n .q{font-style:italic;font-size:15px;opacity:.75;margin:0}
.mk{stroke-width:1.6}
@media (max-width:800px){.b2,.b3,.b4,.b5{grid-column:span 6}.blk{grid-template-columns:1fr}.mast{grid-template-columns:1fr}.mast p{text-align:left}}
"""
    body = f'''<header class="mast"><h1>Fathom</h1><p>No. 2026-11-28<br>Five soundings<br>Saturday</p></header>
<main class="grid">{blocks}</main>
<section class="numbers"><h3>The numbers under the stories</h3><div class="nrow">{nums}</div></section>'''
    return shell("poster", "Poster", fonts, css, body)


# ─────────────────────────────── 4 · CYANOTYPE ───────────────────────────────
ROMAN = ["I", "II", "III", "IV", "V"]


def emblem(s, size):
    c, R = 130, 104
    days = 21
    start = TODAY - dt.timedelta(days=days - 1)
    g = f'<svg class="emb" viewBox="0 0 260 260" width="{size}" height="{size}" role="img" aria-label="Emblem for {e(s["headline"])}">'
    for r in (30, 54, 78, 100):
        g += f'<circle class="ring" cx="{c}" cy="{c}" r="{r}"/>'
    for k in range(days):
        a = -math.pi / 2 + 2 * math.pi * k / days
        L = 10 if (days - 1 - k) % 7 == 0 else 4
        g += f'<line class="tk" x1="{c+R*math.cos(a):.1f}" y1="{c+R*math.sin(a):.1f}" x2="{c+(R+L)*math.cos(a):.1f}" y2="{c+(R+L)*math.sin(a):.1f}"/>'
    g += f'<text class="dl" x="{c}" y="{c-R-16}" text-anchor="middle">{TODAY.day} NOV</text>'
    for x in s["sources"]:
        d = dt.date.fromisoformat(x["published_at"][:10])
        k = (d - start).days
        a = -math.pi / 2 + 2 * math.pi * k / days
        depth = DEPTH[x["ui_icon"]]
        r = {4: 100, 3: 78, 1: 30}[depth]
        x2, y2 = c + r * math.cos(a), c + r * math.sin(a)
        dash = ' stroke-dasharray="3 3"' if depth == 1 else ""
        g += f'<line class="ray" x1="{c}" y1="{c}" x2="{x2:.1f}" y2="{y2:.1f}"{dash}/>'
        if x["ui_icon"] == "paywall-lock":
            g += f'<g transform="translate({x2-6:.1f},{y2-7:.1f})"><path class="lock" d="M1 6h11v8H1z M3.5 6V4a3 3 0 0 1 6 0v2"/></g>'
        else:
            g += f'<circle class="tip" cx="{x2:.1f}" cy="{y2:.1f}" r="4"/>'
    g += f'<circle class="hub" cx="{c}" cy="{c}" r="5"/>'
    rt = s.get("running_thread")
    if rt:
        th = next(t for t in threads if t["slug"] == rt["slug"])
        nodes = list(reversed(th["nodes"]))
        g += f'<circle class="orbit" cx="{c}" cy="{c}" r="124"/>'
        for i, n in enumerate(nodes):
            a = math.pi * (0.62 + 0.26 * i / max(1, len(nodes) - 1))
            px, py = c + 124 * math.cos(a), c + 124 * math.sin(a)
            last = i == len(nodes) - 1
            if n["transition_type"] == "TWIST":
                g += f'<rect class="node{" now" if last else ""}" x="{px-5:.1f}" y="{py-5:.1f}" width="10" height="10" transform="rotate(45 {px:.1f} {py:.1f})"/>'
            else:
                g += f'<circle class="node{" now" if last else ""}" cx="{px:.1f}" cy="{py:.1f}" r="5.5"/>'
    return g + "</svg>"


def cyanotype():
    plates = ""
    for k, s in enumerate(S, 1):
        rt = s.get("running_thread")
        thr = f'<p class="thr">The outer orbit is its thread: <a href="#">{e(rt["question"])}</a></p>' if rt else ""
        size = 380 if k == 1 else 230
        srcs = "; ".join(f'{e(x["source_name"])} ({LABEL[x["ui_icon"]]})' for x in s["sources"])
        plates += f'''<article class="plate p{k}">{emblem(s, size)}<div class="pt"><p class="pl">Plate {ROMAN[k-1]} · {e(s["beat"].replace("-", " "))}</p>
<h2><a href="#">{e(s["headline"])}</a></h2><p class="dek">{e(first_sentence(s["body_markdown"]))}</p><p class="src">{srcs}</p>{thr}</div></article>'''
    key_svg = emblem({"headline": "key", "sources": [], "running_thread": None}, 120)
    fonts = ff("Thin", "NotoSerifDisplay-Thin.ttf", weight=100) + ff("Thin", "NotoSerifDisplay-Light.ttf", weight=300) + ff("Thin", "NotoSerifDisplay-LightItalic.ttf", weight=300, style="italic") + \
        ff("Q", "iAWriterQuattroS-Regular.ttf") + ff("Q", "iAWriterQuattroS-Italic.ttf", style="italic")
    css = """
:root{--paper:#F6F8FC;--ink:#163C96;--soft:#6F87C2;--faint:#BFCBE6}
[data-theme=dark]{--paper:#0F2A66;--ink:#EEF3FC;--soft:#9DB2E0;--faint:#33508F}
body{background:var(--paper);color:var(--ink);font:16px/1.6 Q,sans-serif}
.mast{max-width:1240px;margin:auto;padding:36px 24px 20px;display:flex;justify-content:space-between;align-items:end;gap:20px;flex-wrap:wrap;border-bottom:1px solid var(--ink)}
.mast h1{font:100 clamp(64px,11vw,150px)/.8 Thin,serif;letter-spacing:.06em;margin:0;text-transform:uppercase}
.mast p{margin:0;font-style:italic;color:var(--soft);text-align:right}
.ring{fill:none;stroke:var(--faint);stroke-width:.8}.tk{stroke:var(--soft);stroke-width:1}.dl{font:10px Q,sans-serif;fill:var(--soft);letter-spacing:.1em}
.ray{stroke:var(--ink);stroke-width:2.2;stroke-linecap:round}.tip,.hub{fill:var(--ink)}.lock{fill:var(--paper);stroke:var(--ink);stroke-width:1.5}
.orbit{fill:none;stroke:var(--ink);stroke-width:.8;stroke-dasharray:2 4}.node{fill:var(--paper);stroke:var(--ink);stroke-width:1.5}.node.now{fill:var(--ink)}
.plates{max-width:1240px;margin:auto;padding:0 24px 100px;display:grid;grid-template-columns:repeat(2,1fr);gap:0 48px}
.plate{display:grid;grid-template-columns:auto 1fr;gap:28px;align-items:start;padding:34px 0;border-bottom:1px solid var(--faint)}
.p1{grid-column:1/-1;grid-template-columns:auto 1fr;gap:56px;align-items:center}
.emb{max-width:100%;height:auto}
.pl{font:italic 14px Q,sans-serif;color:var(--soft);margin:0 0 8px;text-transform:capitalize}
h2{font:300 30px/1.12 Thin,serif;margin:0 0 12px}.p1 h2{font-size:clamp(38px,5vw,64px);font-weight:100;line-height:1.02}
h2 a{text-decoration:none}h2 a:hover{text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:6px}
.dek{margin:0 0 10px}.p1 .dek{font-size:19px;max-width:34em}
.src{font-size:13px;color:var(--soft);margin:0}.thr{font-size:14px;margin:10px 0 0;font-style:italic}
.key{max-width:1240px;margin:auto;padding:22px 24px;display:flex;gap:28px;align-items:center;color:var(--soft);font-size:14px;border-bottom:1px solid var(--faint)}
.key svg{flex:none}
@media (max-width:860px){.plates{grid-template-columns:1fr}.plate,.p1{grid-template-columns:1fr}.mast p{text-align:left}}
"""
    body = f'''<header class="mast"><h1>Fathom</h1><p>Five plates for Saturday, 28 November 2026</p></header>
<div class="key">{key_svg}<p>How each plate is drawn: the dial is the last three weeks, with today at the top. Each spoke is a source, placed on the day it was published. Its length is how deeply Fathom read it: to the outer ring for a full PDF, the third ring for a full article, a short dashed spoke ending in a lock for a paywalled preview. Pieces that belong to a running thread carry an outer orbit with its plot points, and the filled one is this piece.</p></div>
<section class="plates">{plates}</section>'''
    return shell("cyanotype", "Cyanotype", fonts, css, body)


out.mkdir(parents=True, exist_ok=True)
for name, fn in (("chart", chart_room), ("strings", strings), ("poster", poster), ("cyanotype", cyanotype)):
    (out / f"{name}.html").write_text(fn())
print("ok")
