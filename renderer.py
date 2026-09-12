#!/usr/bin/env python3
"""Single-pass FFmpeg renderer for Titan Engine."""

from __future__ import annotations

import subprocess
from pathlib import Path

from vision import CropPlan


class RenderError(RuntimeError):
    """Raised when render fails."""


def _escape_filter_path(path: Path) -> str:
    return str(path).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def build_filtergraph(crop_plan: CropPlan, ass_path: Path, virality_score: float, duration: float) -> str:
    safe_score = max(0.0, min(100.0, virality_score))
    progress_denom = max(duration, 0.001)
    score_fill_w = int(228 * (safe_score / 100.0))

    return (
        "[0:v]"
        f"crop={crop_plan.crop_width_expr}:{crop_plan.crop_height_expr}:{crop_plan.crop_x_expr}:0,"
        "scale=1080:1920:flags=lanczos,"
        "format=yuv420p,"
        "drawbox=x=44:y=44:w=308:h=146:color=black@0.45:t=fill,"
        "drawbox=x=56:y=118:w=228:h=18:color=white@0.18:t=fill,"
        f"drawbox=x=56:y=118:w={score_fill_w}:h=18:color=0x00d26a@0.95:t=fill,"
        f"drawbox=x=56:y=146:w='228*clip(t/{progress_denom:.3f},0,1)':h=6:color=white@0.95:t=fill,"
        "drawtext=font='Arial':text='VIRALITY SCORE':x=58:y=62:fontsize=28:fontcolor=white,"
        f"drawtext=font='Arial':text='{int(round(safe_score))}/100':x=58:y=86:fontsize=24:fontcolor=0x00d26a,"
        f"ass='{_escape_filter_path(ass_path)}'[vout]"
    )


def render_clip(
    source_path: str | Path,
    output_path: str | Path,
    crop_plan: CropPlan,
    ass_path: str | Path,
    virality_score: float,
    clip_start: float,
    clip_end: float,
    ffmpeg_bin: str = "ffmpeg",
) -> Path:
    src = Path(source_path).expanduser().resolve()
    out = Path(output_path).expanduser().resolve()
    ass = Path(ass_path).expanduser().resolve()

    out.parent.mkdir(parents=True, exist_ok=True)
    duration = max(0.1, clip_end - clip_start)
    filtergraph = build_filtergraph(crop_plan=crop_plan, ass_path=ass, virality_score=virality_score, duration=duration)

    cmd = [
        ffmpeg_bin,
        "-y",
        "-ss",
        f"{clip_start:.3f}",
        "-to",
        f"{clip_end:.3f}",
        "-i",
        str(src),
        "-filter_complex",
        filtergraph,
        "-map",
        "[vout]",
        "-map",
        "0:a?",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "160k",
        str(out),
    ]

    proc = subprocess.run(cmd, text=True, capture_output=True)
    if proc.returncode != 0:
        raise RenderError(proc.stderr.strip() or "ffmpeg render failed")
    return out
