#!/usr/bin/env python3
"""Local faster-whisper ASR with transcript caching."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class ASRError(RuntimeError):
    """Raised when ASR fails."""


@dataclass(slots=True)
class ASRResult:
    transcript_path: Path
    payload: dict[str, Any]


def _cache_key(video_path: str | Path) -> str:
    src = Path(video_path).expanduser().resolve()
    stat = src.stat()
    payload = f"{src}:{stat.st_size}:{stat.st_mtime_ns}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


def _serialize_segments(segments) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for seg in segments:
        words = []
        for w in seg.words or []:
            if w.start is None or w.end is None:
                continue
            words.append({"word": w.word.strip(), "start": float(w.start), "end": float(w.end)})
        out.append(
            {
                "id": seg.id,
                "start": float(seg.start),
                "end": float(seg.end),
                "text": seg.text.strip(),
                "words": words,
            }
        )
    return out


def _load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def transcribe_with_cache(
    video_path: str | Path,
    cache_dir: str | Path,
    model_name: str = "large-v3-turbo",
    cpu_threads: int = 4,
    num_workers: int = 4,
) -> ASRResult:
    src = Path(video_path).expanduser().resolve()
    if not src.exists():
        raise ASRError(f"Source does not exist: {src}")

    cache_root = Path(cache_dir).expanduser().resolve()
    cache_root.mkdir(parents=True, exist_ok=True)
    transcript_path = cache_root / f"{_cache_key(src)}.json"

    if transcript_path.exists():
        return ASRResult(transcript_path=transcript_path, payload=_load_json(transcript_path))

    os.environ.setdefault("OMP_NUM_THREADS", str(cpu_threads))
    os.environ.setdefault("MKL_NUM_THREADS", str(cpu_threads))

    try:
        from faster_whisper import WhisperModel
    except Exception as exc:
        raise ASRError("faster-whisper is required but not installed") from exc

    try:
        model = WhisperModel(
            model_name,
            device="cpu",
            compute_type="int8",
            cpu_threads=cpu_threads,
            num_workers=num_workers,
        )
        segments, info = model.transcribe(
            str(src),
            beam_size=5,
            word_timestamps=True,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 400},
        )
        serialized_segments = _serialize_segments(list(segments))
    except Exception as exc:
        raise ASRError(f"ASR transcription failed: {exc}") from exc

    payload: dict[str, Any] = {
        "source": str(src),
        "model": model_name,
        "language": info.language,
        "duration": getattr(info, "duration", None),
        "segments": serialized_segments,
    }
    transcript_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return ASRResult(transcript_path=transcript_path, payload=payload)
