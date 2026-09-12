#!/usr/bin/env python3
"""High-speed ingest and audio extraction with 2.5 FPS temporal resolution."""
import os
import subprocess
from . import config

THREADS = 4  # Strict: Dimensity 8200 A55 cache-sync safety


def _run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def extract_asr_audio(src, dest_wav):
    """Extract ASR-ready audio for verbatim Telugu transcription.

    Chain: highpass@120Hz (kill sub-bass rumble/BGM) → loudnorm -16 LUFS
           → 16kHz mono PCM.
    NOTE: NO lowpass is applied — sibilants (s/sh/ch, 4-8 kHz) are critical
    Whisper cues; lowpass@3.6kHz destroyed Telugu verbatim accuracy.
    """
    cmd = [
        config.FFMPEG, "-y", "-i", src,
        "-vn", "-ac", "1", "-ar", "16000",
        "-af", "highpass=f=120,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=16000",
        "-threads", str(THREADS),
        "-c:a", "pcm_s16le", dest_wav
    ]
    _run(cmd)
    return dest_wav


def extract_analysis_frames(src, dest_dir, fps=2.5):
    """Extract 2.5 fps thumbnails at 360p for motion/speaker analysis.

    12m28s yields ~1,870 frames — capturing rapid speaker switches
    without exhausting memory on aarch64.
    """
    os.makedirs(dest_dir, exist_ok=True)
    out_pattern = os.path.join(dest_dir, "frame_%05d.jpg")
    cmd = [
        config.FFMPEG, "-y", "-i", src,
        "-vf", f"fps={fps},scale=640:-1",
        "-threads", str(THREADS),
        "-q:v", "5",
        out_pattern
    ]
    _run(cmd)
    return [os.path.join(dest_dir, f) for f in sorted(os.listdir(dest_dir))
            if f.endswith(".jpg")]
