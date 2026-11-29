"""
Open Empirical Data Enricher (Our World in Data + World Bank Open Data API v2)
and Zero-JS Tufte Inline `<svg>` Chart Renderer.

Caches structured time series in SQLite `indicators_cache` and generates:
  1. Scoreboard vital-sign deltas (`Baseline -> Latest`) for Running Threads.
  2. Responsive, theme-aware (`var(--accent)` / `var(--ink-muted)`) inline SVGs (<3 KB, zero iframes/JS).
"""

from __future__ import annotations

import csv
import html
import io
import json
import sqlite3
import time
import urllib.request
from typing import Callable

from fathom.config import FathomConfig

DATA_UA = "FathomResearch/0.1 (+https://smallweb.blog)"
TextGetFn = Callable[[str, int], str]


def _default_text_get(url: str, timeout: int = 20) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": DATA_UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(6_000_000).decode("utf-8", errors="replace")


def parse_owid_csv(csv_text: str, entities: list[str], value_col_index: int = 3, min_year: int = 2000) -> dict[str, list[tuple[int, float]]]:
    want = {e.lower(): e for e in entities}
    series: dict[str, list[tuple[int, float]]] = {e: [] for e in entities}
    reader = csv.reader(io.StringIO(csv_text))
    _header = next(reader, None)
    for row in reader:
        if len(row) <= value_col_index:
            continue
        ent_raw = row[0].strip()
        canonical_ent = want.get(ent_raw.lower())
        if not canonical_ent:
            continue
        try:
            yr = int(row[2])
            val = float(row[value_col_index])
        except ValueError:
            continue
        if yr >= min_year:
            series[canonical_ent].append((yr, round(val, 4)))
    for k in series:
        series[k].sort(key=lambda x: x[0])
    return {k: v for k, v in series.items() if v}


def parse_worldbank_json(raw_json: str, scale: float = 1.0, min_year: int = 2000) -> dict[str, list[tuple[int, float]]]:
    parsed = json.loads(raw_json)
    if not isinstance(parsed, list) or len(parsed) < 2 or not isinstance(parsed[1], list):
        return {}
    series: dict[str, list[tuple[int, float]]] = {}
    for entry in parsed[1]:
        if not isinstance(entry, dict) or entry.get("value") is None:
            continue
        country = str((entry.get("country") or {}).get("value") or entry.get("countryiso3code") or "")
        try:
            yr = int(entry.get("date"))
            val = float(entry["value"]) * scale
        except (TypeError, ValueError):
            continue
        if yr >= min_year and country:
            series.setdefault(country, []).append((yr, round(val, 3)))
    for k in series:
        series[k].sort(key=lambda x: x[0])
    return series


def refresh_indicators(
    conn: sqlite3.Connection,
    config: FathomConfig,
    *,
    text_get: TextGetFn = _default_text_get,
    max_age_hours: float = 24.0,
) -> dict:
    cat_path = config.root_dir / "data" / "indicators_catalog.json"
    if not cat_path.exists():
        return {"refreshed": 0, "cached": 0}
    specs = json.loads(cat_path.read_text(encoding="utf-8")).get("indicators") or []
    now_ts = time.time()
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ts))
    refreshed = 0
    cached = 0

    for sp in specs:
        iid = sp["id"]
        row = conn.execute("SELECT updated_at, series_json FROM indicators_cache WHERE indicator_id = ?", (iid,)).fetchone()
        if row and row["series_json"] and row["series_json"] != "{}" and max_age_hours > 0:
            try:
                from datetime import datetime, timezone
                upd_dt = datetime.fromisoformat(str(row["updated_at"]).replace("Z", "+00:00"))
                if (now_ts - upd_dt.astimezone(timezone.utc).timestamp()) < (max_age_hours * 3600.0):
                    cached += 1
                    continue
            except Exception:
                pass

        try:
            min_yr = int(sp.get("min_year", 2005))
            if sp["provider"] == "OWID":
                raw = text_get(sp["url"], 20)
                series = parse_owid_csv(raw, sp["entities"], int(sp.get("value_col_index", 3)), min_yr)
            else:
                wb_url = (
                    f"https://api.worldbank.org/v2/country/{sp['wb_countries']}/indicator/"
                    f"{sp['wb_indicator']}?date={min_yr}:2026&format=json&per_page=200"
                )
                raw = text_get(wb_url, 20)
                series = parse_worldbank_json(raw, float(sp.get("scale", 1.0)), min_yr)

            if series:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO indicators_cache(
                        indicator_id, provider, title, unit, source_url, guide_slug, thread_slug, series_json, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        iid,
                        sp["provider"],
                        sp["title"],
                        sp["unit"],
                        sp["source_page"],
                        sp.get("guide_slug", ""),
                        sp.get("thread_slug", ""),
                        json.dumps(series),
                        now_iso,
                    ),
                )
                conn.commit()
                refreshed += 1
        except Exception:
            continue

    return {"refreshed": refreshed, "cached": cached}


