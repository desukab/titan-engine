#!/usr/bin/env python3
"""Titan Engine modular pipeline entrypoint."""

from __future__ import annotations

import argparse
import concurrent.futures
import dataclasses
import json
import logging
import re
import shutil
from pathlib import Path
from typing import Any

from asr import ASRError, transcribe_with_cache
from brain import BrainError, ViralClip, extract_top_viral_clips
from ingest import DownloadedMedia, IngestError, cleanup_session, create_session_dirs, download_youtube
from renderer import RenderError, render_clip
from vision import VisionError, build_crop_plan


LOGGER = logging.getLogger("titan-engine")


def _is_url(value: str) -> bool:
    return bool(re.match(r"^https?://", value.strip(), re.IGNORECASE))


def _build_ass_for_clip(words: list[dict[str, Any]], out_path: Path, clip_start: float, clip_end: float) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)

    def to_ass_time(sec: float) -> str:
        h = int(sec // 3600)
        m = int((sec % 3600) // 60)
        s = int(sec % 60)
        cs = int((sec - int(sec)) * 100)
        return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        "PlayResX: 1080\n"
        "PlayResY: 1920\n"
        "\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour,"
        " Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline,"
        " Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Karaoke,Arial Bold,62,&H00FFFFFF,&H0000FF00,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,2,"
        "40,40,240,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    events: list[str] = []
    for w in words:
        ws = max(clip_start, float(w["start"]))
        we = min(clip_end, float(w["end"]))
        if we <= ws:
            continue
        text = str(w.get("word", "")).strip().replace("{", "").replace("}", "")
        if not text:
            continue
        rel_s = ws - clip_start
        rel_e = we - clip_start
        events.append(
            f"Dialogue: 0,{to_ass_time(rel_s)},{to_ass_time(rel_e)},Karaoke,,0,0,0,,{{\\k{int((rel_e-rel_s)*100)}}}{text}"
        )

    out_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    return out_path


def _collect_words_for_clip(segments: list[dict[str, Any]], clip: ViralClip) -> list[dict[str, Any]]:
    words: list[dict[str, Any]] = []
    for seg in segments:
        for word in seg.get("words", []):
            start = float(word.get("start", 0.0))
            end = float(word.get("end", 0.0))
            if end <= clip.start or start >= clip.end:
                continue
            words.append({"start": start, "end": end, "word": word.get("word", "")})
    return words


def _coerce_clip(item: Any) -> ViralClip | None:
    if isinstance(item, ViralClip):
        return item
    if not isinstance(item, dict):
        return None
    try:
        start = float(item.get("start", 0.0))
        end = float(item.get("end", 0.0))
        score = max(0.0, min(100.0, float(item.get("score", 0.0))))
        title = str(item.get("title", "")).strip()[:80]
        reason = str(item.get("reason", "")).strip()
    except (TypeError, ValueError):
        return None
    if end <= start or not title or not reason:
        return None
    return ViralClip(start=start, end=end, score=score, title=title, reason=reason)


def _resolve_source(source: str, work_root: Path, cookies_file: str | None) -> tuple[DownloadedMedia, bool]:
    session = create_session_dirs(work_root)
    if _is_url(source):
        media = download_youtube(source, session=session, cookies_file=cookies_file)
        return media, True

    src_path = Path(source).expanduser().resolve()
    if not src_path.exists():
        raise FileNotFoundError(f"Input source not found: {src_path}")

    copied = session.downloads_dir / src_path.name
    shutil.copy2(src_path, copied)
    session.temp_paths.append(copied)
    return DownloadedMedia(source_path=copied, source_id=src_path.stem, title=src_path.stem, session=session), False


def run_pipeline(args: argparse.Namespace) -> list[Path]:
    media, _ = _resolve_source(args.source, Path(args.work_dir), args.cookies_file)
    session = media.session

    try:
        asr = transcribe_with_cache(media.source_path, cache_dir=session.transcripts_dir, cpu_threads=4, num_workers=4)
        raw_clips = extract_top_viral_clips(asr.payload, top_k=args.top_k)
        clips: list[ViralClip] = []
        for item in raw_clips:
            clip = _coerce_clip(item)
            if clip:
                clips.append(clip)
            else:
                LOGGER.warning("Skipping invalid clip item from brain output: %r", item)
        if not clips:
            raise BrainError("No valid clip objects returned by brain analysis")

        segments = asr.payload.get("segments") or []
        rendered: list[Path] = []

        def process_clip(index: int, clip: ViralClip) -> Path:
            crop = build_crop_plan(media.source_path, start=clip.start, end=clip.end, sample_fps=4.0, ema_alpha=0.2)
            words = _collect_words_for_clip(segments, clip)
            ass_path = _build_ass_for_clip(words, session.temp_dir / f"clip_{index:02d}.ass", clip_start=clip.start, clip_end=clip.end)
            session.temp_paths.append(ass_path)
            out_name = f"{media.source_id}_viral_{index:02d}_{int(clip.score)}.mp4"
            return render_clip(
                source_path=media.source_path,
                output_path=session.outputs_dir / out_name,
                crop_plan=crop,
                ass_path=ass_path,
                virality_score=clip.score,
                clip_start=clip.start,
                clip_end=clip.end,
            )

        workers = max(1, min(4, len(clips)))
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(process_clip, i + 1, clip) for i, clip in enumerate(clips)]
            for future in concurrent.futures.as_completed(futures):
                rendered.append(future.result())

        manifest = {
            "source": str(media.source_path),
            "transcript": str(asr.transcript_path),
            "clips": [str(p) for p in sorted(rendered)],
            "analysis": [dataclasses.asdict(clip) for clip in clips],
        }
        manifest_path = session.outputs_dir / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        return sorted(rendered)
    finally:
        cleanup_session(session, keep_outputs=True)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Titan Engine video processing pipeline")
    parser.add_argument("source", help="YouTube URL or local video path")
    parser.add_argument("--work-dir", default=str(Path.home() / ".cache" / "titan_engine"), help="Work directory root")
    parser.add_argument("--cookies-file", default=None, help="yt-dlp cookies.txt path for authenticated downloads")
    parser.add_argument("--top-k", type=int, default=3, help="Number of top viral clips to render")
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    logging.basicConfig(level=getattr(logging, args.log_level), format="%(asctime)s [%(levelname)s] %(message)s")
    try:
        outputs = run_pipeline(args)
    except (IngestError, ASRError, BrainError, VisionError, RenderError, FileNotFoundError) as exc:
        LOGGER.error("Pipeline failed: %s", exc)
        return 1
    except Exception as exc:  # pragma: no cover
        LOGGER.exception("Unexpected failure: %s", exc)
        return 1

    LOGGER.info("Pipeline completed. Generated %d clips.", len(outputs))
    for clip in outputs:
        LOGGER.info("Output: %s", clip)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
