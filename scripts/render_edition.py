#!/usr/bin/env python3
"""
Render `runs/edition_zero.json` into a self-contained, interactive print-ledger HTML page
at `runs/edition_zero.html` matching smallweb.blog's refined paper aesthetic:
  - Warm paper `#FAF7F2`, ink `#2C2825`, terracotta `#C45A35`
  - Fraunces + Nunito Sans + IBM Plex Mono
  - Zero cards/shadows/hover-lifts ("Stillness = sophistication")
  - Native *Fathom Soundings* format (`CLAIM / LEDGER / MECHANISM / BREAKPOINT / THE RECORD`)
  - Clickable inline Receipt + Spine expansion AND slide-over "Inspect Packet" drawer
"""

from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

from env_util import ROOT_DIR

IN_EDITION = ROOT_DIR / "runs" / "edition_zero.json"
OUT_HTML = ROOT_DIR / "runs" / "edition_zero.html"


def esc(val: object) -> str:
    return html.escape(str(val or ""), quote=True)


def style_citations(text: str) -> str:
    escaped = esc(text)
    return re.sub(
        r"\[(\d+)\]",
        r'<sup class="cite" data-cite="\1">[\1]</sup>',
        escaped,
    )


def format_pedigree(raw: str) -> str:
    mapping = {
        "CENTRAL_BANK": "Central Bank",
        "THINK_TANK": "Think Tank",
        "WORKING_PAPER": "Working Paper",
        "ANALYST_DESK": "Analyst Desk",
        "INDIE_BLOG": "Indie Blog",
        "INDIE_ESSAY": "Indie Essay",
    }
    return mapping.get(str(raw).upper(), str(raw).replace("_", " ").replace("-", " ").title())


def render_sounding(s: dict, idx: int) -> str:
    india_badge = '<span class="badge badge-india">IN</span>' if s.get("india_flag") else ""
    beat = esc(s.get("beat", ""))

    ledger_rows = []
    for row in s.get("ledger", []):
        if not isinstance(row, dict):
            continue
        sig = style_citations(row.get("signal", ""))
        drg = style_citations(row.get("drag", ""))
        cites_list = [c for c in row.get("cites", []) if isinstance(c, int)]
        # Append [c] only if not already present inside signal/drag text
        existing = set(int(x) for x in re.findall(r"\[(\d+)\]", str(row.get("signal", "")) + str(row.get("drag", ""))))
        cites = "".join(f'<sup class="cite">[{c}]</sup>' for c in cites_list if c not in existing)
        ledger_rows.append(
            f"""
            <div class="ledger-row">
              <div class="ledger-cell signal">{sig}</div>
              <div class="ledger-mid" aria-hidden="true">⟷</div>
              <div class="ledger-cell drag">{drg} {cites}</div>
            </div>
            """
        )

    echo_html = ""
    if s.get("echo_note") and str(s["echo_note"]).lower() not in ("null", "none", ""):
        echo_html = f'<p class="echo-note"><span class="inline-tag">Echo</span> {style_citations(s["echo_note"])}</p>'

    receipt_items = []
    for r in s.get("receipts", []):
        q = str(r.get("quote", "")).strip().rstrip("”\"")
        receipt_items.append(
            f'<li><span class="rec-num">[{r["idx"]}]</span> <strong>{esc(r.get("source_name", ""))}:</strong> “{esc(q)}”</li>'
        )

    spine_label = esc(s.get("spine_label", "Developing Thread"))
    spine_delta = esc(s.get("spine_delta", ""))

    return f"""
    <article class="sounding" id="sounding-{idx}" data-pkt="{esc(s['packet_id'])}">
      <header class="sounding-head">
        <div class="sounding-kicker">
          <span class="sounding-num">SOUNDING {idx:02d}</span>
          <span class="dot">·</span>
          <span class="beat">{beat}</span>
          {india_badge}
        </div>
        <h2 class="sounding-title">{esc(s.get('title', ''))}</h2>
      </header>

      <div class="slot slot-claim">
        <p class="claim-text">{style_citations(s.get('claim', ''))}</p>
      </div>

      <div class="slot slot-ledger">
        <div class="ledger-grid">
          <div class="ledger-header"><span>Signal</span><span></span><span>Drag</span></div>
          {''.join(ledger_rows)}
        </div>
      </div>

      <div class="slot slot-mechanism">
        <p class="mech-text"><span class="inline-tag">Mechanism</span> {style_citations(s.get('mechanism', ''))}</p>
        {echo_html}
      </div>

      <div class="slot slot-breakpoint">
        <p class="break-text"><span class="inline-tag">Breakpoint</span> {style_citations(s.get('breakpoint', ''))}</p>
      </div>

      <footer class="record-bar">
        <button class="record-toggle" type="button" aria-expanded="false" aria-controls="rec-{idx}" data-target="rec-{idx}">
          THE RECORD · {len(s.get('sources', []))} sources · {spine_label} <span class="chev">▸</span>
        </button>
        <button class="inspect-btn" type="button" data-pkt-idx="{idx-1}">Sources &amp; Audit</button>
      </footer>

      <div class="record-drawer" id="rec-{idx}" hidden>
        <div class="spine-box">
          <span class="spine-glyph">●━━●━━◉</span>
          <span>{spine_label}: {spine_delta}</span>
        </div>
        <ul class="receipt-list">
          {''.join(receipt_items)}
        </ul>
      </div>
    </article>
    """


