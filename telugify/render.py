#!/usr/bin/env python3
"""High-speed stack-layout video renderer."""
import os
import subprocess
from . import config
from .smart_crop import build_smart_filtergraph

THREADS = 4

def render_clip(src, track_frames, out_path, scratch=None, split=None, is_news=False):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    
    if split:
        start_s = split[0][0].t
        end_s = split[0][-1].t
    else:
        start_s, end_s = 0.0, 30.0

    dur_s = max(1.0, end_s - start_s)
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
        "-preset", "ultrafast",
        "-crf", "22",
        "-threads", str(THREADS),
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "128k",
        out_path
    ]

    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    return out_path
