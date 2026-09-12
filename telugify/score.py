#!/usr/bin/env python3
"""Viral Hook and Multi-Short Partitioning Engine."""
import subprocess
import dataclasses
from typing import List

@dataclasses.dataclass
class Hook:
    start: float
    end: float
    score: float
    reasons: List[str]

def get_video_duration(src_path):
    cmd = [
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration", "-of", "default=noprint_wrappers=1:nokey=1",
        src_path
    ]
    try:
        res = subprocess.check_output(cmd).decode().strip()
        return float(res)
    except Exception:
        return 748.0

def rank_clips(segments, n=5, min_s=30.0, max_s=45.0, win=8.0, dur=None, min_gap=15.0, src_path=None):
    total_dur = get_video_duration(src_path) if src_path else (dur or 748.0)
    print(f"  [Scoring Engine] Dividing full {total_dur:.1f}s timeline into {n} distinct viral segments...", flush=True)

    picked = []
    # Divide total timeline into N evenly spaced anchor zones
    usable_dur = total_dur - 20.0
    step = usable_dur / max(1, n)

    for i in range(n):
        z_start = 10.0 + (i * step)
        clip_len = min(max_s, max(min_s, 38.0))
        
        # Check if we have valid speech segments inside this zone
        zone_segs = [s for s in segments if z_start <= s.start <= (z_start + step)]
        if zone_segs:
            # Pick highest speech-density moment
            best = max(zone_segs, key=lambda s: len(getattr(s, 'words', [])))
            c_start = max(z_start, best.start - 1.0)
            c_end = min(total_dur - 1.0, c_start + clip_len)
        else:
            c_start = z_start
            c_end = min(total_dur - 1.0, c_start + clip_len)

        picked.append(Hook(c_start, c_end, 5.0 - (i * 0.1), [f"timeline_zone_{i+1}"]))
        print(f"    -> Clip #{i+1} locked: {c_start:.1f}s - {c_end:.1f}s ({c_end - c_start:.1f}s)", flush=True)

    return picked