def render_paper(p: dict, idx: int) -> str:
    india = '<span class="badge badge-india">IN</span>' if p.get("region") == "india" else ""
    q_clean = str(p.get("verbatim_quote", "")).strip().rstrip("”\"")
    return f"""
    <article class="rail-item">
      <div class="rail-meta">
        <span class="pedigree">{esc(format_pedigree(p.get('pedigree', 'PAPER')))}</span>
        <span>·</span>
        <span>{esc(p.get('source_name', ''))}</span>
        {india}
      </div>
      <h3 class="rail-title"><a href="{esc(p.get('url', '#'))}" target="_blank" rel="noopener">{esc(p.get('title', ''))}</a></h3>
      <p class="rail-f">{esc(p.get('key_finding', ''))}</p>
      <p class="rail-why">{esc(p.get('why_now', ''))}</p>
      <blockquote class="mini-quote">“{esc(q_clean)}”</blockquote>
    </article>
    """


def render_indie(it: dict) -> str:
    india = '<span class="badge badge-india">IN</span>' if it.get("region") == "india" else ""
    mins = max(2, round(it.get("char_len", 1500) / 1100))
    q_clean = str(it.get("verbatim_quote", "")).strip().rstrip("”\"")
    return f"""
    <article class="indie-item">
      <div class="rail-meta">
        <span class="pedigree">{esc(format_pedigree(it.get('beat', 'essay')))}</span>
        <span>·</span>
        <span>{esc(it.get('source_name', ''))}</span>
        <span>·</span>
        <span>~{mins}m read</span>
        {india}
      </div>
      <h3 class="indie-title"><a href="{esc(it.get('url', '#'))}" target="_blank" rel="noopener">{esc(it.get('title', ''))}</a></h3>
      <p class="indie-claim">{esc(it.get('buried_claim', ''))}</p>
      <p class="indie-endures">{esc(it.get('why_it_endures', ''))}</p>
      <blockquote class="mini-quote">“{esc(q_clean)}”</blockquote>
    </article>
    """


def render_convergence(conv: list[dict]) -> str:
    if not conv:
        return '<p class="muted-note">No multi-source outbound URL convergence detected in this window.</p>'
    items = []
    for c in conv[:6]:
        citers = ", ".join(dict.fromkeys(x["source_name"] for x in c.get("cited_by", [])))
        items.append(
            f"""
            <li class="conv-item">
              <a href="{esc(c['external_url'])}" target="_blank" rel="noopener">{esc(c['host'])}</a>
              <span class="conv-count">{c['distinct_source_count']}× cited</span>
              <div class="conv-by">via {esc(citers)}</div>
            </li>
            """
        )
    return f'<ul class="conv-list">{"".join(items)}</ul>'


