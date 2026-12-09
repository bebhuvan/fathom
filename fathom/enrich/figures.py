"""
Quote-Verified Figure Spec Validator & Zero-JS v11 SVG Gloss Renderer (`fathom/enrich/figures.py`).

Hardened against adversarial numeric edge cases:
  - Rejects `NaN` / `Inf` cleanly (`math.isfinite`).
  - Preserves sign integrity (`+2.5` NEVER matches `"-2.5%"` or `"−2.5%"`; `-2.5` requires explicit `-` / `−`).
  - Strips ONLY thousands-grouping commas (`1,000` -> `1000`), NEVER European decimal commas (`2,5%` != `25%`).
  - Strips `[idx]` citations and matched 4-digit year labels before checking numeric values so `"2023"` or `"[2]"`
    cannot satisfy a value check.
"""

from __future__ import annotations

import html
import math
import re


def _format_decimal_exact(abs_val: float) -> str:
    if abs(abs_val - round(abs_val)) < 1e-6:
        return str(int(round(abs_val)))
    s = f"{abs_val:.6f}".rstrip("0").rstrip(".")
    return s


def _prepare_quote_for_number_matching(text: str, strip_years: list[str] | None = None) -> str:
    # Normalize Unicode minus U+2212 -> ASCII `-`
    cleaned = (text or "").replace("−", "-")
    # Remove inline citation brackets like `[1]`, `[1, 2]`
    cleaned = re.sub(r"\[\d+(?:\s*,\s*\d+)*\]", " ", cleaned)
    # Remove only thousands-grouping commas (`12,345` -> `12345`), preserving European decimals (`2,5%`)
    cleaned = re.sub(r"(?<=\d),(?=\d{3}\b)", "", cleaned)
    for yr in strip_years or []:
        if re.fullmatch(r"(?:19|20)\d{2}", yr):
            cleaned = re.sub(rf"(?<![\d.]){re.escape(yr)}(?![\d.])", " ", cleaned)
    return cleaned


def _count_number_occurrences(val: float, prepared_text: str) -> int:
    if not prepared_text or not math.isfinite(val):
        return 0
    abs_str = _format_decimal_exact(abs(val))
    if "." in abs_str:
        num_pat = rf"{re.escape(abs_str)}0*"
    else:
        num_pat = rf"{re.escape(abs_str)}(?:\.0+)?"

    if val < 0:
        pat = rf"(?<![\d.])-(?:\s*\$?)?{num_pat}(?![\d.,]\d)"
    else:
        pat = rf"(?<![\d.,\-])(?<!-\s)(?<!-\$){num_pat}(?![\d.,]\d)"
    return len(re.findall(pat, prepared_text))


def _number_appears_in_text(val: float, prepared_text: str) -> bool:
    return _count_number_occurrences(val, prepared_text) > 0


