#!/usr/bin/env python3
"""Autonomous Virality Pipeline (Acoustic Fast-Path)."""
import os
import sys
import argparse
import subprocess
from datetime import datetime
from . import config
from .acoustic_virality import analyze_podcast_audio_moments
from .render import render_clip

def log(tag, msg):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] [{tag}] {msg}", flush=True)

def get_duration(src):
    cmd = [
        config.FFPROBE, "-v", "error", "-show_entries",
        "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", src
    ]
    try:
        return float(subprocess.check_output(cmd).decode().strip())
    except Exception:
        return 3600.0

def run_autonomous_pipeline(src, out_dir, threshold=70.0, mode="podcast", bgm_path=None):
    total_dur = get_duration(src)
    log("SETUP", f"Source: '{os.path.basename(src)}' ({total_dur:.1f}s / {total_dur/60:.1f} min) | Engine: ACOUSTIC VIRALITY")

    os.makedirs(out_dir, exist_ok=True)
    
    # 1. Rapid Acoustic Scoring (takes ~20-30s for a 1-hour file)
    log("ACOUSTIC", "Discovering viral peaks, hook patterns, and speech cadences...")
    clips = analyze_podcast_audio_moments(src, total_dur, min_clip=30.0, max_clip=55.0)

    if not clips:
        log("ERROR", "No high-scoring acoustic clips discovered.")
        return

    log("DECISION", f"Discovered {len(clips)} viral moments ready for 9:16 export:")
    for idx, c in enumerate(clips, 1):
        log("DECISION", f"  • Clip #{idx:02d}: {c.start_s:.1f}s -> {c.end_s:.1f}s ({c.end_s - c.start_s:.1f}s) | Score: {c.virality_score}/100 [{c.reason}]")

    # 2. Render Vertical 9:16 Video Clips
    log("RENDER", "Beginning parallel 9:16 vertical video export...")
    for idx, c in enumerate(clips, 1):
        clip_name = f"viral_clip_{idx:02d}_{int(c.start_s)}s.mp4"
        out_clip_path = os.path.join(out_dir, clip_name)
        log("RENDER", f"Exporting Clip #{idx:02d} -> {clip_name}...")
        
        # Render slice directly
        split_times = [[type('Frame', (), {'t': c.start_s})(), type('Frame', (), {'t': c.end_s})()]]
        render_clip(src, None, out_clip_path, split=split_times)
        log("RENDER", f"✓ Saved: {out_clip_path}")

    log("DONE", f"All clips generated successfully in: {out_dir}")

def main():
    parser = argparse.ArgumentParser(description="Autonomous Virality Video Pipeline")
    parser.add_argument("--src", required=True, help="Path to input video")
    parser.add_argument("--out", default="/sdcard/Download/telugify_clips/", help="Output folder")
    parser.add_argument("--threshold", type=float, default=70.0, help="Virality threshold")
    parser.add_argument("--mode", default="podcast", help="Processing mode")
    parser.add_argument("--bgm", default=None, help="Optional BGM audio")
    args = parser.parse_args()

    run_autonomous_pipeline(args.src, args.out, threshold=args.threshold, mode=args.mode, bgm_path=args.bgm)

if __name__ == "__main__":
    main()