def main() -> int:
    edition = json.loads(IN_EDITION.read_text(encoding="utf-8"))
    soundings = edition.get("soundings", [])
    papers = edition.get("paper_to_pulse", [])
    indies = edition.get("indie_long_reads", [])
    conv = edition.get("outbound_convergence", [])
    models = edition.get("models_used", {})

    soundings_html = "\n".join(render_sounding(s, i) for i, s in enumerate(soundings, 1))
    papers_html = "\n".join(render_paper(p, i) for i, p in enumerate(papers, 1))
    indies_html = "\n".join(render_indie(it) for it in indies)
    conv_html = render_convergence(conv)
    payload_json = json.dumps(soundings).replace("</", "<\\/")

    html_doc = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{esc(edition.get('edition_title', 'Fathom'))}</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,500;9..144,600;9..144,700&family=IBM+Plex+Mono:wght@400;500&family=Nunito+Sans:wght@400;600;700&display=swap" rel="stylesheet">
  <style>
    :root {{
      --bg: #FAF7F2;
      --bg-soft: #F0ECE4;
      --ink: #2C2825;
      --ink-muted: #6B645C;
      --ink-faint: #9E978F;
      --rule: #E2DCD3;
      --accent: #C45A35;
      --accent-wash: #F8EFEA;
      --serif: 'Fraunces', Georgia, serif;
      --sans: 'Nunito Sans', system-ui, -apple-system, sans-serif;
      --mono: 'IBM Plex Mono', ui-monospace, SFMono-Regular, monospace;
    }}
    .dark {{
      --bg: #1A1816;
      --bg-soft: #242019;
      --ink: #E0DCD5;
      --ink-muted: #A8A29A;
      --ink-faint: #6E6960;
      --rule: #2E2A25;
      --accent: #D97A58;
      --accent-wash: #291E19;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--ink);
      font-family: var(--sans);
      font-size: 15px;
      line-height: 1.55;
      -webkit-font-smoothing: antialiased;
    }}
    a {{ color: inherit; text-decoration-color: var(--rule); text-underline-offset: 3px; }}
    a:hover {{ color: var(--accent); text-decoration-color: var(--accent); }}

    .page {{ max-width: 1180px; margin: 0 auto; padding: 28px 24px 72px; }}

    /* Masthead */
    .masthead {{
      display: flex;
      flex-wrap: wrap;
      align-items: baseline;
      justify-content: space-between;
      gap: 16px;
      padding-bottom: 16px;
      border-bottom: 3px double var(--ink);
      margin-bottom: 28px;
    }}
    .brand-wrap {{ display: flex; align-items: baseline; gap: 14px; flex-wrap: wrap; }}
    .brand {{
      font-family: var(--serif);
      font-size: 30px;
      font-weight: 700;
      letter-spacing: -0.02em;
      margin: 0;
    }}
    .tagline {{ font-size: 13px; color: var(--ink-muted); font-style: italic; font-family: var(--serif); }}
    .nav-wrap {{ display: flex; align-items: center; gap: 18px; font-family: var(--mono); font-size: 12px; color: var(--ink-muted); }}
    .nav-wrap a {{ text-decoration: none; }}
    .theme-btn {{
      background: transparent;
      border: 1px solid var(--rule);
      color: var(--ink);
      font-family: var(--mono);
      font-size: 11px;
      padding: 4px 8px;
      cursor: pointer;
    }}
    .theme-btn:hover {{ border-color: var(--accent); color: var(--accent); }}

    /* Main Asymmetric Ledger Grid */
    .ledger-layout {{
      display: grid;
      grid-template-columns: minmax(0, 2fr) minmax(280px, 1fr);
      gap: 40px;
      align-items: start;
    }}
    @media (max-width: 900px) {{
      .ledger-layout {{ grid-template-columns: 1fr; }}
    }}

    .sec-head {{
      font-family: var(--mono);
      font-size: 11px;
      letter-spacing: 0.12em;
      text-transform: uppercase;
      color: var(--ink-muted);
      border-bottom: 1px solid var(--ink);
      padding-bottom: 6px;
      margin: 0 0 22px;
      display: flex;
      justify-content: space-between;
    }}

    /* Sounding Unit */
    .sounding {{
      padding-bottom: 28px;
      margin-bottom: 30px;
      border-bottom: 1px solid var(--rule);
    }}
    .sounding-kicker {{
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
      font-family: var(--mono);
      font-size: 11px;
      color: var(--ink-muted);
      margin-bottom: 6px;
    }}
    .sounding-num {{ color: var(--accent); font-weight: 500; }}
    .badge-india {{
      border: 1px solid var(--accent);
      color: var(--accent);
      padding: 0 5px;
      font-size: 10px;
      font-weight: 500;
    }}
    .critic-pill {{
      margin-left: auto;
      background: var(--bg-soft);
      padding: 1px 6px;
      font-size: 10px;
      color: var(--ink-muted);
    }}
    .sounding-title {{
      font-family: var(--serif);
      font-size: 25px;
      line-height: 1.2;
      font-weight: 600;
      margin: 0 0 16px;
      letter-spacing: -0.015em;
    }}

    .slot {{ margin-bottom: 14px; }}
    .slot-tag {{
      display: inline-block;
      font-family: var(--mono);
      font-size: 10px;
      letter-spacing: 0.1em;
      color: var(--ink-faint);
      margin-bottom: 3px;
    }}
    .claim-text {{
      font-family: var(--serif);
      font-size: 17.5px;
      line-height: 1.42;
      margin: 0;
      font-weight: 500;
    }}
    .cite {{
      font-family: var(--mono);
      font-size: 10px;
      color: var(--accent);
      margin-left: 1px;
    }}

    /* Double-entry Signal <-> Drag Ledger */
    .ledger-grid {{
      border-top: 1px solid var(--rule);
      border-bottom: 1px solid var(--rule);
      background: var(--bg-soft);
    }}
    .ledger-header {{
      display: grid;
      grid-template-columns: 1fr 24px 1fr;
      gap: 8px;
      padding: 5px 10px;
      border-bottom: 1px solid var(--rule);
      font-family: var(--mono);
      font-size: 9.5px;
      letter-spacing: 0.1em;
      text-transform: uppercase;
      color: var(--ink-faint);
    }}
    .ledger-row {{
      display: grid;
      grid-template-columns: 1fr 24px 1fr;
      gap: 8px;
      padding: 8px 10px;
      border-bottom: 1px solid var(--rule);
      font-size: 13.5px;
      line-height: 1.38;
      align-items: start;
    }}
    .ledger-row:last-child {{ border-bottom: none; }}
    .ledger-mid {{ text-align: center; color: var(--accent); font-family: var(--mono); font-size: 13px; }}
    .inline-tag {{
      font-family: var(--mono);
      font-size: 10px;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: var(--ink-faint);
      margin-right: 6px;
    }}
    @media (max-width: 600px) {{
      .ledger-header {{ display: none; }}
      .ledger-row {{ grid-template-columns: 1fr; }}
      .ledger-mid {{ display: none; }}
    }}

    .mech-text {{ margin: 0; font-size: 14.5px; color: var(--ink); }}
    .echo-note {{ margin: 8px 0 0; font-size: 13px; color: var(--ink-muted); font-style: italic; }}

    .slot-breakpoint {{
      border-left: 2px solid var(--accent);
      padding-left: 12px;
      margin-top: 12px;
    }}
    .break-text {{ margin: 0; font-size: 13.5px; color: var(--ink-muted); }}

    /* THE RECORD footer */
    .record-bar {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      flex-wrap: wrap;
      margin-top: 14px;
      padding-top: 8px;
    }}
    .record-toggle {{
      background: transparent;
      border: none;
      padding: 0;
      text-align: left;
      font-family: var(--mono);
      font-size: 11px;
      color: var(--accent);
      cursor: pointer;
    }}
    .record-toggle:hover {{ text-decoration: underline; }}
    .spine-glyph {{ letter-spacing: -0.05em; margin-right: 4px; }}
    .inspect-btn {{
      background: transparent;
      border: 1px solid var(--rule);
      color: var(--ink-muted);
      font-family: var(--mono);
      font-size: 11px;
      padding: 3px 9px;
      cursor: pointer;
    }}
    .inspect-btn:hover {{ border-color: var(--accent); color: var(--accent); }}

    .record-drawer {{
      margin-top: 12px;
      padding: 12px 14px;
      background: var(--bg-soft);
      border-left: 2px solid var(--rule);
      font-size: 13px;
    }}
    .spine-box {{ margin-bottom: 10px; font-family: var(--mono); font-size: 11.5px; color: var(--ink); }}
    .receipt-list {{ margin: 0; padding-left: 16px; color: var(--ink-muted); }}
    .receipt-list li {{ margin-bottom: 6px; }}
    .rec-num {{ font-family: var(--mono); color: var(--accent); font-size: 11px; }}

    /* Right Rail: Paper to Pulse + Convergence */
    .rail {{ border-left: 1px solid var(--rule); padding-left: 28px; }}
    @media (max-width: 900px) {{ .rail {{ border-left: none; padding-left: 0; }} }}
    .rail-item {{ padding-bottom: 18px; margin-bottom: 18px; border-bottom: 1px solid var(--rule); }}
    .rail-meta {{
      font-family: var(--mono);
      font-size: 10.5px;
      color: var(--ink-muted);
      display: flex;
      gap: 6px;
      flex-wrap: wrap;
      margin-bottom: 4px;
    }}
    .pedigree {{ color: var(--accent); font-weight: 500; }}
    .rail-title {{ font-family: var(--serif); font-size: 16.5px; line-height: 1.3; margin: 0 0 6px; font-weight: 600; }}
    .rail-q, .rail-f, .rail-why {{ margin: 0 0 5px; font-size: 13px; color: var(--ink-muted); }}
    .rail-f {{ color: var(--ink); }}
    .mini-quote {{
      margin: 8px 0 0;
      padding-left: 10px;
      border-left: 2px solid var(--rule);
      font-size: 12px;
      color: var(--ink-muted);
      font-style: italic;
    }}

    .conv-list {{ list-style: none; padding: 0; margin: 0 0 28px; }}
    .conv-item {{ padding: 8px 0; border-bottom: 1px solid var(--rule); font-size: 13px; }}
    .conv-count {{ font-family: var(--mono); font-size: 11px; color: var(--accent); margin-left: 6px; }}
    .conv-by {{ font-size: 11.5px; color: var(--ink-muted); }}
    .muted-note {{ font-size: 12.5px; color: var(--ink-muted); }}

    /* Slow / Indie Desk below double rule */
    .indie-section {{
      margin-top: 36px;
      padding-top: 24px;
      border-top: 3px double var(--ink);
    }}
    .indie-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(290px, 1fr));
      gap: 24px 32px;
    }}
    .indie-item {{ padding-bottom: 16px; border-bottom: 1px solid var(--rule); }}
    .indie-title {{ font-family: var(--serif); font-size: 18px; line-height: 1.28; margin: 0 0 6px; }}
    .indie-claim {{ margin: 0 0 6px; font-size: 14px; color: var(--ink); }}
    .indie-endures {{ margin: 0 0 6px; font-size: 12.5px; color: var(--ink-muted); }}

    /* Colophon */
    .colophon {{
      margin-top: 48px;
      padding-top: 18px;
      border-top: 1px solid var(--rule);
      font-size: 12.5px;
      color: var(--ink-muted);
      display: flex;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 12px;
    }}

    /* Slide-over Packet Inspector Drawer */
    .drawer-backdrop {{
      position: fixed;
      inset: 0;
      background: rgba(20, 18, 16, 0.45);
      z-index: 40;
    }}
    .packet-drawer {{
      position: fixed;
      top: 0;
      right: 0;
      bottom: 0;
      width: min(540px, 95vw);
      background: var(--bg);
      border-left: 1px solid var(--ink);
      z-index: 50;
      padding: 24px;
      overflow-y: auto;
    }}
    .drawer-head {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      border-bottom: 1px solid var(--rule);
      padding-bottom: 12px;
      margin-bottom: 16px;
    }}
    .drawer-close {{
      background: transparent;
      border: 1px solid var(--rule);
      color: var(--ink);
      font-family: var(--mono);
      font-size: 12px;
      padding: 4px 10px;
      cursor: pointer;
    }}
    .pkt-src {{
      padding: 12px 0;
      border-bottom: 1px solid var(--rule);
    }}
    .pkt-src h4 {{ font-family: var(--serif); font-size: 16px; margin: 4px 0 6px; }}
    .pkt-src p {{ font-size: 13px; color: var(--ink-muted); margin: 0; white-space: pre-wrap; }}
    .critic-audit-box {{
      margin-top: 14px;
      padding: 10px 12px;
      background: var(--bg-soft);
      font-family: var(--mono);
      font-size: 11px;
      color: var(--ink-muted);
    }}
  </style>