def verify_and_render_figure(
    fig_spec: dict,
    verified_quotes_by_idx: dict[int, str],
    sources_by_idx: dict[int, dict],
    width: int = 290,
    *,
    full_texts_by_idx: dict[int, str] | None = None,
) -> dict | None:
    if not isinstance(fig_spec, dict):
        return None
    side = str(fig_spec.get("side") or "left").lower()
    if side not in ("left", "right"):
        side = "left"
    kind = str(fig_spec.get("kind") or "").lower()
    if kind not in ("trend", "bar_compare", "range"):
        return None

    try:
        src_idx = int(fig_spec.get("source_idx") or 1)
    except (TypeError, ValueError):
        return None

    quote_txt = verified_quotes_by_idx.get(src_idx, "")
    src_obj = sources_by_idx.get(src_idx)
    if not src_obj or not quote_txt:
        return None

    raw_pts = fig_spec.get("points")
    if not isinstance(raw_pts, list) or not raw_pts:
        return None

    unit = str(fig_spec.get("unit") or "").strip()[:12]
    title = str(fig_spec.get("title") or "").strip()[:72]
    unknown_note = str(fig_spec.get("unknown_note") or "").strip()[:64]
    if not title:
        return None

    year_labels = [
        str(pt.get("label") or pt.get("period") or "").strip()
        for pt in raw_pts[:5]
        if isinstance(pt, dict) and re.fullmatch(r"(?:19|20)\d{2}", str(pt.get("label") or pt.get("period") or "").strip())
    ]
    is_full_open = str(src_obj.get("access_state") or "") in ("OPEN_FULL_PDF", "OPEN_FULL_TEXT")
    full_src_txt = f"{quote_txt} {src_obj.get('clean_text', '')}"
    if is_full_open and full_texts_by_idx is not None and full_texts_by_idx.get(src_idx):
        evidence_haystack = str(full_texts_by_idx[src_idx])
        if quote_txt.strip() and quote_txt.strip()[:40].lower() not in evidence_haystack.lower():
            evidence_haystack = f"{quote_txt}\n{evidence_haystack}"
    else:
        evidence_haystack = quote_txt
    for yr in year_labels:
        if yr not in full_src_txt and yr not in evidence_haystack:
            return None

    prepared_quote = _prepare_quote_for_number_matching(evidence_haystack, strip_years=year_labels)

    clean_pts: list[dict] = []
    for pt in raw_pts[:5]:
        if not isinstance(pt, dict):
            return None
        lbl = str(pt.get("label") or pt.get("period") or "").strip()[:26]
        try:
            val = float(pt["value"])
        except (KeyError, TypeError, ValueError):
            return None
        if not math.isfinite(val) or not _number_appears_in_text(val, prepared_quote):
            return None

        high_val: float | None = None
        if pt.get("high") is not None:
            try:
                high_val = float(pt["high"])
            except (TypeError, ValueError):
                return None
            if not math.isfinite(high_val) or not _number_appears_in_text(high_val, prepared_quote):
                return None
        if kind == "range" and (val < 0 or (high_val is not None and high_val < 0)):
            return None
        clean_pts.append({"label": lbl, "value": val, "high": high_val})

    # Prevent reusing a single cited number across multiple distinct bars in `bar_compare`
    if kind == "bar_compare" and len(clean_pts) >= 2:
        from collections import Counter

        val_counts = Counter(pt["value"] for pt in clean_pts)
        for v_dup, cnt in val_counts.items():
            if cnt > 1 and _count_number_occurrences(v_dup, prepared_quote) < cnt:
                return None

    svg = ""
    if kind == "trend" and len(clean_pts) >= 2:
        svg = _render_v11_trend_svg(title, unit, clean_pts, width=width)
    elif kind == "bar_compare" and 1 <= len(clean_pts) <= 3:
        svg = _render_v11_bar_svg(title, unit, clean_pts, width=width)
    elif kind == "range" and len(clean_pts) >= 1:
        svg = _render_v11_range_svg(title, unit, clean_pts[0], unknown_note=unknown_note, width=width)

    if not svg:
        return None

    src_name = str(src_obj.get("source_name") or "")
    caption = f"{title} · {src_name} [{src_idx}]" if src_name else f"{title} [{src_idx}]"
    return {
        "side": side,
        "kind": kind,
        "title": title,
        "unit": unit,
        "points": clean_pts,
        "unknown_note": unknown_note,
        "svg": svg,
        "caption": caption,
        "source_idx": src_idx,
    }


def _fmt_val(v: float, unit: str) -> str:
    sign = "-" if v < 0 else ""
    num_s = f"{sign}{_format_decimal_exact(abs(v))}"
    if unit in ("%", "pp", "x"):
        return f"{num_s}{unit}"
    if unit.startswith("$"):
        return f"{sign}${_format_decimal_exact(abs(v))}{unit[1:]}"
    return f"{num_s} {unit}".strip()


def _render_v11_trend_svg(title: str, unit: str, pts: list[dict], width: int = 290) -> str:
    h, pad_l, pad_r, pad_t, pad_b = 114, 18, 46, 22, 22
    vals = [p["value"] for p in pts]
    min_v = min(0.0, min(vals)) if min(vals) >= 0 and max(vals) <= 100 else min(vals)
    max_v = max(vals)
    span_v = (max_v - min_v) if max_v != min_v else 1.0
    n = len(pts)

    def _x(i: int) -> float:
        return round(pad_l + (i / max(1, n - 1)) * (width - pad_l - pad_r), 1)

    def _y(v: float) -> float:
        return round(pad_t + (1.0 - (v - min_v) / span_v) * (h - pad_t - pad_b), 1)

    aria = html.escape(
        f"{title}: " + ", ".join(f"{_fmt_val(p['value'], unit)} ({p['label']})" for p in pts),
        quote=True,
    )
    path_d = "M" + " L".join(f"{_x(i)} {_y(p['value'])}" for i, p in enumerate(pts))
    nodes = []
    for i, p in enumerate(pts):
        cx, cy = _x(i), _y(p["value"])
        anchor = "start" if i in (0, n - 1) else "middle"
        dx = 8 if i == n - 1 else (-4 if i == 0 else 0)
        dy = 4 if i == n - 1 else -9
        v_str = html.escape(_fmt_val(p["value"], unit), quote=True)
        l_str = html.escape(p["label"], quote=True)
        nodes.append(
            f'<circle cx="{cx}" cy="{cy}" r="3.2" fill="#fff" stroke="var(--c, #c45a35)" stroke-width="1.8"/>'
            f'<text class="val" x="{round(cx + dx, 1)}" y="{round(cy + dy, 1)}" text-anchor="{anchor}">{v_str}</text>'
            f'<text class="lab" x="{cx}" y="{h - 4}" text-anchor="{("start" if i == 0 else "middle")}">{l_str}</text>'
        )

    base_y = _y(min_v)
    return (
        f'<svg viewBox="0 0 {width} {h}" role="img" aria-label="{aria}">'
        f'<line x1="{pad_l - 6}" x2="{width - pad_r + 28}" y1="{base_y}" y2="{base_y}" stroke="var(--rule, #e4e6ef)"/>'
        f'<path d="{path_d}" fill="none" stroke="var(--c, #c45a35)" stroke-width="1.8"/>'
        + "".join(nodes)
        + "</svg>"
    )


