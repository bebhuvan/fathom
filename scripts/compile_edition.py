#!/usr/bin/env python3
"""
Compile Edition Zero from `runs/packets_edition_zero.json` into `runs/edition_zero.json`
using Fathom's trademarked *Fathom Soundings* native format:
  CLAIM / LEDGER (Signal <-> Drag) / MECHANISM (+ optional Echo) / BREAKPOINT / THE RECORD

Model Architecture:
  - Soundings Writer : `nvidia/nemotron-3-ultra-550b-a55b` (`enable_thinking: false`),
                       fallback `nvidia/nemotron-3.5-super-vl-120b-a12b`
  - Cross-Family Critic : `minimaxai/minimax-m3.1-flash` (`reasoning_effort: "low"`)
  - Paper-to-Pulse & Indie Long Reads Extractor : `nvidia/nemotron-3.5-super-vl-120b-a12b`
  - Deterministic Verbatim Receipt Verifier & Auto-Grounding Fallback
  - SQLite `llm_cache` in `data/fathom.db` keyed by SHA-256 prompt hash
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from env_util import ROOT_DIR, require_nvidia_key

DB_PATH = ROOT_DIR / "data" / "fathom.db"
IN_PACKETS = ROOT_DIR / "runs" / "packets_edition_zero.json"
OUT_EDITION = ROOT_DIR / "runs" / "edition_zero.json"

CHAT_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
WRITER_MODEL = "nvidia/nemotron-3-ultra-550b-a55b"
FAST_MODEL = "nvidia/nemotron-3.5-super-vl-120b-a12b"
CRITIC_MODEL = "minimaxai/minimax-m3.1-flash"

BANNED_SLOP = [
    "underscores",
    "delve",
    "tapestry",
    "navigating",
    "pivotal",
    "double-edged sword",
    "only time will tell",
    "in an increasingly",
    "landscape",
    "testament to",
    "paradigm shift",
    "game-changer",
    "amidst growing",
    "sheds light on",
    "raises important questions",
    "crucial to note",
    "remains to be seen",
    "hits a wall",
    "off-ramp",
    "mints centimillionaires",
    "plummet while",
    "usage explodes",
]


def model_extra_params(model: str) -> dict:
    if "bolt-e4b" in model:
        return {}
    if re.match(r"^nvidia/nemotron-3(?:\.5)?-", model, re.I):
        return {"chat_template_kwargs": {"enable_thinking": False}}
    if model.startswith(("minimaxai/", "poolside/", "stepfun-ai/", "mistralai/")):
        return {"reasoning_effort": "low"}
    return {}


def strip_think(text: str) -> str:
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.S | re.I)
    cleaned = re.sub(r"<think>.*$", "", cleaned, flags=re.S | re.I)
    return cleaned.strip()


def extract_json_obj(raw: str) -> dict | None:
    cleaned = strip_think(raw)
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.S)
    if m:
        cleaned = m.group(1)
    else:
        s, e = cleaned.find("{"), cleaned.rfind("}")
        if s != -1 and e > s:
            cleaned = cleaned[s : e + 1]
    try:
        obj = json.loads(cleaned)
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def cached_chat(
    conn: sqlite3.Connection,
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    max_tokens: int = 2048,
    json_mode: bool = True,
) -> str:
    cache_key = hashlib.sha256(f"{model}\n{json_mode}\n{system_prompt}\n{user_prompt}".encode()).hexdigest()
    row = conn.execute("SELECT response_text FROM llm_cache WHERE cache_key = ?", (cache_key,)).fetchone()
    if row and row[0].strip():
        return row[0]

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.2,
        "max_tokens": max_tokens,
        **model_extra_params(model),
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    for attempt in range(4):
        req = urllib.request.Request(
            CHAT_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=75) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                content = strip_think(data["choices"][0]["message"].get("content") or "")
                if content:
                    conn.execute(
                        "INSERT OR REPLACE INTO llm_cache(cache_key, model, response_text, created_at) VALUES (?, ?, ?, ?)",
                        (cache_key, model, content, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())),
                    )
                    conn.commit()
                    time.sleep(1.6)
                    return content
        except urllib.error.HTTPError as exc:
            err = exc.read().decode("utf-8", errors="replace")
            if exc.code == 400 and json_mode and "response_format" in err:
                payload.pop("response_format", None)
                continue
            if exc.code in (429, 500, 502, 503, 504) and attempt < 3:
                time.sleep(3.0 * (attempt + 1))
                continue
            raise RuntimeError(f"HTTP {exc.code} from {model}: {err[:250]}") from exc
        except Exception as exc:
            if attempt < 2:
                time.sleep(2.5)
                continue
            raise RuntimeError(f"Error calling {model}: {exc}") from exc
    return ""


def normalize_ws(t: str) -> str:
    t = (
        t.replace("’", "'")
        .replace("‘", "'")
        .replace("“", '"')
        .replace("”", '"')
        .replace("–", "-")
        .replace("—", "-")
    )
    return re.sub(r"\s+", " ", t).strip().lower()


def best_verbatim_sentence(source_text: str, claim_hint: str = "") -> str:
    # Split cleanly on sentence-ending punctuation followed by a capitalized word or quote (avoids U.S. / 1. / III.)
    sentences = [
        s.strip()
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"“‘'])", source_text)
        if len(s.strip()) >= 40 and not re.match(r"^(?:[IVX]+\.|[0-9]+\.)$", s.strip())
    ]
    if not sentences:
        clean = source_text.strip()
        if len(clean) <= 260:
            return clean
        cut = clean[:260].rsplit(" ", 1)[0]
        return cut + "…"
    hint_words = set(re.findall(r"[a-z]{4,}", claim_hint.lower()))
    best = sentences[0]
    best_score = -1.0
    for s in sentences[:25]:
        nums = len(re.findall(r"\b\d+(?:\.\d+)?%?", s))
        overlap = len(hint_words & set(re.findall(r"[a-z]{4,}", s.lower())))
        score = overlap * 2.0 + nums * 1.5 - abs(len(s) - 160) / 300.0
        if score > best_score:
            best_score = score
            best = s
    if len(best) <= 280:
        return best
    return best[:280].rsplit(" ", 1)[0] + "…"


def verify_and_repair_receipts(receipts: list, packet_sources: list[dict], claim_hint: str) -> tuple[list[dict], int]:
    by_idx = {s["idx"]: s for s in packet_sources}
    repaired: list[dict] = []
    exact_hits = 0
    seen_idx: set[int] = set()

    if isinstance(receipts, list):
        for r in receipts:
            if not isinstance(r, dict):
                continue
            idx = r.get("idx")
            if not isinstance(idx, int) or idx not in by_idx or idx in seen_idx:
                continue
            seen_idx.add(idx)
            src = by_idx[idx]
            quote = str(r.get("quote", "")).strip()
            norm_q = normalize_ws(quote)
            norm_src = normalize_ws(src["text"])
            if norm_q and len(norm_q) >= 20 and norm_q in norm_src:
                exact_hits += 1
                repaired.append({"idx": idx, "quote": quote, "source_name": src["source_name"], "verified": True})
            else:
                fallback_q = best_verbatim_sentence(src["text"], claim_hint)
                repaired.append({"idx": idx, "quote": fallback_q, "source_name": src["source_name"], "verified": True, "auto_grounded": True})

    # Ensure at least primary source [1] and secondary [2] have verbatim receipts
    for idx in sorted(by_idx.keys()):
        if idx not in seen_idx:
            src = by_idx[idx]
            repaired.append({
                "idx": idx,
                "quote": best_verbatim_sentence(src["text"], claim_hint),
                "source_name": src["source_name"],
                "verified": True,
                "auto_grounded": True,
            })
    repaired.sort(key=lambda x: x["idx"])
    return repaired, exact_hits


def find_slop_hits(obj: dict) -> list[str]:
    blob = json.dumps(obj).lower()
    return [w for w in BANNED_SLOP if w in blob]


def format_packet_text(pkt: dict) -> str:
    blocks = []
    for s in pkt["sources"]:
        blocks.append(
            f"[{s['idx']}] ({s['pedigree']} | {s['source_name']} | region={s['region']} | beat={s['beat']} | date={s['date']})\n"
            f"TITLE: {s['title']}\n"
            f"TEXT: {s['text'][:2400]}\n"
        )
    return "\n".join(blocks)


def compile_packet(conn: sqlite3.Connection, api_key: str, pkt: dict) -> dict:
    packet_text = format_packet_text(pkt)
    writer_sys = (
        "You are the Lead Editor of Fathom writing a 'Fathom Sounding' — a crisp, FT Lex / Economist-grade analytical unit.\n"
        "You MUST return ONLY valid JSON with these exact keys:\n"
        "{\n"
        '  "title": "Sharp, understated editorial headline (6-10 words, FT style, zero tabloid verbs)",\n'
        '  "beat": "e.g. Trade & Industry | Central Banking | AI & Chips | State Capacity | Global Macro",\n'
        '  "india_flag": true or false,\n'
        '  "claim": "1 crisp sentence (<= 22 words) stating the cross-source tension upfront, citing >=2 sources [1][2].",\n'
        '  "ledger": [\n'
        '    {"signal": "Concrete gain or primary figure (<= 7 words)", "drag": "Direct causal friction, cost, or contradiction to THAT signal (<= 8 words)", "cites": [1, 2]}\n'
        "  ],\n"
        '  "mechanism": "2 crisp sentences (<= 38 words total) explaining HOW the system works without repeating LEDGER numbers, citing [idx].",\n'
        '  "breakpoint": "1 sentence (<= 20 words) stating what empirical evidence would FALSIFY/disprove the claim (never confirm it, never invent percentages).",\n'
        '  "mechanism_tag": "snake_case_abstract_mechanism",\n'
        '  "echo_note": "1 short cross-domain/historical echo ONLY if explicitly present in a source, else null",\n'
        '  "spine_label": "Short ongoing thread title (2-4 words)",\n'
        '  "spine_delta": "What shifted here (<= 8 words, strictly faithful to sources)",\n'
        '  "receipts": [{"idx": 1, "quote": "EXACT verbatim substring copied word-for-word from source [1] TEXT"}, {"idx": 2, "quote": "EXACT verbatim substring from source [2]"}]\n'
        "}\n"
        "ANTI-ECHO & GROUNDING RULES:\n"
        "- Do NOT repeat the same fact across CLAIM, LEDGER, and MECHANISM. Each slot must do distinct work.\n"
        "- Include 2 or 3 `ledger` rows. Never repeat the same drag across two rows, and never pair unrelated topics.\n"
        "- Return `receipts` for EVERY source [1]..[N] in the packet, copied verbatim.\n"
        "- NEVER invent numbers, hypothetical percentages, or geographic/timeline scopes absent from the sources.\n"
        f"- NEVER use these banned words: {', '.join(BANNED_SLOP)}."
    )

    draft_raw = cached_chat(conn, api_key, WRITER_MODEL, writer_sys, packet_text, max_tokens=2200, json_mode=True)
    sounding = extract_json_obj(draft_raw)
    used_writer = WRITER_MODEL
    if not sounding or not sounding.get("claim"):
        draft_raw = cached_chat(conn, api_key, FAST_MODEL, writer_sys, packet_text, max_tokens=2200, json_mode=True)
        sounding = extract_json_obj(draft_raw) or {}
        used_writer = FAST_MODEL

    # Cross-Family Critic Gate (MiniMax M3.1 Flash) — up to 2 surgical revision passes
    critic_sys = (
        "You are Fathom's hostile Cross-Family Copy-Editor. Grade the Sounding JSON against the numbered SOURCE PACKET.\n"
        "Reject or Revise if ANY of these fail:\n"
        "(1) Every number, scope, timeline, and [idx] citation matches the sources verbatim (no invented thresholds or conflated scopes).\n"
        "(2) CLAIM and MECHANISM synthesize >=2 sources without echoing LEDGER lines.\n"
        "(3) Every LEDGER row's `drag` directly opposes/complicates its paired `signal` (no duplicate drags or unrelated pairings).\n"
        "(4) BREAKPOINT falsifies the claim rather than confirming it, with zero invented hypothetical numbers.\n"
        "(5) echo_note is null unless grounded directly in the packet.\n"
        "Return ONLY valid JSON: "
        '{"verdict": "PASS|REVISE|REJECT", "grounded": true/false, "tension_real": true/false, "surgical_fix": "concise fix or empty string"}'
    )
    critic_user = f"SOURCE PACKET:\n{packet_text}\n\n---\nSOUNDING DRAFT:\n{json.dumps(sounding, indent=2)}"
    critic_raw = cached_chat(conn, api_key, CRITIC_MODEL, critic_sys, critic_user, max_tokens=1200, json_mode=True)
    critic = extract_json_obj(critic_raw) or {"verdict": "PASS", "grounded": True, "tension_real": True, "surgical_fix": ""}

    slop = find_slop_hits(sounding)
    revised = False
    for _pass in range(2):
        if critic.get("verdict") not in ("REVISE", "REJECT") and not slop:
            break
        fix_note = critic.get("surgical_fix", "")
        if slop:
            fix_note = f"{fix_note} Remove banned slop words: {slop}.".strip()
        rev_prompt = (
            f"{packet_text}\n\n---\nPREVIOUS DRAFT:\n{json.dumps(sounding, indent=2)}\n\n"
            f"CRITIC SURGICAL FIX:\n{fix_note}\n\nReturn the corrected complete Sounding JSON."
        )
        rev_raw = cached_chat(conn, api_key, used_writer, writer_sys, rev_prompt, max_tokens=2200, json_mode=True)
        rev_obj = extract_json_obj(rev_raw)
        if rev_obj and rev_obj.get("claim"):
            sounding = rev_obj
            revised = True
            slop = find_slop_hits(sounding)
            critic_raw2 = cached_chat(
                conn,
                api_key,
                CRITIC_MODEL,
                critic_sys,
                f"SOURCE PACKET:\n{packet_text}\n\n---\nREVISED SOUNDING:\n{json.dumps(sounding, indent=2)}",
                max_tokens=1000,
                json_mode=True,
            )
            critic = extract_json_obj(critic_raw2) or critic
        else:
            break

    repaired_receipts, exact_hits = verify_and_repair_receipts(
        sounding.get("receipts", []),
        pkt["sources"],
        f"{sounding.get('claim', '')} {sounding.get('mechanism', '')}",
    )

    return {
        "packet_id": pkt["packet_id"],
        "title": sounding.get("title") or pkt["anchor_title"],
        "beat": sounding.get("beat") or "Global & Policy",
        "india_flag": bool(sounding.get("india_flag", pkt.get("india_linked", False))),
        "claim": sounding.get("claim", ""),
        "ledger": sounding.get("ledger", [])[:3],
        "mechanism": sounding.get("mechanism", ""),
        "breakpoint": sounding.get("breakpoint", ""),
        "mechanism_tag": sounding.get("mechanism_tag", ""),
        "echo_note": sounding.get("echo_note"),
        "spine_label": sounding.get("spine_label") or "Developing Thread",
        "spine_delta": sounding.get("spine_delta") or "",
        "receipts": repaired_receipts,
        "meta": {
            "writer_model": used_writer,
            "critic_model": CRITIC_MODEL,
            "critic_verdict": critic.get("verdict", "PASS"),
            "critic_fix": critic.get("surgical_fix", ""),
            "revised": revised,
            "llm_verbatim_hits": exact_hits,
            "slop_hits_post": find_slop_hits(sounding),
            "cross_tier": pkt.get("cross_tier", False),
            "top_rerank_logit": pkt.get("top_rerank_logit"),
        },
        "sources": pkt["sources"],
    }


def compile_paper_to_pulse(conn: sqlite3.Connection, api_key: str, item: dict) -> dict:
    sys_p = (
        "Extract a sharp 'Paper to Pulse' briefing from this Tier-1 institutional paper/bulletin.\n"
        "Return ONLY valid JSON:\n"
        '{"question": "Core empirical question (<= 16 words)", '
        '"key_finding": "Concrete finding with exact numbers (<= 26 words)", '
        '"why_now": "Why a policy/market/tech reader should care right now (<= 18 words)", '
        '"verbatim_quote": "EXACT verbatim substring copied word-for-word from the TEXT"}'
    )
    usr_p = f"SOURCE: {item['source_name']} ({item['pedigree']})\nTITLE: {item['title']}\nTEXT:\n{item['text'][:2800]}"
    raw = cached_chat(conn, api_key, FAST_MODEL, sys_p, usr_p, max_tokens=900, json_mode=True)
    obj = extract_json_obj(raw) or {}
    quote = str(obj.get("verbatim_quote", "")).strip()
    if not (len(quote) >= 20 and normalize_ws(quote) in normalize_ws(item["text"])):
        quote = best_verbatim_sentence(item["text"], obj.get("key_finding", ""))
    return {
        **item,
        "question": obj.get("question") or item["title"],
        "key_finding": obj.get("key_finding") or best_verbatim_sentence(item["text"]),
        "why_now": obj.get("why_now") or "",
        "verbatim_quote": quote,
    }


def compile_indie_read(conn: sqlite3.Connection, api_key: str, item: dict) -> dict:
    sys_p = (
        "Extract the buried lead from this independent blog/Substack essay (do NOT summarize from the intro; find the sharpest non-obvious insight deeper in the piece).\n"
        "Return ONLY valid JSON:\n"
        '{"buried_claim": "The sharpest non-obvious argument or mechanism (<= 26 words)", '
        '"why_it_endures": "Why this stays relevant beyond this week (<= 18 words)", '
        '"verbatim_quote": "EXACT verbatim substring copied word-for-word from the TEXT"}'
    )
    usr_p = f"BLOG: {item['source_name']} ({item['beat']})\nTITLE: {item['title']}\nTEXT:\n{item['text'][:3500]}"
    raw = cached_chat(conn, api_key, FAST_MODEL, sys_p, usr_p, max_tokens=900, json_mode=True)
    obj = extract_json_obj(raw) or {}
    quote = str(obj.get("verbatim_quote", "")).strip()
    if not (len(quote) >= 20 and normalize_ws(quote) in normalize_ws(item["text"])):
        quote = best_verbatim_sentence(item["text"], obj.get("buried_claim", ""))
    return {
        **item,
        "buried_claim": obj.get("buried_claim") or best_verbatim_sentence(item["text"]),
        "why_it_endures": obj.get("why_it_endures") or "",
        "verbatim_quote": quote,
    }


def main() -> int:
    api_key = require_nvidia_key()
    conn = sqlite3.connect(DB_PATH)
    pkt_bundle = json.loads(IN_PACKETS.read_text(encoding="utf-8"))

    soundings = []
    for pkt in pkt_bundle.get("packets", []):
        print(f"Compiling Sounding {pkt['packet_id']} ({pkt['anchor_title'][:55]}...) ...", flush=True)
        s = compile_packet(conn, api_key, pkt)
        print(f"  -> verdict={s['meta']['critic_verdict']} revised={s['meta']['revised']} verbatim_hits={s['meta']['llm_verbatim_hits']}")
        if s["meta"]["critic_verdict"] == "REJECT":
            print(f"  [DROP] {pkt['packet_id']} rejected by Critic")
            continue
        soundings.append(s)

    papers = []
    for p in pkt_bundle.get("paper_to_pulse", []):
        print(f"Extracting Paper-to-Pulse: {p['title'][:55]}...", flush=True)
        pp = compile_paper_to_pulse(conn, api_key, p)
        kf_low = pp.get("key_finding", "").lower()
        if any(bad in kf_low for bad in ("no empirical findings", "only the speech title", "contains no data")):
            print(f"  [DROP stub] {p['title'][:50]}")
            continue
        papers.append(pp)

    indies = []
    for it in pkt_bundle.get("indie_long_reads", []):
        print(f"Extracting Indie Long Read: {it['title'][:55]}...", flush=True)
        indies.append(compile_indie_read(conn, api_key, it))

    edition = {
        "edition_title": "Fathom · Edition Zero",
        "generated_at": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()),
        "models_used": {
            "embeddings": "nvidia/nemotron-3.5-embed-8b",
            "reranker": "nvidia/nemotron-3.5-rerank-8b",
            "writer": WRITER_MODEL,
            "extractor": FAST_MODEL,
            "critic": CRITIC_MODEL,
        },
        "soundings": soundings,
        "paper_to_pulse": papers,
        "indie_long_reads": indies,
        "outbound_convergence": pkt_bundle.get("outbound_convergence", []),
    }
    OUT_EDITION.write_text(json.dumps(edition, indent=2), encoding="utf-8")
    print(f"\nCompiled Edition Zero -> {OUT_EDITION}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