</head>
<body>
  <div class="page">
    <header class="masthead">
      <div class="brand-wrap">
        <h1 class="brand">Fathom</h1>
        <span class="tagline">Soundings from primary research &amp; the small web · {esc(edition.get('generated_at', ''))}</span>
      </div>
      <nav class="nav-wrap">
        <a href="#soundings">Soundings ({len(soundings)})</a>
        <a href="#paper-to-pulse">Paper to Pulse ({len(papers)})</a>
        <a href="#indie-desk">Indie Desk ({len(indies)})</a>
        <a href="#colophon">Colophon</a>
        <button class="theme-btn" id="themeToggle" type="button">Ink / Paper</button>
      </nav>
    </header>

    <main class="ledger-layout">
      <section id="soundings">
        <h2 class="sec-head"><span>Fathom Soundings</span><span>Cross-Source Adjudicated Packets</span></h2>
        {soundings_html}
      </section>

      <aside class="rail">
        <section id="paper-to-pulse">
          <h2 class="sec-head"><span>Paper to Pulse</span><span>Unheard Tier-1 Signals</span></h2>
          {papers_html}
        </section>

        <section id="convergence" style="margin-top:28px;">
          <h2 class="sec-head"><span>Link Convergence</span><span>Shared Outbound Citations</span></h2>
          {conv_html}
        </section>
      </aside>
    </main>

    <section class="indie-section" id="indie-desk">
      <h2 class="sec-head"><span>The Slow Desk · Indie Long Reads</span><span>Buried Leads from Smallweb &amp; Substacks</span></h2>
      <div class="indie-grid">
        {indies_html}
      </div>
    </section>

    <footer class="colophon" id="colophon">
      <div>
        <strong>Editorial Disclosure:</strong> Fathom Soundings are machine-synthesized strictly from the cited multi-source packets and gated by cross-family grounding checks; every quoted receipt is deterministically verified against raw source text.
      </div>
      <div style="font-family:var(--mono);font-size:11px;">
        Writer: {esc(models.get('writer', ''))} · Critic: {esc(models.get('critic', ''))} · Retrieval: {esc(models.get('embeddings', ''))} + {esc(models.get('reranker', ''))}
      </div>
    </footer>
  </div>

  <div class="drawer-backdrop" id="drawerBackdrop" hidden></div>
  <aside class="packet-drawer" id="packetDrawer" role="dialog" aria-modal="true" aria-labelledby="drawerTitle" tabindex="-1" hidden>
    <div class="drawer-head">
      <strong id="drawerTitle" style="font-family:var(--mono);font-size:12px;">SOURCES &amp; AUDIT</strong>
      <button class="drawer-close" id="drawerClose" type="button">Close ✕</button>
    </div>
    <div id="drawerBody"></div>
  </aside>

  <script>
    const SOUNDINGS = {payload_json};
    const themeBtn = document.getElementById('themeToggle');
    if (localStorage.getItem('fathom-theme') === 'dark') {{
      document.documentElement.classList.add('dark');
      themeBtn.setAttribute('aria-pressed', 'true');
    }}
    themeBtn.addEventListener('click', () => {{
      const isDark = document.documentElement.classList.toggle('dark');
      localStorage.setItem('fathom-theme', isDark ? 'dark' : 'light');
      themeBtn.setAttribute('aria-pressed', String(isDark));
    }});

    document.querySelectorAll('.record-toggle').forEach((btn) => {{
      btn.addEventListener('click', () => {{
        const target = document.getElementById(btn.dataset.target);
        if (!target) return;
        target.hidden = !target.hidden;
        const expanded = !target.hidden;
        btn.setAttribute('aria-expanded', String(expanded));
        const chev = btn.querySelector('.chev');
        if (chev) chev.textContent = expanded ? '▾' : '▸';
      }});
    }});

    const backdrop = document.getElementById('drawerBackdrop');
    const drawer = document.getElementById('packetDrawer');
    const drawerBody = document.getElementById('drawerBody');
    let lastTrigger = null;

    function closeDrawer() {{
      backdrop.hidden = true;
      drawer.hidden = true;
      document.body.style.overflow = '';
      if (lastTrigger) lastTrigger.focus();
    }}
    document.getElementById('drawerClose').addEventListener('click', closeDrawer);
    backdrop.addEventListener('click', closeDrawer);
    document.addEventListener('keydown', (e) => {{
      if (e.key === 'Escape' && !drawer.hidden) closeDrawer();
    }});

    function escapeHtml(s) {{
      return String(s || '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
    }}

    document.querySelectorAll('.inspect-btn').forEach((btn) => {{
      btn.addEventListener('click', () => {{
        lastTrigger = btn;
        const s = SOUNDINGS[Number(btn.dataset.pktIdx)];
        if (!s) return;
        const m = s.meta || {{}};
        let html = `<h3 style="font-family:var(--serif);margin:0 0 8px;">${{escapeHtml(s.title)}}</h3>`;
        html += `<div class="critic-audit-box">Writer: ${{escapeHtml(m.writer_model)}} | Critic: ${{escapeHtml(m.critic_model)}} (${{escapeHtml(m.critic_verdict)}}, revised: ${{m.revised}}) | Mechanism tag: ${{escapeHtml(s.mechanism_tag)}}${{m.critic_fix ? '<br>Critic note: ' + escapeHtml(m.critic_fix) : ''}}</div>`;
        (s.sources || []).forEach((src) => {{
          html += `
            <div class="pkt-src">
              <div class="rail-meta">
                <span class="pedigree">[${{src.idx}}] ${{escapeHtml(src.pedigree)}}</span>
                <span>·</span>
                <span>${{escapeHtml(src.source_name)}}</span>
                <span>·</span>
                <span>${{escapeHtml(src.date)}}</span>
              </div>
              <h4><a href="${{escapeHtml(src.url)}}" target="_blank" rel="noopener">${{escapeHtml(src.title)}}</a></h4>
              <p>${{escapeHtml((src.text || '').slice(0, 900))}}${{(src.text || '').length > 900 ? '…' : ''}}</p>
            </div>
          `;
        }});
        drawerBody.innerHTML = html;
        backdrop.hidden = false;
        drawer.hidden = false;
        document.body.style.overflow = 'hidden';
        drawer.focus();
      }});
    }});
  </script>
</body>
</html>
"""
    OUT_HTML.write_text(html_doc, encoding="utf-8")
    print(f"Rendered interactive Edition Zero -> {OUT_HTML} ({len(soundings)} soundings, {len(papers)} papers, {len(indies)} indie reads)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
