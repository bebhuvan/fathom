#!/usr/bin/env python3
"""
Starter harness for testing NVIDIA Build's free ASR / transcription models
(Parakeet / Canary via NVCF gRPC at grpc.nvcf.nvidia.com:443).

Optional dependency (only needed when actually running transcription):
  pip install nvidia-riva-client
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from env_util import require_nvidia_key


def main() -> int:
    parser = argparse.ArgumentParser(description="Transcribe a 16kHz WAV audio file via NVIDIA Riva/Parakeet on NVCF.")
    parser.add_argument("--audio", type=Path, required=True, help="Path to 16kHz mono WAV file.")
    parser.add_argument(
        "--function-id",
        required=True,
        help="NVCF Function ID UUID shown on the Parakeet/Canary model card on build.nvidia.com.",
    )
    parser.add_argument("--language", default="en-US", help="BCP-47 language code (default: en-US).")
    parser.add_argument("--server", default="grpc.nvcf.nvidia.com:443", help="NVCF gRPC endpoint.")
    args = parser.parse_args()

    api_key = require_nvidia_key()
    if not args.audio.exists():
        raise SystemExit(f"Audio file not found: {args.audio}")

    try:
        import riva.client  # type: ignore
    except ImportError as exc:
        raise SystemExit(
            "Missing optional package `nvidia-riva-client`.\n"
            "Install it when ready to test Phase 2 audio:\n"
            "  pip install nvidia-riva-client"
        ) from exc

    auth = riva.client.Auth(
        use_ssl=True,
        uri=args.server,
        metadata_args=[
            ["function-id", args.function_id],
            ["authorization", f"Bearer {api_key}"],
        ],
    )
    asr_service = riva.client.ASRService(auth)
    config = riva.client.RecognitionConfig(
        language_code=args.language,
        max_alternatives=1,
        enable_automatic_punctuation=True,
        enable_word_time_offsets=True,
    )
    audio_bytes = args.audio.read_bytes()
    t0 = time.perf_counter()
    response = asr_service.offline_recognize(audio_bytes, config)
    elapsed = time.perf_counter() - t0

    print(f"ASR Latency: {elapsed:.2f}s | Function ID: {args.function_id}")
    for i, res in enumerate(response.results, 1):
        alt = res.alternatives[0]
        print(f"[{i}] {alt.transcript}")
        if getattr(alt, "words", None):
            sample_words = [
                f"{w.word}({w.start_time/1000:.2f}s-{w.end_time/1000:.2f}s)"
                for w in alt.words[:8]
            ]
            print(f"    timestamps[0..7]: {' '.join(sample_words)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
