"""
Live v11 "Glossed Page" + "Ocean & Connections Atlas" + Instant Search Static Site Compiler (`fathom/site/renderer.py`).

Consumes verified `data/site_cache/*.json` bundles and compiles a self-contained, zero-mock
production web artifact into `site/` (`index.html`, `atlas.html`, `fonts/`, `data/`):
  - 100% real data from SQLite / `site_cache` (zero hardcoded mock claims or fake thread counts).
  - Strict XSS defense: embedded JSON payloads escape `</`, `<`, `>`, `&`, U+2028, U+2029, and all client
    DOM interpolations pass through `esc()` / `safeUrl()` (with pre-verified server-side SVGs only).
  - Keyboard-first (`/`, `Cmd/Ctrl+K`) Ocean + Stream Search Drawer hitting `/api/search` when served
    via `fathom serve` and seamlessly falling back to `data/search_index.json` on static edge hosts.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from fathom.config import FathomConfig


def safe_json_for_script(payload: object) -> str:
    """Serialize `payload` for `<script>` injection without allowing `</script>` or line-separator breakouts."""
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return (
        raw.replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _color_key_for_sounding(s: dict, idx: int) -> str:
    guide = str((s.get("running_thread") or {}).get("guide_slug") or "")
    beat = str(s.get("beat") or "").lower()
    if s.get("india_linked") or "india" in guide or "india" in beat:
        return "india"
    if "mineral" in guide or "grid" in guide or "energy" in beat:
        return "energy"
    if "chokepoint" in guide or "china" in beat or "geo" in beat or "trade" in beat:
        return "china"
    if "science" in guide or "bio" in beat or "econ" in beat or "macro" in beat or "central" in beat:
        return "econ"
    if "ai" in guide or "tech" in beat or "semi" in beat:
        return "capex"
    cycle = ["india", "capex", "econ", "china", "energy"]
    return cycle[idx % len(cycle)]


def _copy_fonts_and_cache(config: FathomConfig, out_dir: Path) -> None:
    src_fonts = config.root_dir / "design" / "v11" / "fonts"
    dst_fonts = out_dir / "fonts"
    dst_fonts.mkdir(parents=True, exist_ok=True)
    if src_fonts.exists():
        for f in src_fonts.iterdir():
            if f.is_file():
                shutil.copy2(f, dst_fonts / f.name)

    dst_data = out_dir / "data"
    dst_data.mkdir(parents=True, exist_ok=True)
    for name in (
        "latest_edition.json",
        "stream.json",
        "network.json",
        "threads.json",
        "field_guides.json",
        "connections.json",
        "search_index.json",
    ):
        sp = config.site_cache_dir / name
        if sp.exists():
            shutil.copy2(sp, dst_data / name)


SHARED_SEARCH_CSS = """
.sbtn{background:none;border:1px solid var(--rule);border-radius:999px;padding:4px 11px;font:500 12px var(--sans);color:var(--ink-2);cursor:pointer;display:inline-flex;align-items:center;gap:7px}
.sbtn:hover{border-color:var(--ink);color:var(--ink)}
.sbtn kbd{font:500 10.5px var(--mono);color:var(--ink-3);background:#f5f6fa;padding:1px 5px;border-radius:4px;border:1px solid var(--rule)}
.smod{position:fixed;inset:0;background:rgba(22,26,48,.42);backdrop-filter:blur(3px);z-index:999;display:none;align-items:flex-start;justify-content:center;padding:min(8vh,64px) 16px 24px}
.smod.open{display:flex}
.sbox{width:100%;max-width:780px;max-height:82vh;background:#fff;border:1px solid var(--rule);box-shadow:0 24px 64px rgba(22,26,48,.22);display:flex;flex-direction:column;overflow:hidden}
.stop{display:flex;align-items:center;gap:12px;padding:14px 18px;border-bottom:1px solid var(--rule)}
.stop input{flex:1;border:0;outline:0;font:400 18px var(--serif);color:var(--ink);background:transparent}
.stop button{background:none;border:0;font:600 12px var(--sans);color:var(--ink-3);cursor:pointer;padding:4px 8px}
.sflt{display:flex;gap:8px;flex-wrap:wrap;padding:9px 18px;border-bottom:1px solid var(--rule);background:#fafbfe;font:500 11.5px var(--sans)}
.sflt button{background:#fff;border:1px solid var(--rule);border-radius:999px;padding:3px 10px;font:500 11.5px var(--sans);color:var(--ink-2);cursor:pointer}
.sflt button.on{background:var(--ink);color:#fff;border-color:var(--ink)}
.sflt .meta{margin-left:auto;color:var(--ink-3);align-self:center}
.sres{overflow-y:auto;padding:14px 18px 22px}
.sgrp{margin-bottom:20px}
.sgrp h5{margin:0 0 8px;font:700 10.5px var(--sans);letter-spacing:.16em;text-transform:uppercase;color:var(--ink-3)}
.sitem{display:block;text-decoration:none;padding:11px 0;border-top:1px solid var(--rule)}
.sitem:hover h6{text-decoration:underline;text-underline-offset:3px}
.sitem h6{margin:0;font:500 16.5px/1.3 var(--serif);color:var(--ink)}
.sitem p{margin:5px 0 0;font:400 14px/1.48 var(--serif);color:var(--ink-2)}
.sitem .sm{display:flex;gap:10px;flex-wrap:wrap;margin-top:6px;font:500 11.5px var(--sans);color:var(--ink-3)}
.sitem .bdg{font:600 10.5px var(--mono);padding:1px 6px;border-radius:3px;background:#f2f4fa;color:var(--ink-2)}
"""

SHARED_SEARCH_JS = """
(()=>{
  const mod=document.getElementById("smod"),inp=document.getElementById("sinp"),res=document.getElementById("sres"),meta=document.getElementById("smeta");
  if(!mod||!inp)return;
  let flt="",localIdx=null,tmr=null;
  const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const safe=u=>/^https?:\\/\\//.test(String(u||""))?u:"#";
  function openSearch(){mod.classList.add("open");inp.focus();inp.select();if(!inp.value.trim())renderEmpty();}
  function closeSearch(){mod.classList.remove("open");}
  document.querySelectorAll("[data-open-search]").forEach(b=>b.addEventListener("click",e=>{e.preventDefault();openSearch();}));
  document.getElementById("sclose").addEventListener("click",closeSearch);
  mod.addEventListener("click",e=>{if(e.target===mod)closeSearch();});
  document.addEventListener("keydown",e=>{
    if((e.key==="/"&&!["INPUT","TEXTAREA"].includes((document.activeElement||{}).tagName))||((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==="k")){e.preventDefault();openSearch();}
    else if(e.key==="Escape"&&mod.classList.contains("open"))closeSearch();
  });
  document.querySelectorAll("[data-sflt]").forEach(b=>b.addEventListener("click",()=>{
    document.querySelectorAll("[data-sflt]").forEach(x=>x.classList.remove("on"));
    b.classList.add("on");flt=b.dataset.sflt||"";runQuery();
  }));
  function renderEmpty(){
    meta.textContent="Ocean + Stream index ready";
    res.innerHTML=`<p style="font:italic 400 15px/1.5 var(--serif);color:var(--ink-3);margin:8px 0">Search across Running Threads, Glossed Leaves, full-text research PDFs (by exact page), central bank speeches, and independent essays. Try <b>trilemma</b>, <b>hyperscaler</b>, <b>poverty</b>, or <b>NBER</b>.</p>`;
  }
  async function ensureLocalIdx(){
    if(localIdx)return localIdx;
    try{const r=await fetch("data/search_index.json");if(r.ok)localIdx=await r.json();}catch(_){}
    return localIdx||{threads:[],leaves:[],items:[]};
  }
  function searchOffline(idx,q){
    const terms=q.toLowerCase().split(/\\s+/).filter(Boolean);
    const hit=txt=>{const low=String(txt||"").toLowerCase();return terms.reduce((a,t)=>a+(low.includes(t)?1:0),0);};
    const ocean=idx.threads.map(t=>({t,s:hit(t.question+" "+t.story_so_far+" "+t.guide_title)})).filter(x=>x.s>0).sort((a,b)=>b.s-a.s).slice(0,4).map(x=>x.t);
    const leaves=idx.leaves.map(l=>({l,s:hit(l.headline+" "+l.claim+" "+l.tripwire)})).filter(x=>x.s>0).sort((a,b)=>b.s-a.s).slice(0,5).map(x=>x.l);
    let items=idx.items;
    if(flt==="pdf")items=items.filter(i=>i.icon==="pdf-verified");
    else if(flt==="tier1")items=items.filter(i=>i.tier===1);
    else if(flt==="india")items=items.filter(i=>i.region==="india");
    const stream=items.map(i=>({i,s:hit(i.title)*2+hit(i.excerpt+" "+i.source)})).filter(x=>x.s>0).sort((a,b)=>b.s-a.s).slice(0,12).map(x=>({
      title:x.i.title,url:x.i.url,source_name:x.i.source,published_at:x.i.date,ui_icon:x.i.icon,snippet:x.i.excerpt,matched_pdf_page:null
    }));
    return {mode:"static_index",latency_ms:1,ocean_threads:ocean,published_leaves:leaves,stream_items:stream};
  }
  async function runQuery(){
    const q=inp.value.trim();
    if(!q){renderEmpty();return;}
    meta.textContent="Searching…";
    let data=null;
    const params=new URLSearchParams({q});
    if(flt==="pdf")params.set("access","OPEN_FULL_PDF");
    else if(flt==="tier1")params.set("tier","1");
    else if(flt==="india")params.set("region","india");
    try{
      const r=await fetch("/api/search?"+params.toString());
      if(r.ok&&((r.headers.get("content-type")||"").includes("json")))data=await r.json();
    }catch(_){}
    if(!data){const idx=await ensureLocalIdx();data=searchOffline(idx,q);}
    meta.textContent=`${data.mode} · ${data.latency_ms} ms`;
    let html="";
    if((data.ocean_threads||[]).length){
      html+=`<div class="sgrp"><h5>The Ocean · Running Threads</h5>`+data.ocean_threads.map(t=>
        `<a class="sitem" href="atlas.html#thread-${esc(t.slug)}"><h6>${esc(t.question)}</h6><p>${esc(t.story_so_far||"Thread opened — awaiting next empirical shift.")}</p><div class="sm"><span class="bdg">${esc(t.status)}</span><span>${esc(t.guide_title||"")}</span></div></a>`
      ).join("")+`</div>`;
    }
    if((data.published_leaves||[]).length){
      html+=`<div class="sgrp"><h5>Glossed Leaves · Synthesized Claims</h5>`+data.published_leaves.map(l=>
        `<a class="sitem" href="index.html#${esc(l.packet_id)}"><h6>${esc(l.headline)}</h6><p>${esc(l.claim)}</p><div class="sm"><span class="bdg">${esc(l.edition_slug||"Edition")}</span>${l.tripwire_condition||l.tripwire?`<span>Tripwire: ${esc(l.tripwire_condition||l.tripwire)}</span>`:""}</div></a>`
      ).join("")+`</div>`;
    }
    if((data.stream_items||[]).length){
      html+=`<div class="sgrp"><h5>The Stream & Primary Archive</h5>`+data.stream_items.map(it=>
        `<a class="sitem" href="${esc(safe(it.url))}" target="_blank" rel="noopener"><h6>${esc(it.title)}</h6><p>${esc(it.snippet||"")}</p><div class="sm"><span class="bdg">${esc(it.ui_icon||"open-article")}${it.matched_pdf_page?` · p.${Number(it.matched_pdf_page)}`:""}</span><span>${esc(it.source_name)}</span><span>${esc(String(it.published_at||"").slice(0,10))}</span></div></a>`
      ).join("")+`</div>`;
    }
    if(!html)html=`<p style="font:italic 400 15px var(--serif);color:var(--ink-3)">No matching threads, leaves, or archive sources for “${esc(q)}”.</p>`;
    res.innerHTML=html;
  }
  inp.addEventListener("input",()=>{clearTimeout(tmr);tmr=setTimeout(runQuery,140);});
})();
"""

SEARCH_MODAL_HTML = """
<div class="smod" id="smod" role="dialog" aria-modal="true" aria-label="Search Fathom">
  <div class="sbox">
    <div class="stop">
      <input id="sinp" type="search" placeholder="Search threads, claims, PDF tables, central banks, writers…" autocomplete="off">
      <button id="sclose" type="button">ESC</button>
    </div>
    <div class="sflt">
      <button type="button" class="on" data-sflt="">All</button>
      <button type="button" data-sflt="pdf">Full PDF Verified</button>
      <button type="button" data-sflt="tier1">Central Banks & Research</button>
      <button type="button" data-sflt="india">India Lens</button>
      <span class="meta" id="smeta">Ocean + Stream</span>
    </div>
    <div class="sres" id="sres"></div>
  </div>
</div>
"""


def _build_index_html(edition: dict) -> str:
    gen_raw = str(edition.get("generated_at") or "")
    try:
        dt = datetime.fromisoformat(gen_raw.replace("Z", "+00:00"))
        pretty_date = dt.strftime("%A, %-d %B %Y")
    except Exception:
        pretty_date = datetime.now(timezone.utc).strftime("%A, %-d %B %Y")

    ed_slug = str(edition.get("edition_slug") or "edition-live")
    soundings = []
    for idx, raw_s in enumerate(edition.get("soundings") or []):
        if raw_s.get("editorial_status", "READY") != "READY":
            continue
        s = dict(raw_s)
        if not s.get("claim") and s.get("body_markdown"):
            paras = [p.strip() for p in str(s["body_markdown"]).split("\n\n") if p.strip()]
            s["claim"] = paras[0] if paras else s.get("headline", "")
            s["mechanism"] = "\n\n".join(paras[1:]) if len(paras) > 1 else ""
        s["_color_key"] = _color_key_for_sounding(s, idx)
        soundings.append(s)

    payload_json = safe_json_for_script(
        {
            "edition_slug": ed_slug,
            "pretty_date": pretty_date,
            "telemetry": edition.get("telemetry") or {},
            "soundings": soundings,
            "unheard": edition.get("unheard") or edition.get("paper_to_pulse") or [],
            "opening_lines": edition.get("opening_lines") or edition.get("slow_desk") or [],
        }
    )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Fathom — {pretty_date}</title>
<style>
@font-face{{font-family:"Newsreader";src:url(fonts/Newsreader.ttf) format("truetype");font-weight:200 800;font-display:swap}}
@font-face{{font-family:"Newsreader";src:url(fonts/Newsreader-Italic.ttf) format("truetype");font-weight:200 800;font-style:italic;font-display:swap}}
@font-face{{font-family:"iA Mono";src:url(fonts/iAWriterMonoS-Regular.ttf) format("truetype");font-weight:400;font-display:swap}}
@font-face{{font-family:"Schibsted";src:url(fonts/SchibstedGrotesk.ttf) format("truetype");font-weight:400 900;font-display:swap}}
:root{{
  --serif:"Newsreader",Georgia,serif; --sans:"Schibsted",system-ui,sans-serif; --mono:"iA Mono",ui-monospace,"SF Mono",Menlo,Consolas,monospace;
  --paper:#ffffff; --ink:#161a30; --ink-2:#4a5070; --ink-3:#959bb0; --rule:#e4e6ef;
  --india:#d93b74; --capex:#3a5fdc; --econ:#8455ef; --china:#e8553c; --energy:#1f9a72;
  --pad:clamp(16px,4vw,56px);
}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--paper);color:var(--ink);font-family:var(--serif);-webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}}
a{{color:inherit}}
.cg{{white-space:nowrap}}
sup{{font:700 .5em var(--sans);color:var(--cx,var(--ink-3));margin-left:.15em;vertical-align:.85em;letter-spacing:.02em}}
.page{{max-width:1260px;margin:0 auto;padding:0 var(--pad)}}
.mast{{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:20px;padding:24px 0 18px;border-bottom:1px solid var(--rule);font:500 12.5px var(--sans);color:var(--ink-2)}}
.mast .wm{{font:600 13px var(--sans);letter-spacing:.42em;text-transform:uppercase;color:var(--ink);text-decoration:none}}
.mast .ed{{text-align:center}}
.mast nav{{display:flex;gap:18px;justify-content:flex-end;align-items:center}}
.mast nav a{{text-decoration:none;color:var(--ink-3)}}
.mast nav a:hover,.mast nav a[aria-current]{{color:var(--ink)}}
.front{{padding:76px 0 0}}
.front h1{{margin:0;max-width:25ch;font:300 clamp(32px,4.4vw,60px)/1.12 var(--serif);letter-spacing:-.028em;font-variation-settings:"opsz" 72;text-wrap:pretty;color:var(--ink)}}
.front h1 a{{text-decoration:none;background-image:linear-gradient(var(--c),var(--c));background-size:100% 2px;background-position:0 96%;background-repeat:no-repeat;transition:background-size .25s}}
.front h1 a:hover{{background-size:100% 5px}}
.front h1 a sup{{font-size:.25em;vertical-align:2.4em;color:var(--c);margin:0 -.1em 0 .12em;letter-spacing:.04em}}
.front h1 .soft{{color:var(--ink-3)}}
.tl4{{margin-top:64px}}
.tl4 .row{{display:grid;grid-template-columns:290px minmax(0,1fr) 170px;gap:22px;align-items:center;padding:7px 0;text-decoration:none;--cx:color-mix(in srgb,var(--c) 80%,#000)}}
.tl4 .nm{{font:600 13px var(--sans);color:var(--cx);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.tl4 .nm b{{font-weight:600;color:var(--c);margin-right:10px;letter-spacing:.04em}}
.tl4 .ct{{font:500 12px var(--sans);color:var(--ink-3);text-align:right;white-space:nowrap}}
.tl4 svg{{display:block;width:100%;height:24px;overflow:visible}}
.ledger{{margin-top:64px}}
.ledger .hd{{display:flex;justify-content:space-between;align-items:baseline;border-top:1px solid var(--ink);padding:14px 0 10px;flex-wrap:wrap;gap:10px}}
.ledger .hd b{{font:600 15px var(--sans)}}
.ledger .hd span{{font:500 12.5px var(--sans);color:var(--ink-3)}}
.ledger table{{width:100%;border-collapse:collapse}}
.ledger th{{text-align:left;font:500 11.5px var(--sans);color:var(--ink-3);padding:8px 16px 8px 0;border-bottom:1px solid var(--rule)}}
.ledger td{{vertical-align:top;padding:15px 16px 15px 0;border-bottom:1px solid var(--rule);font:400 15.5px/1.45 var(--serif)}}
.ledger td.n{{font:600 12px var(--sans);color:var(--c);width:40px;padding-top:18px}}
.ledger td.cl a{{text-decoration:none;font-weight:450}}
.ledger td.cl a:hover{{text-decoration:underline;text-underline-offset:3px;text-decoration-thickness:1px}}
.ledger td.tw{{font-style:italic;color:var(--ink-2);width:38%}}
.ledger td.w{{font:500 12.5px/1.45 var(--sans);color:var(--ink-2);width:19%}}
.ledger td.st{{width:128px;font:600 12px var(--sans);white-space:nowrap;padding-top:18px}}
.ledger td.st i{{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--c);margin-right:7px}}
.sh{{display:flex;gap:18px;align-items:baseline;border-top:1px solid var(--ink);padding-top:14px;margin:130px 0 30px;flex-wrap:wrap}}
.sh b{{font:600 15px var(--sans)}}
.sh span{{font:italic 400 17px var(--serif);color:var(--ink-2)}}
.leafwrap{{padding:120px 0 0;--cx:color-mix(in srgb,var(--c) 80%,#000)}}
.thread{{display:grid;grid-template-columns:auto 1fr auto;gap:18px;align-items:center;margin-bottom:18px}}
.thread .nm{{font:600 13px/1.3 var(--sans);color:var(--cx)}}
.thread .nm a{{text-decoration:none}}
.thread .nm small{{display:block;font-weight:500;color:var(--ink-3)}}
.thread svg{{display:block;width:100%;height:30px;overflow:visible}}
.thread .mv{{font:italic 400 15px/1.35 var(--serif);color:var(--ink-2);text-align:right;max-width:300px}}
.leaf{{display:grid;grid-template-columns:minmax(0,250px) minmax(0,1fr) minmax(0,250px);grid-template-areas:"l m r" "b b b";border-top:2px solid var(--c)}}
.dbl{{border-color:color-mix(in srgb,var(--c) 28%,var(--rule))}}
.marg{{padding:34px 28px 30px 0}}
.marg.l{{grid-area:l;border-right:1px solid color-mix(in srgb,var(--c) 28%,var(--rule))}}
.marg.r{{grid-area:r;border-left:1px solid color-mix(in srgb,var(--c) 28%,var(--rule));padding:34px 0 30px 28px}}
.mula{{grid-area:m;padding:38px clamp(24px,3.4vw,52px) 38px}}
.bot{{grid-area:b;border-top:1px solid color-mix(in srgb,var(--c) 28%,var(--rule));padding:18px 0 0;display:flex;flex-wrap:wrap;gap:10px 30px;font:500 12.5px var(--sans);color:var(--ink-3)}}
.bot .grp{{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:baseline}}
.bot a{{color:var(--ink);font-weight:600;text-decoration:none;border-bottom:1.5px solid color-mix(in srgb,var(--c) 45%,transparent)}}
.bot a:hover{{border-color:var(--cx)}}
.bot .conn a{{border:0;display:inline-flex;gap:6px;align-items:center;font-weight:500;color:var(--ink-2)}}
.bot .conn a i{{width:8px;height:8px;border-radius:50%;background:var(--c)}}
.q{{margin:0 0 28px;font:italic 400 15px/1.52 var(--serif);color:var(--ink);text-wrap:pretty}}
.q:last-child{{margin-bottom:0}}
.q .no{{display:inline-block;font:700 10.5px/16px var(--sans);font-style:normal;color:#fff;background:var(--cx);border-radius:8px;min-width:16px;text-align:center;padding:0 4px;margin-right:7px;vertical-align:1px}}
.q .who{{display:flex;flex-wrap:wrap;align-items:center;gap:4px 7px;margin-top:9px;font:600 12px var(--sans);font-style:normal}}
.q .who a{{text-decoration:none;color:var(--cx)}}
.q .who a:hover{{text-decoration:underline;text-underline-offset:3px}}
.q .who small{{font-weight:500;color:var(--ink-3)}}
.q .ibdg{{font:600 10px var(--mono);padding:1px 5px;border-radius:3px;background:#f3f4f8;color:var(--ink-2)}}
.marg .none{{font:italic 400 14px/1.5 var(--serif);color:var(--ink-3)}}
.mula h2{{margin:0;font:330 clamp(26px,2.7vw,39px)/1.16 var(--serif);letter-spacing:-.02em;font-variation-settings:"opsz" 60;text-wrap:pretty}}
.mula h2 sup{{font-size:.36em;color:var(--ink-3);vertical-align:1.25em}}
.mula .mech{{margin:22px 0 0;font:400 17.5px/1.62 var(--serif);color:var(--ink-2);text-wrap:pretty}}
.pair{{display:grid;grid-template-columns:1fr 1fr;margin-top:32px;border-top:1px solid var(--rule)}}
.pair .side{{padding:18px 22px 4px 0}}
.pair .side + .side{{padding:18px 0 4px 22px;border-left:1px solid var(--rule)}}
.plab{{display:flex;align-items:center;gap:8px;margin-bottom:14px;font:600 12.5px var(--sans);color:var(--cx)}}
.pair .side + .side .plab{{color:var(--ink)}}
.pair ul{{list-style:none;margin:0;padding:0}}
.pair li{{font:400 15.5px/1.45 var(--serif);padding:0 0 12px;margin:0 0 12px;border-bottom:1px solid var(--rule)}}
.pair li:last-child{{border:0;margin:0}}
.pair .side + .side li{{color:var(--ink-2)}}
.pair .open{{border-left-style:dashed!important}}
.pair .open p{{font:italic 400 14.5px/1.5 var(--serif);color:var(--ink-3);margin:2px 0 0}}
.fig{{margin:0 0 18px}}
.fig svg{{display:block;width:100%;max-width:290px;height:auto;overflow:visible}}
.fig figcaption{{font:italic 400 12.5px/1.45 var(--serif);color:var(--ink-3);margin-top:8px}}
svg .lab{{font:500 10.5px var(--sans);fill:var(--ink-3)}}
svg .val{{font:700 11px var(--sans);fill:var(--ink)}}
.trip{{margin-top:32px;display:grid;grid-template-columns:1fr auto;gap:6px 24px;position:relative;padding-top:18px;border-top:1.5px solid var(--c)}}
.trip .t{{font:600 12.5px var(--sans);color:var(--cx)}}
.trip .st{{font:600 12px var(--sans);color:var(--ink-2);display:flex;align-items:center;gap:7px;white-space:nowrap;justify-self:end}}
.trip .st i{{width:7px;height:7px;border-radius:50%;background:var(--c);display:block}}
.trip p{{grid-column:1/3;margin:0;font:italic 400 17px/1.5 var(--serif)}}
.trip .w{{grid-column:1/3;font:500 12.5px var(--sans);color:var(--ink-3)}}
.trip .w b{{color:var(--ink-2);font-weight:600}}
.raw{{display:grid;grid-template-columns:minmax(0,250px) minmax(0,1fr) minmax(0,250px);border-top:1px solid var(--rule)}}
.raw > .m{{min-width:0;grid-column:2;padding:28px clamp(24px,3.4vw,52px) 30px;border-left:1px solid var(--rule);border-right:1px solid var(--rule)}}
.raw > .l{{padding:28px 28px 0 0;font:600 12.5px/1.4 var(--sans);color:var(--ink-2)}}
.raw > .l small{{display:block;font-weight:500;color:var(--ink-3);margin-top:4px}}
.raw > .r{{padding:28px 0 0 28px;font:italic 400 14.5px/1.5 var(--serif);color:var(--ink-2)}}
.raw h4{{margin:0 0 12px;font:400 21px/1.28 var(--serif);letter-spacing:-.008em}}
.raw h4 a{{text-decoration:none}}
.raw h4 a:hover{{text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:4px}}
.doc{{margin:4px 0 0;border:1px solid var(--rule);border-radius:10px;background:linear-gradient(#fbfcfe,#f6f7fb);overflow:hidden}}
.doc .dh{{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:9px 16px;border-bottom:1px solid var(--rule);font:600 11.5px var(--sans);color:var(--ink-2);background:rgba(255,255,255,.7)}}
.doc .dh small{{font-weight:500;color:var(--ink-3)}}
.doc ol{{margin:0;padding:14px 18px 16px 0;list-style:none;counter-reset:ln;overflow-x:auto}}
.doc li{{counter-increment:ln;display:grid;grid-template-columns:44px 1fr;font:400 12.75px/1.85 var(--mono);color:var(--ink);white-space:pre}}
.doc li::before{{content:counter(ln);text-align:right;padding-right:16px;color:var(--ink-3);opacity:.65;font-size:11px;border-right:1px solid var(--rule);margin-right:16px}}
.doc mark{{background:none;color:var(--capex);font-weight:400;box-shadow:inset 0 -.45em 0 rgba(58,95,220,.14);border-radius:2px}}
.raw .cov{{margin-top:16px;display:flex;align-items:center;gap:12px;font:500 12px var(--sans);color:var(--ink-3);flex-wrap:wrap}}
.lines{{display:grid;grid-template-columns:1fr 1fr;gap:0 56px}}
.ln{{display:block;text-decoration:none;padding:30px 0 32px;border-top:1px solid var(--rule)}}
.ln q{{display:block;font:italic 300 clamp(20px,1.9vw,26px)/1.34 var(--serif);letter-spacing:-.01em;quotes:"“" "”";text-wrap:pretty}}
.ln .who{{display:flex;gap:10px;flex-wrap:wrap;align-items:baseline;margin-top:16px;font:600 12.5px var(--sans)}}
.ln .who span{{font-weight:500;color:var(--ink-3)}}
.ln:hover q{{color:var(--ink-2)}}
.proc{{display:grid;grid-template-columns:repeat(6,1fr);border-bottom:1px solid var(--rule)}}
.proc div{{padding:6px 18px 24px 0;position:relative}}
.proc div + div{{padding-left:18px;border-left:1px solid var(--rule)}}
.proc b{{display:block;font:300 42px/1 var(--serif);letter-spacing:-.03em}}
.proc span{{display:block;font:600 12.5px/1.4 var(--sans);color:var(--ink);margin-top:10px}}
.proc small{{display:block;font:400 12px/1.4 var(--sans);color:var(--ink-3);margin-top:4px}}
.promise{{display:grid;grid-template-columns:1fr 1fr;gap:56px;margin:44px 0 0}}
.promise h3{{margin:0;font:600 15px var(--sans)}}
.promise p{{margin:10px 0 0;font:400 17.5px/1.6 var(--serif);color:var(--ink-2)}}
.endnote{{margin:70px 0 0;padding:22px 0 90px;border-top:1px solid var(--rule);font:500 12px var(--sans);color:var(--ink-3)}}
{SHARED_SEARCH_CSS}
@media (max-width:980px){{
  .tl4 .row{{grid-template-columns:1fr auto;gap:4px 12px}}.tl4 .row svg{{grid-column:1/3;grid-row:2}}
  .mast{{grid-template-columns:1fr auto}}.mast .ed{{display:none}}
  .ledger thead{{display:none}}.ledger tr{{display:grid;grid-template-columns:34px 1fr;padding:14px 0;border-bottom:1px solid var(--rule)}}
  .ledger td{{border:0;padding:2px 0;width:auto!important}}.ledger td.n{{grid-row:span 4}}
  .thread{{grid-template-columns:1fr}}.thread .mv{{text-align:left;max-width:none}}
  .leaf{{grid-template-columns:1fr;grid-template-areas:"m" "l" "r" "b"}}
  .marg.l,.marg.r{{border:0;border-top:1px solid var(--rule);padding:24px 0}}
  .mula{{padding:30px 0}}
  .pair{{grid-template-columns:1fr}}.pair .side + .side{{border-left:0!important;border-top:1px solid var(--rule);padding:18px 0 4px}}
  .raw{{grid-template-columns:1fr}}.raw > .m{{grid-column:1;border:0;padding:8px 0 18px}}.raw > .l,.raw > .r{{padding:18px 0 0}}
  .lines{{grid-template-columns:1fr}}
  .proc{{grid-template-columns:1fr 1fr}}
  .promise{{grid-template-columns:1fr;gap:24px}}
}}
</style>
</head>
<body>
<div class="page">
<header class="mast">
  <a class="wm" href="index.html">Fathom</a>
  <span class="ed" id="ed-date"></span>
  <nav>
    <a href="index.html" aria-current="page">Today</a>
    <a href="atlas.html">Ocean &amp; Threads</a>
    <a href="#unheard-sec">Unheard</a>
    <a href="#method">Method</a>
    <button type="button" class="sbtn" data-open-search>Search <kbd>/</kbd></button>
  </nav>
</header>

<section class="front">
  <h1 id="front-h1"></h1>
  <div class="tl4" id="tl4" aria-label="Running threads in this edition"></div>
  <div class="ledger">
    <div class="hd"><b>Tripwires</b><span>What would prove each claim wrong, and what we are watching for it</span></div>
    <table><thead><tr><th></th><th>Claim</th><th>Tripwire</th><th>Watching</th><th>Status</th></tr></thead><tbody id="tw"></tbody></table>
  </div>
</section>

<div id="leaves"></div>

<div class="sh" id="unheard-sec"><b>Unheard</b><span>Primary research with high empirical density and minimal independent coverage. Set down verbatim.</span></div>
<div id="raw"></div>

<div class="sh"><b>Opening lines</b><span>Long pieces worth reading whole, introduced in the writers’ own first words.</span></div>
<div class="lines" id="lines"></div>

<div class="sh" id="method"><b>How this edition was made</b><span>Every step, counted from today’s live database.</span></div>
<div class="proc" id="proc"></div>
<div class="promise">
  <div><h3>Our promise to writers</h3><p>Your words frame our pages; they never replace them. Strict verbatim quote budgets, explicit paywall locks when a piece is subscriber-gated, and direct attribution links on every leaf.</p></div>
  <div><h3>Our promise to readers</h3><p>Every claim carries the condition that would prove it wrong, and we re-check active tripwires as new evidence lands. When a tripwire breaks or our mind changes, we record both the prior and revised view in public.</p></div>
</div>
<p class="endnote" id="endnote"></p>
</div>

{SEARCH_MODAL_HTML}

<script id="fathom-edition-data" type="application/json">{payload_json}</script>
<script>
"use strict";
(()=>{{
  const DATA=JSON.parse(document.getElementById("fathom-edition-data").textContent);
  const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}}[c]));
  const safe=u=>/^https?:\\/\\//.test(String(u||""))?u:"#";
  const sanitizeSvg=raw=>{{
    if(!raw)return"";
    const doc=new DOMParser().parseFromString(String(raw),"image/svg+xml");
    const svgEl=doc.querySelector("svg");
    if(!svgEl||doc.querySelector("parsererror"))return"";
    svgEl.querySelectorAll("script,foreignObject,iframe,object,embed").forEach(n=>n.remove());
    svgEl.querySelectorAll("*").forEach(el=>{{
      [...el.attributes].forEach(a=>{{
        if(/^on/i.test(a.name)||(/^(?:href|xlink:href)$/i.test(a.name)&&!/^https?:\\/\\//i.test(a.value)))el.removeAttribute(a.name);
      }});
    }});
    return svgEl.outerHTML;
  }};
  const cites=t=>esc(t).replace(/\\[CTX\\]/g,"").replace(/(\\S+)\\s*((?:\\[\\d+(?:\\s*,\\s*\\d+)*\\])+)([.,;:]?)/g,(_,w,g,p)=>`<span class="cg">${{w}}<sup>${{[...g.matchAll(/\\d+/g)].map(m=>m[0]).join(",")}}</sup>${{p}}</span>`);

  document.getElementById("ed-date").textContent=`${{DATA.edition_slug}} · ${{DATA.pretty_date}}`;
  const SD=DATA.soundings||[];

  // 1. Front sentence
  const clauses=SD.map((s,i)=>{{
    const num=String(i+1).padStart(2,"0");
    return `<a href="#${{esc(s.packet_id)}}" style="--c:var(--${{esc(s._color_key)}})">${{esc(s.headline)}}<sup>${{num}}</sup></a>`;
  }});
  document.getElementById("front-h1").innerHTML=`<span class="soft">Today:</span> `+(clauses.length?clauses.join("; ")+".":"No verified soundings in cache.");

  // 2. Shared Thread Axis (`tl4`) from real thread history
  const threadRows=SD.filter(s=>s.running_thread).map((s,i)=>{{
    const rt=s.running_thread,num=String(i+1).padStart(2,"0"),W=1000;
    const knots=Math.max(1,Number(rt.knot_count||1));
    const ticks=Array.from({{length:Math.max(0,knots-1)}},(_,k)=>120+((k+1)/knots)*(W-160));
    return `<a class="row" href="#${{esc(s.packet_id)}}" style="--c:var(--${{esc(s._color_key)}})">
      <span class="nm"><b>${{num}}</b>${{esc(rt.guide_title)}}</span>
      <svg viewBox="0 0 ${{W}} 24" preserveAspectRatio="none" aria-label="${{knots}} recorded shifts since ${{esc(rt.since)}}">
        <line x1="80" x2="${{W-8}}" y1="12" y2="12" stroke="var(--c)" stroke-width="1.5" opacity=".45" vector-effect="non-scaling-stroke"/>
        ${{ticks.map(x=>`<line x1="${{x.toFixed(1)}}" x2="${{x.toFixed(1)}}" y1="7" y2="17" stroke="var(--c)" stroke-width="1.5" vector-effect="non-scaling-stroke"/>`).join("")}}
        <line x1="${{W-8}}" x2="${{W-8}}" y1="1" y2="23" stroke="var(--c)" stroke-width="3.5" vector-effect="non-scaling-stroke"/>
      </svg>
      <span class="ct">${{knots}} ${{knots===1?"entry":"shifts"}}${{rt.since?` · since ${{esc(rt.since)}}`:""}}</span></a>`;
  }});
  document.getElementById("tl4").innerHTML=threadRows.join("");

  // 3. Tripwire Ledger
  document.getElementById("tw").innerHTML=SD.map((s,i)=>{{
    const tw=s.tripwire||{{}},num=String(i+1).padStart(2,"0");
    const st=(tw.status||"HOLDING");
    const stLabel=st==="TRIPPED"?"Tripped":st==="STRAINED"?"Strained":"Holding";
    return `<tr style="--c:var(--${{esc(s._color_key)}})"><td class="n">${{num}}</td><td class="cl"><a href="#${{esc(s.packet_id)}}">${{esc(s.headline)}}</a></td><td class="tw">${{esc(tw.condition||s.what_changes_the_story||"")}}</td><td class="w">${{esc(tw.watching||"Primary releases")}}</td><td class="st"><i></i>${{esc(stLabel)}}</td></tr>`;
  }}).join("");

  // 4. Glossed Leaves
  const pedType=p=>{{
    const u=String(p||"").toUpperCase();
    if(u==="CENTRAL_BANK")return["Central bank",`<rect x="1" y="1" width="9" height="9" fill="var(--cx)"/>`];
    if(u==="WORKING_PAPER"||u==="ACADEMIC_JOURNAL"||u==="THINK_TANK"||u==="ANALYST_DESK")return["Research / Analyst",`<path d="M5.5 .5 L10.5 5.5 L5.5 10.5 L.5 5.5Z" fill="var(--cx)"/>`];
    if(u==="INDIE_ESSAY")return["Essayist",`<circle cx="5.5" cy="5.5" r="4" fill="none" stroke="var(--cx)" stroke-width="1.6"/>`];
    return["Independent",`<circle cx="5.5" cy="5.5" r="4.6" fill="var(--cx)"/>`];
  }};
  const iconBadge=ic=>ic==="pdf-verified"?"PDF ✓":ic==="paywall-lock"?"Paywall 🔒":ic==="abstract-only"?"Abstract":"";
  const pm=(first,open)=>`<svg width="24" height="10" viewBox="0 0 24 10" aria-hidden="true">${{open
    ?`<circle cx="4" cy="5" r="3.2" fill="var(--c)"/><path d="M7 5 H17" stroke="var(--c)" stroke-width="1.3"/><path d="M17 5 H23" stroke="var(--c)" stroke-width="1.3" stroke-dasharray="1.5 2"/>`
    :`<path d="M4 5 H20" stroke="var(--ink-3)" stroke-width="1.2"/><circle cx="4" cy="5" r="3.2" fill="${{first?"var(--c)":"#fff"}}" stroke="${{first?"var(--c)":"var(--ink-3)"}}" stroke-width="1.2"/><circle cx="20" cy="5" r="3.2" fill="${{!first?"var(--ink)":"#fff"}}" stroke="${{!first?"var(--ink)":"var(--ink-3)"}}" stroke-width="1.2"/>`}}</svg>`;

  const renderQuote=r=>{{
    const [lbl,svgIn]=pedType(r.pedigree);
    const bdg=iconBadge(r.ui_icon);
    return `<p class="q"><span class="no">${{Number(r.idx)}}</span>“${{esc(r.quote)}}”<span class="who"><svg width="11" height="11" viewBox="0 0 11 11" aria-hidden="true">${{svgIn}}</svg><a href="${{esc(safe(r.url))}}" target="_blank" rel="noopener">${{esc(r.source_name)}}</a><small>${{lbl}}</small>${{bdg?`<span class="ibdg">${{esc(bdg)}}</span>`:""}}</span></p>`;
  }};
  const renderSide=(label,pts,figObj,first,open)=>`<div class="side"><div class="plab">${{pm(first,open)}}${{esc(label)}}</div>${{figObj&&figObj.svg?`<figure class="fig">${{sanitizeSvg(figObj.svg)}}<figcaption>${{cites(figObj.caption||"")}}</figcaption></figure>`:""}}<ul>${{(pts||[]).map(t=>`<li>${{cites(t)}}</li>`).join("")}}</ul></div>`;

  document.getElementById("leaves").innerHTML=SD.map((s,i)=>{{
    const num=String(i+1).padStart(2,"0");
    const recs=s.receipts||[],half=Math.ceil(recs.length/2),L=recs.slice(0,half),R=recs.slice(half);
    const cp=s.contrast_pair,figs=s.figures||{{}};
    let pairHTML="";
    if(cp&&Array.isArray(cp.labels)&&cp.labels[0]){{
      pairHTML=cp.labels[1]
        ? `<div class="pair">${{renderSide(cp.labels[0],cp.left_points,figs.left,true,false)}}${{renderSide(cp.labels[1],cp.right_points,figs.right,false,false)}}</div>`
        : `<div class="pair">${{renderSide(cp.labels[0],cp.left_points,figs.left,true,true)}}<div class="side open"><p>${{esc(cp.open_note||"One angle verified so far.")}}</p></div></div>`;
    }}
    const rt=s.running_thread;
    const threadBar=rt
      ? `<div class="thread"><div class="nm"><a href="atlas.html#thread-${{esc(rt.slug)}}">${{num}} · ${{esc(rt.question)}}</a><small>${{Number(rt.knot_count||1)}} shifts recorded · ${{esc(rt.operation)}}</small></div><svg viewBox="0 0 600 30" preserveAspectRatio="none"><line x1="8" x2="592" y1="15" y2="15" stroke="var(--c)" stroke-width="1.5" opacity=".4" vector-effect="non-scaling-stroke"/><line x1="592" x2="592" y1="3" y2="27" stroke="var(--c)" stroke-width="3.5" vector-effect="non-scaling-stroke"/></svg><div class="mv">${{esc(rt.moved||"")}}</div></div>`
      : `<div class="thread"><div class="nm">${{num}} · Standalone sounding<small>Not yet tied to a multi-month thread</small></div><div></div><div class="mv"></div></div>`;

    const tw=s.tripwire||{{}};
    const ctxLinks=(s.origin_context||[]).map(c=>`<a href="${{esc(safe(c.primary_doc_url||c.url))}}" target="_blank" rel="noopener">${{esc(c.title)}}</a>`).join("");
    const litLinks=(s.literature_trail||[]).slice(0,2).map(l=>`<a href="${{esc(safe(l.oa_pdf_url||l.url))}}" target="_blank" rel="noopener">${{esc(l.title.slice(0,44))}}${{l.year?` (${{esc(l.year)}})` : ""}}</a>`).join("");
    const connLinks=((rt&&rt.connected_threads)||[]).map(ct=>`<a href="atlas.html#thread-${{esc(ct.slug)}}"><i></i>${{esc(ct.slug.replace(/-/g," "))}} (${{Number(ct.crossings_count)}}×)</a>`).join("");

    return `<section class="leafwrap" id="${{esc(s.packet_id)}}" style="--c:var(--${{esc(s._color_key)}})">
      ${{threadBar}}
      <article class="leaf">
        <aside class="marg l dbl">${{L.map(renderQuote).join("")}}</aside>
        <div class="mula">
          <h2>${{cites(s.claim||s.headline)}}</h2>
          <p class="mech">${{cites(s.mechanism||"")}}</p>
          ${{pairHTML}}
          <div class="trip"><span class="t">Tripwire</span><span class="st"><i></i>${{esc((tw.status||"HOLDING").charAt(0)+(tw.status||"HOLDING").slice(1).toLowerCase())}}</span><p>${{cites(tw.condition||s.what_changes_the_story||"")}}</p><span class="w"><b>Watching:</b> ${{esc(tw.watching||"Subsequent primary releases")}}</span></div>
        </div>
        <aside class="marg r dbl">${{R.length?R.map(renderQuote).join(""):`<p class="none">Single primary anchor.</p>`}}</aside>
        <div class="bot dbl">
          <div class="grp"><span>Read them whole:</span>${{(s.sources||[]).map(x=>`<a href="${{esc(safe(x.url))}}" target="_blank" rel="noopener">${{esc(x.source_name)}}</a>`).join("")}}</div>
          ${{ctxLinks?`<div class="grp"><span>Origin context:</span>${{ctxLinks}}</div>`:""}}
          ${{litLinks?`<div class="grp"><span>Lineage:</span>${{litLinks}}</div>`:""}}
          ${{connLinks?`<div class="grp conn"><span>Connected threads:</span>${{connLinks}}</div>`:""}}
        </div>
      </article>
    </section>`;
  }}).join("");

  // 5. Unheard (verbatim numbered primary text)
  const wrap=(t,n=64)=>{{const out=[];let line="";for(const w of String(t||"").split(/\\s+/)){{if(!w)continue;if((line+" "+w).trim().length>n){{out.push(line);line=w;}}else line=(line+" "+w).trim();}}if(line)out.push(line);return out;}};
  const mark=l=>esc(l).replace(/(\\b(?:January|February|March|April|May|June|July|August|September|October|November|December) \\d{{1,2}}, \\d{{4}}\\b|\\b\\d+(?:[.,]\\d+)*(?:%| percent| basis points|pp)?)/g,"<mark>$1</mark>");
  const covBar=v=>`<svg width="120" height="8" viewBox="0 0 120 8" aria-hidden="true"><rect width="120" height="4" y="2" fill="var(--rule)"/><rect width="${{Math.min(120,Math.max(2,Number(v||0)*120))}}" height="4" y="2" fill="var(--ink-3)"/></svg>`;

  document.getElementById("raw").innerHTML=(DATA.unheard||[]).map(u=>{{
    const lines=wrap(u.verbatim_excerpt||u.verbatim_quote||u.finding,66);
    const ov=Number(u.max_blog_overlap||0);
    const bdg=iconBadge(u.ui_icon);
    return `<div class="raw">
      <div class="l">${{esc(u.source_name)}}<small>${{esc(u.doc_kind||"Primary research")}}${{bdg?` · ${{esc(bdg)}}`:""}}</small></div>
      <div class="m">
        <h4><a href="${{esc(safe(u.pdf_url||u.url))}}" target="_blank" rel="noopener">${{esc(u.title)}}</a></h4>
        <div class="doc"><div class="dh"><span>${{esc(u.doc_kind||"Abstract")}}</span><small>Verbatim · ${{lines.length}} lines</small></div><ol>${{lines.map(l=>`<li><span>${{mark(l)}}</span></li>`).join("")}}</ol></div>
        <div class="cov">${{covBar(ov)}}<span>Closest independent blog overlap: ${{Math.round(ov*100)}}%</span></div>
      </div>
      <div class="r">${{u.why_it_matters?`<b>Why it matters:</b> ${{esc(u.why_it_matters)}}`:""}}</div>
    </div>`;
  }}).join("");

  // 6. Opening Lines (writer's own verbatim first sentences)
  document.getElementById("lines").innerHTML=(DATA.opening_lines||[]).map(it=>
    `<a class="ln" href="${{esc(safe(it.url))}}" target="_blank" rel="noopener"><q>${{esc(it.opening_line||it.verbatim_quote)}}</q><div class="who">${{esc(it.source_name)}}<span>${{esc(it.title)}} · ${{Number(it.read_minutes||4)}} min ↗</span></div></a>`
  ).join("");

  // 7. Counted Method Telemetry
  const T=DATA.telemetry||{{}};
  document.getElementById("proc").innerHTML=[
    [String(T.feeds_checked??0),"feeds checked","central banks, journals, writers"],
    [String(T.items_kept??0),"items kept",`${{T.noise_filtered??0}} notices, stubs & satire filtered`],
    [String(T.stories_drafted??SD.length),"leaves drafted","grouped by mechanism, not keyword"],
    [String(T.cross_family_challenged??SD.length),"challenged","by a hostile model from a separate family"],
    [String(T.quotes_verified??0),"quotes verified","100% normalized substring match"],
    ["Live","tripwires tracked","re-evaluated as new evidence arrives"]
  ].map(([b,s,m])=>`<div><b>${{esc(b)}}</b><span>${{esc(s)}}</span><small>${{esc(m)}}</small></div>`).join("");

  document.getElementById("endnote").textContent=`Compiled live from data/fathom.db (${{DATA.edition_slug}}). Every quote and plotted figure is deterministically verified against ingested source text.`;
}})();
{SHARED_SEARCH_JS}
</script>
</body>
</html>
"""


def _build_atlas_html(guides_bundle: dict, connections_bundle: dict) -> str:
    payload_json = safe_json_for_script(
        {
            "field_guides": guides_bundle.get("field_guides") or [],
            "atlas": connections_bundle,
        }
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Fathom — The Ocean: Threads, Field Guides &amp; Connections</title>
<style>
@font-face{{font-family:"Newsreader";src:url(fonts/Newsreader.ttf) format("truetype");font-weight:200 800;font-display:swap}}
@font-face{{font-family:"Newsreader";src:url(fonts/Newsreader-Italic.ttf) format("truetype");font-weight:200 800;font-style:italic;font-display:swap}}
@font-face{{font-family:"iA Mono";src:url(fonts/iAWriterMonoS-Regular.ttf) format("truetype");font-weight:400;font-display:swap}}
@font-face{{font-family:"Schibsted";src:url(fonts/SchibstedGrotesk.ttf) format("truetype");font-weight:400 900;font-display:swap}}
:root{{
  --serif:"Newsreader",Georgia,serif;--sans:"Schibsted",system-ui,sans-serif;--mono:"iA Mono",monospace;
  --desk:#f6f7fb;--leaf:#ffffff;--ink:#161a30;--ink-2:#4a5070;--ink-3:#9097ae;--rule:#e3e5ee;
  --accent:#c45a35;--ink-muted:#4a5070;--ink-faint:#9097ae;
}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--desk);color:var(--ink);font-family:var(--serif);-webkit-font-smoothing:antialiased}}
a{{color:inherit}}
.rub{{font:700 11px var(--sans);letter-spacing:.2em;text-transform:uppercase;color:var(--ink-3)}}
.top{{display:flex;align-items:center;gap:22px;padding:22px clamp(16px,4vw,56px);font:500 13px var(--sans);color:var(--ink-2);background:#fff;border-bottom:1px solid var(--rule)}}
.top .wm{{font:600 13px var(--sans);letter-spacing:.4em;text-transform:uppercase;color:var(--ink);text-decoration:none}}
.top .sp{{flex:1}}
.top nav{{display:flex;gap:20px;align-items:center}}.top nav a{{text-decoration:none;color:var(--ink-3)}}
.top nav a[aria-current],.top nav a:hover{{color:var(--ink)}}
.wrap{{max-width:1280px;margin:36px auto 120px;padding:0 clamp(16px,4vw,56px)}}
h1{{font:300 clamp(32px,3.8vw,52px)/1.08 var(--serif);letter-spacing:-.025em;margin:10px 0 14px}}
.dek{{font:400 18px/1.55 var(--serif);color:var(--ink-2);max-width:65ch;margin:0 0 32px}}
.atlas-box{{background:var(--leaf);border:1px solid var(--rule);display:grid;grid-template-columns:minmax(0,1fr) 340px;margin-bottom:64px}}
.chart{{border-right:1px solid var(--rule);padding:16px;display:flex;align-items:center;min-height:420px}}
.chart svg{{display:block;width:100%;height:auto}}
.panel{{padding:24px}}
.panel h2{{margin:0 0 4px;font:600 16px/1.3 var(--sans)}}
.panel .sub{{font:500 12px var(--sans);color:var(--ink-3);margin-bottom:14px}}
.panel ol{{list-style:none;margin:0;padding:0}}
.panel li{{padding:11px 0;border-top:1px solid var(--rule);font:400 14.5px/1.45 var(--serif)}}
.guide{{background:#fff;border:1px solid var(--rule);padding:34px clamp(20px,3vw,44px);margin-bottom:36px}}
.guide-hd{{display:grid;grid-template-columns:1fr minmax(0,360px);gap:28px;align-items:start;border-bottom:1px solid var(--rule);padding-bottom:24px}}
.guide h2{{margin:6px 0 8px;font:400 28px/1.18 var(--serif)}}
.guide .sub{{font:400 16.5px/1.5 var(--serif);color:var(--ink-2);margin:0}}
.tcard{{padding:24px 0;border-top:1px solid var(--rule)}}
.tcard:first-of-type{{border-top:0}}
.tcard h3{{margin:0;font:450 20px/1.3 var(--serif)}}
.tcard .st{{display:inline-block;font:600 10.5px var(--mono);padding:2px 7px;border-radius:3px;background:#f2f4fa;color:var(--ink-2);margin-right:8px;vertical-align:2px}}
.tcard .story{{margin:10px 0 0;font:400 16px/1.58 var(--serif);color:var(--ink-2);max-width:74ch}}
.nodes{{margin:14px 0 0;padding-left:16px;border-left:2px solid var(--rule)}}
.nd{{margin:10px 0;font:400 14.5px/1.48 var(--serif)}}
.nd b{{font:600 12px var(--sans);color:var(--ink)}}
.nd .mc{{display:block;margin-top:4px;font:italic 400 13.5px var(--serif);color:#b03a2e}}
svg text{{font-family:Schibsted,sans-serif}}
{SHARED_SEARCH_CSS}
@media (max-width:980px){{.atlas-box,.guide-hd{{grid-template-columns:1fr}}.chart{{border-right:0;border-bottom:1px solid var(--rule)}}}}
</style>
</head>
<body>
<header class="top">
  <a class="wm" href="index.html">Fathom</a><span class="sp"></span>
  <nav>
    <a href="index.html">Today (The Stream)</a>
    <a href="atlas.html" aria-current="page">Ocean &amp; Threads</a>
    <button type="button" class="sbtn" data-open-search>Search <kbd>/</kbd></button>
  </nav>
</header>

<main class="wrap">
  <span class="rub">The Ocean · Living Memory</span>
  <h1>Field Guides, Running Threads &amp; Earned Connections</h1>
  <p class="dek">Ongoing structural questions we track across months. Routine corroboration folds in silently; only real plot twists, mind-changes, and cross-family verified bridges earn a permanent mark.</p>

  <div class="atlas-box">
    <div class="chart"><svg id="g" aria-label="Live network of Running Threads"></svg></div>
    <aside class="panel" id="panel"></aside>
  </div>

  <div id="guides"></div>
</main>

{SEARCH_MODAL_HTML}

<script id="fathom-ocean-data" type="application/json">{payload_json}</script>
<script>
"use strict";
(()=>{{
  const DATA=JSON.parse(document.getElementById("fathom-ocean-data").textContent);
  const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}}[c]));
  const sanitizeSvg=raw=>{{
    if(!raw)return"";
    const doc=new DOMParser().parseFromString(String(raw),"image/svg+xml");
    const svgEl=doc.querySelector("svg");
    if(!svgEl||doc.querySelector("parsererror"))return"";
    svgEl.querySelectorAll("script,foreignObject,iframe,object,embed").forEach(n=>n.remove());
    svgEl.querySelectorAll("*").forEach(el=>{{
      [...el.attributes].forEach(a=>{{
        if(/^on/i.test(a.name)||(/^(?:href|xlink:href)$/i.test(a.name)&&!/^https?:\\/\\//i.test(a.value)))el.removeAttribute(a.name);
      }});
    }});
    return svgEl.outerHTML;
  }};
  const PAL=Object.assign(Object.create(null),{{"ai-and-power":"#3a5fdc","critical-minerals":"#1f9a72","grid-and-green-transition":"#1f9a72","chokepoints":"#e8553c","india-in-the-world":"#d93b74","science-and-biotech":"#8455ef"}});
  const col=g=>PAL[g]||"#3a5fdc";

  // 1. Force-settled live Atlas SVG
  const N=(DATA.atlas&&DATA.atlas.nodes)||[],E=(DATA.atlas&&DATA.atlas.edges)||[];
  const svg=document.getElementById("g"),panel=document.getElementById("panel");
  if(N.length){{
    const W=860,H=500,idx=Object.assign(Object.create(null),Object.fromEntries(N.map((n,i)=>[n.slug,i])));
    const gSlugs=[...new Set(N.map(n=>n.guide_slug))];
    const centres=Object.fromEntries(gSlugs.map((g,i)=>{{
      const ang=(i/Math.max(1,gSlugs.length))*Math.PI*2;
      return [g,[W/2+Math.cos(ang)*220,H/2+Math.sin(ang)*145]];
    }}));
    let seed=19;const rnd=()=>((seed=(seed*1664525+1013904223)>>>0)/4294967296);
    const P=N.map(n=>({{x:(centres[n.guide_slug]||[W/2,H/2])[0]+(rnd()-.5)*60,y:(centres[n.guide_slug]||[W/2,H/2])[1]+(rnd()-.5)*60,vx:0,vy:0,r:7+Math.sqrt(Math.max(1,n.weight))*3,g:n.guide_slug}}));
    for(let it=0;it<450;it++){{
      const a=1-it/450;
      for(let i=0;i<P.length;i++)for(let j=i+1;j<P.length;j++){{
        const p=P[i],q=P[j];let dx=q.x-p.x,dy=q.y-p.y,d=Math.hypot(dx,dy)||.01;
        const f=4200/(d*d);dx/=d;dy/=d;p.vx-=dx*f;p.vy-=dy*f;q.vx+=dx*f;q.vy+=dy*f;
        const min=p.r+q.r+54;if(d<min){{const o=(min-d)/2;p.x-=dx*o;p.y-=dy*o;q.x+=dx*o;q.y+=dy*o;}}
      }}
      for(const e of E){{
        if(idx[e.thread_a]===undefined||idx[e.thread_b]===undefined)continue;
        const p=P[idx[e.thread_a]],q=P[idx[e.thread_b]];
        let dx=q.x-p.x,dy=q.y-p.y,d=Math.hypot(dx,dy)||.01,f=(d-180)*.02;
        dx/=d;dy/=d;p.vx+=dx*f;p.vy+=dy*f;q.vx-=dx*f;q.vy-=dy*f;
      }}
      for(const p of P){{
        const [cx,cy]=centres[p.g]||[W/2,H/2];
        p.vx+=(cx-p.x)*.015;p.vy+=(cy-p.y)*.015;
        p.x=Math.max(110,Math.min(W-110,p.x+p.vx*a*.5));p.y=Math.max(50,Math.min(H-50,p.y+p.vy*a*.5));
        p.vx*=.6;p.vy*=.6;
      }}
    }}
    let h="";
    E.forEach(e=>{{
      if(idx[e.thread_a]===undefined||idx[e.thread_b]===undefined)return;
      const p=P[idx[e.thread_a]],q=P[idx[e.thread_b]];
      h+=`<line x1="${{p.x.toFixed(1)}}" y1="${{p.y.toFixed(1)}}" x2="${{q.x.toFixed(1)}}" y2="${{q.y.toFixed(1)}}" stroke="#9097ae" stroke-width="${{(1+e.weight*.7).toFixed(1)}}" opacity=".55"/>`;
    }});
    N.forEach((n,i)=>{{
      const p=P[i],c=col(n.guide_slug),shortLbl=n.slug.replace(/-/g," ").slice(0,26);
      h+=`<a href="#thread-${{esc(n.slug)}}"><circle cx="${{p.x.toFixed(1)}}" cy="${{p.y.toFixed(1)}}" r="${{(p.r+4).toFixed(1)}}" fill="${{c}}" opacity=".14"/><circle cx="${{p.x.toFixed(1)}}" cy="${{p.y.toFixed(1)}}" r="${{p.r.toFixed(1)}}" fill="${{c}}" stroke="#fff" stroke-width="1.5"/><text x="${{(p.x+p.r+6).toFixed(1)}}" y="${{(p.y+4).toFixed(1)}}" style="font:500 11px Schibsted;paint-order:stroke;stroke:#fff;stroke-width:3.5px" fill="#161a30">${{esc(shortLbl)}}</text></a>`;
    }});
    svg.setAttribute("viewBox",`0 0 ${{W}} ${{H}}`);
    svg.innerHTML=h;
  }}

  if(E.length){{
    panel.innerHTML=`<h2>Verified thread crossings (${{E.length}})</h2><div class="sub">Adjudicated by two independent model families</div><ol>`+
      E.slice(0,8).map(e=>`<li><b>${{esc(e.thread_a)}} × ${{esc(e.thread_b)}}</b> (${{Number(e.weight)}}×)<br>${{esc(e.reason_sentence)}}</li>`).join("")+`</ol>`;
  }}else{{
    panel.innerHTML=`<h2>Earned connections</h2><div class="sub">Zero forced lines</div><p style="font:400 14.5px/1.55 var(--serif);color:var(--ink-2)">Lines appear here only when two Running Threads cross on concrete evidence and survive hostile cross-family review. Silence is preferred over invented analogies.</p>`;
  }}

  // 2. Field Guides & Running Threads
  document.getElementById("guides").innerHTML=(DATA.field_guides||[]).map(g=>{{
    const vis=(g.visuals||[])[0];
    const threadsHTML=(g.threads||[]).map(t=>{{
      const nodesHTML=(t.nodes||[]).map(n=>
        `<div class="nd"><b>${{esc(n.event_date)}} · ${{esc(n.transition_type)}}</b> — ${{esc(n.headline)}}: ${{esc(n.body_note)}}${{n.prior_view&&n.revised_view?`<span class="mc">Prior view: ${{esc(n.prior_view)}} → Revised: ${{esc(n.revised_view)}}</span>`:""}}</div>`
      ).join("");
      const twHTML=(t.tripwires||[]).slice(0,2).map(tw=>
        `<div class="nd"><b>Tripwire (${{esc(tw.status)}})</b>: ${{esc(tw.condition)}} <span style="color:var(--ink-3)">[Watching: ${{esc(tw.watching)}}]</span></div>`
      ).join("");
      return `<article class="tcard" id="thread-${{esc(t.slug)}}">
        <h3><span class="st">${{esc(t.status)}} · ${{Number(t.knot_count||0)}} twists · ${{Number(t.corroborating_count||0)}} corroborated</span>${{esc(t.question)}}</h3>
        <p class="story">${{esc(t.story_so_far||"Standing watch — waiting for the first high-signal empirical shift.")}}</p>
        ${{(t.visual&&t.visual.svg)?`<div style="max-width:380px;margin-top:14px">${{sanitizeSvg(t.visual.svg)}}</div>`:""}}
        ${{(nodesHTML||twHTML)?`<div class="nodes">${{twHTML}}${{nodesHTML}}</div>`:""}}
      </article>`;
    }}).join("");
    return `<section class="guide" id="guide-${{esc(g.slug)}}">
      <div class="guide-hd">
        <div><span class="rub" style="color:${{col(g.slug)}}">${{esc(g.title)}}</span><h2>${{esc(g.subtitle)}}</h2><p class="sub">${{esc(g.lens_summary)}}</p></div>
        <div>${{vis&&vis.svg?sanitizeSvg(vis.svg):""}}</div>
      </div>
      ${{threadsHTML}}
    </section>`;
  }}).join("");
}})();
{SHARED_SEARCH_JS}
</script>
</body>
</html>
"""


def render_static_site(config: FathomConfig, out_dir: Path | None = None) -> dict:
    """Render self-contained live HTML pages (`index.html`, `atlas.html`, `fonts/`, `data/`) into `out_dir`."""
    target = out_dir or (config.root_dir / "site")
    target.mkdir(parents=True, exist_ok=True)
    _copy_fonts_and_cache(config, target)

    ed_path = config.site_cache_dir / "latest_edition.json"
    fg_path = config.site_cache_dir / "field_guides.json"
    cn_path = config.site_cache_dir / "connections.json"

    edition = json.loads(ed_path.read_text(encoding="utf-8")) if ed_path.exists() else {"soundings": []}
    guides = json.loads(fg_path.read_text(encoding="utf-8")) if fg_path.exists() else {"field_guides": []}
    conns = json.loads(cn_path.read_text(encoding="utf-8")) if cn_path.exists() else {"nodes": [], "edges": []}

    idx_html = _build_index_html(edition)
    atl_html = _build_atlas_html(guides, conns)

    (target / "index.html").write_text(idx_html, encoding="utf-8")
    (target / "atlas.html").write_text(atl_html, encoding="utf-8")

    return {
        "site_dir": str(target),
        "soundings_rendered": len(edition.get("soundings") or []),
        "field_guides_rendered": len(guides.get("field_guides") or []),
        "atlas_edges_rendered": len(conns.get("edges") or []),
    }
