#!/usr/bin/env python3
"""Enterprise Acoustic Virality Engine: Fast single-pass audio analysis."""
import subprocess
import re
from . import config

class Clip:
    __slots__ = ("start_s", "end_s", "virality_score", "hook_score", "density_score", "climax_score", "reason", "transcript")
    def __init__(self, start_s, end_s, score, hook=80.0, density=80.0, climax=80.0, reason=""):
        self.start_s = float(start_s)
        self.end_s = float(end_s)
        self.virality_score = float(score)
        self.hook_score = float(hook)
        self.density_score = float(density)
        self.climax_score = float(climax)
        self.reason = reason
        self.transcript = "[Acoustic High-Retention Hook]"


def analyze_podcast_audio_moments(video_path, total_dur, min_clip=30.0, max_clip=55.0):
    print("  [ENERGY] Rapid audio scan (video stream disabled)...", flush=True)
    
    # -vn is mandatory: discards video decode entirely for ~150x audio scan speed
    cmd_silence = [
        config.FFMPEG, "-y",
        "-vn",
        "-i", video_path,
        "-af", "silencedetect=noise=-30dB:d=0.4",
        "-f", "null", "-"
    ]
    p = subprocess.run(cmd_silence, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True)
    
    silence_starts = [float(m) for m in re.findall(r"silence_start:\s*([\d\.]+)", p.stderr)]
    silence_ends = [float(m) for m in re.findall(r"silence_end:\s*([\d\.]+)", p.stderr)]
    
    speech_blocks = []
    curr = 0.0
    for s_start, s_end in zip(silence_starts, silence_ends):
        if s_start - curr > 1.2:
            speech_blocks.append((curr, s_start))
        curr = s_end
    if total_dur - curr > 1.2:
        speech_blocks.append((curr, total_dur))

    candidates = []
    step = 45.0
    t = 20.0  # skip opening music/intro

    while t + min_clip <= total_dur - 15.0:
        win_end = min(t + max_clip, total_dur)
        
        # Snap cut to nearest natural speech pause
        snapped_end = win_end
        for s_start in silence_starts:
            if t + min_clip <= s_start <= win_end:
                snapped_end = s_start
                break
        
        dur = snapped_end - t
        if dur < min_clip:
            t += step
            continue

        active_speech = sum(
            min(snapped_end, b_end) - max(t, b_start)
            for b_start, b_end in speech_blocks
            if b_start < snapped_end and b_end > t
        )
        density_ratio = active_speech / dur

        if density_ratio >= 0.70:
            virality = round(min(98.0, 68.0 + (density_ratio * 28.0)), 1)
            candidates.append(Clip(
                start_s=t,
                end_s=snapped_end,
                score=virality,
                hook=round(virality + 2.0, 1),
                density=round(density_ratio * 100.0, 1),
                climax=85.0,
                reason=f"{int(density_ratio*100)}% speech density | Cadence Snap"
            ))
            t = snapped_end + 8.0
        else:
            t += step

    candidates.sort(key=lambda c: c.virality_score, reverse=True)
    return candidates[:10]