def summarize_scoreboard_metric(title: str, unit: str, series: dict[str, list[tuple[int, float]]]) -> list[dict]:
    """Compute crisp `Baseline -> Latest` scoreboard cards from cached time series."""
    cards = []
    for entity, pts in list(series.items())[:3]:
        if len(pts) < 2:
            continue
        y0, v0 = pts[0]
        y1, v1 = pts[-1]
        cards.append(
            {
                "label": f"{entity} · {title}",
                "baseline": f"{v0:g} ({y0})",
                "latest": f"{v1:g} {unit} ({y1})".strip(),
                "delta": round(v1 - v0, 2),
            }
        )
    return cards


def render_tufte_svg(
    title: str,
    unit: str,
    series: dict[str, list[tuple[int, float]]],
    source_url: str = "",
    width: int = 380,
    height: int = 136,
) -> str:
    """
    Render a minimal, zero-JS Tufte slope/line `<svg>` compatible with `#FAF7F2` & dark mode CSS tokens.
    """
    clean_series = {k: [(int(y), float(v)) for y, v in pts] for k, pts in series.items() if len(pts) >= 2}
    if not clean_series:
        return ""

    all_years = [y for pts in clean_series.values() for y, _ in pts]
    all_vals = [v for pts in clean_series.values() for _, v in pts]
    min_y, max_y = min(all_years), max(all_years)
    min_v, max_v = min(all_vals), max(all_vals)
    span_y = max(1, max_y - min_y)
    span_v = (max_v - min_v) if max_v != min_v else 1.0

    pad_l, pad_r, pad_t, pad_b = 10, 96, 22, 22
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b

    def _xy(yr: int, val: float) -> tuple[float, float]:
        x = pad_l + ((yr - min_y) / span_y) * plot_w
        y = pad_t + plot_h - ((val - min_v) / span_v) * plot_h
        return round(x, 1), round(y, 1)

    strokes = ["var(--accent, #C45A35)", "var(--ink-muted, #6B645C)", "var(--ink-faint, #9E978F)"]
    paths = []
    labels = []

    for idx, (ent, pts) in enumerate(list(clean_series.items())[:3]):
        color = strokes[idx % len(strokes)]
        coords = [_xy(y, v) for y, v in pts]
        d = " ".join(f"{'M' if i == 0 else 'L'}{x},{y}" for i, (x, y) in enumerate(coords))
        end_x, end_y = coords[-1]
        end_val = pts[-1][1]
        sw = "2.0" if idx == 0 else "1.4"
        paths.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}" />')
        paths.append(f'<circle cx="{end_x}" cy="{end_y}" r="2.5" fill="{color}" />')
        labels.append(
            f'<text x="{end_x + 6}" y="{end_y + 3}" fill="{color}" font-family="var(--mono, monospace)" font-size="10">'
            f"{html.escape(ent[:10])} {end_val:g}</text>"
        )

    esc_title = html.escape(title if "(" in title else (f"{title} ({unit})" if unit else title))
    src_attr = f' data-source="{html.escape(source_url)}"' if source_url else ""
    return (
        f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" aria-label="{esc_title}"{src_attr}>'
        f'<text x="{pad_l}" y="13" fill="var(--ink-muted, #6B645C)" font-family="var(--mono, monospace)" font-size="10">{esc_title}</text>'
        f'<line x1="{pad_l}" y1="{pad_t + plot_h}" x2="{pad_l + plot_w}" y2="{pad_t + plot_h}" stroke="var(--rule, #E2DCD3)" stroke-width="1" />'
        f'<text x="{pad_l}" y="{height - 5}" fill="var(--ink-faint, #9E978F)" font-family="var(--mono, monospace)" font-size="9.5">{min_y}</text>'
        f'<text x="{pad_l + plot_w - 24}" y="{height - 5}" fill="var(--ink-faint, #9E978F)" font-family="var(--mono, monospace)" font-size="9.5">{max_y}</text>'
        + "".join(paths)
        + "".join(labels)
        + "</svg>"
    )