def _render_v11_bar_svg(title: str, unit: str, pts: list[dict], width: int = 290) -> str:
    abs_max = max(max(abs(p["value"]) for p in pts), 1.0) * 1.18
    row_h = 46
    total_h = row_h * len(pts)
    bar_max_w = width - 58
    aria = html.escape(
        f"{title}: " + "; ".join(f"{p['label']} {_fmt_val(p['value'], unit)}" for p in pts),
        quote=True,
    )
    groups = []
    for idx, p in enumerate(pts):
        y0 = idx * row_h
        bw = round(max(2.5, (abs(p["value"]) / abs_max) * bar_max_w), 1)
        fill = "var(--c, #c45a35)" if idx == 0 else "var(--ink, #161a30)"
        lbl = html.escape(p["label"] or title, quote=True)
        v_txt = html.escape(_fmt_val(p["value"], unit), quote=True)
        groups.append(
            f'<g transform="translate(0,{y0})">'
            f'<text class="lab" x="0" y="11">{lbl}</text>'
            f'<rect x="0" y="18" width="{bar_max_w}" height="7" fill="var(--rule, #e4e6ef)"/>'
            f'<rect x="0" y="18" width="{bw}" height="7" fill="{fill}"/>'
            f'<text class="val" x="{round(bw + 6, 1)}" y="24.5">{v_txt}</text>'
            f"</g>"
        )
    return f'<svg viewBox="0 0 {width} {total_h}" role="img" aria-label="{aria}">' + "".join(groups) + "</svg>"


def _render_v11_range_svg(title: str, unit: str, pt: dict, unknown_note: str = "", width: int = 290) -> str:
    low = float(pt["value"])
    high = float(pt["high"]) if pt.get("high") is not None else low
    if high < low:
        low, high = high, low
    scale_max = 100.0 if (unit == "%" and high <= 100.0) else max(high * 1.4, 1.0)

    def _x(v: float) -> float:
        return round(max(0.0, min(width, (v / scale_max) * width)), 1)

    h = 70 if unknown_note else 52
    x0 = _x(low)
    rw = max(4.0, round(_x(high) - x0, 1))
    mid_x = round(x0 + rw / 2.0, 1)
    lbl_val = f"{_format_decimal_exact(low)}–{_format_decimal_exact(high)}{unit}" if high > low else _fmt_val(low, unit)
    esc_val = html.escape(lbl_val, quote=True)
    esc_unk = html.escape(unknown_note, quote=True)
    aria = html.escape(f"{title}: {lbl_val}" + (f" ({unknown_note})" if unknown_note else ""), quote=True)

    ticks = [0.0, scale_max / 2.0, scale_max]
    tick_els = "".join(
        f'<text class="lab" x="{_x(tv)}" y="40" text-anchor="{("start" if i == 0 else ("end" if i == 2 else "middle"))}">'
        f"{html.escape(_fmt_val(round(tv, 1), unit if i == 2 else ''), quote=True)}</text>"
        for i, tv in enumerate(ticks)
    )
    unk_el = (
        f'<path d="M0 50 V56 H{round(_x(high), 1)} V50" fill="none" stroke="var(--ink, #161a30)" stroke-dasharray="3 3"/>'
        f'<text class="lab" x="0" y="{h - 2}" style="fill:var(--ink, #161a30)">{esc_unk}</text>'
        if unknown_note
        else ""
    )
    return (
        f'<svg viewBox="0 0 {width} {h}" role="img" aria-label="{aria}">'
        f'<line x1="0" x2="{width}" y1="22" y2="22" stroke="var(--rule, #e4e6ef)" stroke-width="7"/>'
        f'<rect x="{x0}" y="18.5" width="{rw}" height="7" fill="var(--c, #c45a35)"/>'
        f'<text class="val" x="{mid_x}" y="11" text-anchor="middle">{esc_val}</text>'
        f"{tick_els}{unk_el}</svg>"
    )
