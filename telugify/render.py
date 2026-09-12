#!/usr/bin/env python3
"""High-speed stack-layout video renderer."""
import os
import subprocess
from . import config
from .smart_crop import build_smart_filtergraph
from .probe import get_video_info

THREADS = 4


def _build_track_filtergraph(track_frames, start_s, dur_s, src_w, src_h):
    crop_w = int(src_h * (9 / 16))
    max_x = max(0, src_w - crop_w)
    end_s = start_s + dur_s
    ordered = sorted(track_frames, key=lambda f: f.t)
    if not ordered:
        x_center = max(0, int((src_w - crop_w) / 2))
        return f"[0:v]crop={crop_w}:{src_h}:{x_center}:0,scale=1080:1920[outv]"

    terms = []
    for idx, fr in enumerate(ordered):
        local_t0 = max(0.0, fr.t - start_s)
        if idx + 1 < len(ordered):
            local_t1 = max(local_t0, ordered[idx + 1].t - start_s)
        else:
            local_t1 = max(local_t0, end_s - start_s)
        cx = min(1.0, max(0.0, float(getattr(fr, "cx", 0.5))))
        x = int(round((cx * src_w) - (crop_w / 2.0)))
        x = max(0, min(max_x, x))
        terms.append((local_t0, local_t1, x))

    expr = str(terms[-1][2])
    for t0, t1, x in reversed(terms[:-1]):
        expr = f"if(between(t,{t0:.3f},{t1:.3f}),{x},{expr})"

    return f"[0:v]crop={crop_w}:{src_h}:{expr}:0,scale=1080:1920[outv]"


def render_clip(src, track_frames, out_path, scratch=None, split=None, is_news=False):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    
    if split:
        start_s = split[0][0].t
        end_s = split[0][-1].t
    else:
        start_s, end_s = 0.0, 30.0

    dur_s = max(1.0, end_s - start_s)
    if track_frames:
        info = get_video_info(src)
        filtergraph = _build_track_filtergraph(track_frames, start_s, dur_s, info["width"], info["height"])
    else:
        filtergraph = build_smart_filtergraph(src, start_s, dur_s)

    cmd = [
        config.FFMPEG, "-y",
        "-ss", f"{start_s:.3f}",
        "-i", src,
        "-t", f"{dur_s:.3f}",
        "-filter_complex", filtergraph,
        "-map", "[outv]",
        "-map", "0:a?",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "17",
        "-tune", "fastdecode",
        "-profile:v", "high",
        "-threads", str(THREADS),
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        out_path
    ]

    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    return out_path
