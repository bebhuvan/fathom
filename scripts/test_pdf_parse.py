#!/usr/bin/env python3
"""
Compare three PDF extraction strategies on a single real research-paper table page:
  A) Local `pdftotext -layout` (fast, zero API cost)
  B) NVIDIA Nemotron Parse endpoints (`ai.api.nvidia.com` & `integrate.api.nvidia.com`)
  C) NVIDIA `nemotron-3.5-super-vl-120b-a12b` (VLM image -> Markdown table)

Writes side-by-side results to `runs/parse_test_results.md`.
"""

from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from env_util import ROOT_DIR, require_nvidia_key

DEFAULT_PDF = ROOT_DIR / "data" / "raw" / "sample_paper.pdf"
DEFAULT_IMG = ROOT_DIR / "data" / "raw" / "sample_page.jpg"
DEFAULT_PAGE_FILE = ROOT_DIR / "data" / "raw" / "sample_page_num.txt"
DEFAULT_OUT = ROOT_DIR / "runs" / "parse_test_results.md"


def post_json(url: str, api_key: str, payload: dict, timeout: int = 60) -> tuple[int, dict, float]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8")), time.perf_counter() - t0


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark local pdftotext vs NVIDIA Nemotron Parse & Super-VL on a PDF page.")
    parser.add_argument("--pdf", type=Path, default=DEFAULT_PDF)
    parser.add_argument("--image", type=Path, default=DEFAULT_IMG)
    parser.add_argument("--page", type=int, default=0)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    api_key = require_nvidia_key()
    page_num = args.page or (int(DEFAULT_PAGE_FILE.read_text().strip()) if DEFAULT_PAGE_FILE.exists() else 1)

    if not args.pdf.exists() or not args.image.exists():
        raise SystemExit(f"Missing sample files: {args.pdf} / {args.image}")

    lines = [
        "# Fathom PDF Parse Benchmark",
        f"- **PDF:** `{args.pdf.name}` (Page `{page_num}`)",
        f"- **Rendered image:** `{args.image.name}` ({args.image.stat().st_size // 1024} KB)\n",
    ]

    # Method A: Local pdftotext -layout
    t0 = time.perf_counter()
    local_txt = subprocess.check_output(
        ["pdftotext", "-layout", "-f", str(page_num), "-l", str(page_num), str(args.pdf), "-"],
        text=True,
        errors="replace",
    )
    local_lat = time.perf_counter() - t0
    print(f"[A] pdftotext -layout: {local_lat:.3f}s ({len(local_txt)} chars)")
    lines.extend([
        f"## Method A: Local `pdftotext -layout` (`{local_lat:.3f}s`)",
        "```text",
        local_txt.strip()[:2200],
        "```\n",
    ])

    b64_img = base64.b64encode(args.image.read_bytes()).decode("utf-8")
    data_uri = f"data:image/jpeg;base64,{b64_img}"

    # Method B: Nemotron Parse endpoints
    lines.append("## Method B: NVIDIA Nemotron-Parse Probes")
    parse_targets = [
        (
            "https://ai.api.nvidia.com/v1/retrieval/nvidia/nemotron-3.5-parse/parse",
            {
                "model": "nvidia/nemotron-3.5-parse",
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "</s><s><predict_bbox><predict_classes><output_markdown><predict_text_in_pic>"},
                        {"type": "image_url", "image_url": {"url": data_uri}},
                    ],
                }],
                "temperature": 0.0,
                "max_tokens": 4096,
            },
        ),
        (
            "https://ai.api.nvidia.com/v1/retrieval/nvidia/nemotron-parse/parse",
            {
                "model": "nvidia/nemotron-parse",
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "</s><s><predict_bbox><predict_classes><output_markdown><predict_text_in_pic>"},
                        {"type": "image_url", "image_url": {"url": data_uri}},
                    ],
                }],
                "temperature": 0.0,
                "max_tokens": 4096,
            },
        ),
        (
            "https://integrate.api.nvidia.com/v1/chat/completions",
            {
                "model": "nvidia/nemotron-parse",
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "</s><s><predict_bbox><predict_classes><output_markdown><predict_text_in_pic>"},
                        {"type": "image_url", "image_url": {"url": data_uri}},
                    ],
                }],
                "temperature": 0.0,
                "max_tokens": 4096,
            },
        ),
    ]
    for url, payload in parse_targets:
        try:
            status, body, lat = post_json(url, api_key, payload, timeout=45)
            content = body.get("choices", [{}])[0].get("message", {}).get("content", json.dumps(body)[:800])
            print(f"[B] OK {status} @ {url} ({lat:.2f}s)")
            lines.extend([
                f"- **OK (`{status}`, `{lat:.2f}s`)** at `{url}`:",
                "```markdown",
                str(content)[:2200],
                "```\n",
            ])
            break
        except urllib.error.HTTPError as exc:
            err = exc.read().decode("utf-8", errors="replace")[:220]
            print(f"[B] HTTP {exc.code} @ {url} -> {err}")
            lines.append(f"- `{url}` -> `HTTP {exc.code}` (`{err}`)")
        except Exception as exc:
            print(f"[B] ERR @ {url} -> {exc}")
            lines.append(f"- `{url}` -> `ERR` (`{exc}`)")
    lines.append("")

    # Method C: nemotron-3.5-super-vl-120b-a12b (Vision-Language)
    print("[C] Testing nvidia/nemotron-3.5-super-vl-120b-a12b ...")
    try:
        status, body, lat = post_json(
            "https://integrate.api.nvidia.com/v1/chat/completions",
            api_key,
            {
                "model": "nvidia/nemotron-3.5-super-vl-120b-a12b",
                "messages": [{
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": (
                                "Transcribe every table and prose paragraph on this PDF page into clean Markdown. "
                                "Preserve every number, sign, parenthesis, and footnote marker verbatim."
                            ),
                        },
                        {"type": "image_url", "image_url": {"url": data_uri}},
                    ],
                }],
                "temperature": 0.0,
                "max_tokens": 2048,
                "chat_template_kwargs": {"enable_thinking": False},
            },
            timeout=60,
        )
        vlm_out = body["choices"][0]["message"].get("content") or ""
        print(f"[C] Super-VL OK ({lat:.2f}s, {len(vlm_out)} chars)")
        lines.extend([
            f"## Method C: `nvidia/nemotron-3.5-super-vl-120b-a12b` (`{lat:.2f}s`)",
            "```markdown",
            vlm_out.strip()[:2600],
            "```\n",
        ])
    except urllib.error.HTTPError as exc:
        err = exc.read().decode("utf-8", errors="replace")[:300]
        print(f"[C] HTTP {exc.code}: {err}")
        lines.append(f"## Method C Error: `HTTP {exc.code}` — `{err}`\n")
    except Exception as exc:
        print(f"[C] ERR: {exc}")
        lines.append(f"## Method C Error: `{exc}`\n")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(lines), encoding="utf-8")
    print(f"Saved {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
