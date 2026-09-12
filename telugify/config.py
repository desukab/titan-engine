#!/usr/bin/env python3
"""Central configuration for the telugify auto-reframing engine.

Local-device 9:16 cinematic auto-reframing for Telugu podcasts / interviews /
reaction creators. No ASR, no subtitles, no hosted APIs.
"""
import os

TELUGIFY_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TELUGIFY_DIR)

# --- Threading (Dimensity 8200 A55 cache-sync safety) ----------------------
THREADS = 4      # FFmpeg threads=4, face detect num_threads=4

# --- Filesystem topology -------------------------------------------------
CACHE_DIR = os.path.expanduser("~/.cache/telugify")
MODEL_DIR = os.path.join(CACHE_DIR, "models")
SCRATCH = os.path.expanduser("~/.scratch/telugify")
EXPORT_DIR = "/sdcard/Download/telugify_clips/"
BGM_DIR = "/sdcard/Download/assets/bgm"
TEMP_CLIPS_DIR = os.path.join(SCRATCH, "clips")

# --- Camera / auto-reframing ------------------------------------------------
# auto: stacked split-screen 2-shot when two speakers are seen in the majority
#       of frames; on: always split when duplicates exist; off: never split.
SPLIT_MODE = os.getenv("TELUGIFY_SPLIT", "auto")

# --- Cinematic auto-reframing rules (production spec) ------------------------
SHOT_SCENE_THRESHOLD = 0.3   # hard cut: ffmpeg select='gt(scene,0.3)'
SPLIT_TRIGGER_DIST = 0.35    # 2-shot: face gap >35% of frame width → stacked split
DEADZONE = 0.12              # 12% tolerance around frame centre → velocity 0
EMA_ALPHA = 0.08             # exit zone → buttery-slow EMA pan/push
HEADROOM_MULT = 0.45         # headroom = face_y_min − 0.45 × face_h
EYE_LINE = (0.30, 0.35)      # single-speaker eye-line band from top of 9:16
DIVIDER_PX = 4               # split-screen seam divider thickness (px)

# --- Canvas (Opus-style 9:16) --------------------------------------------
WIDTH, HEIGHT, FPS = 1080, 1920, 30
CANVAS = f"{WIDTH}x{HEIGHT}"
SPLIT_HALF_H = 960           # stacked split-screen half height (9:8 each)
MIN_FACE_KEEP_W = 240        # minimum face-box width that must stay in frame
CROP_CHUNK_S = 1.2           # constant-velocity panning window length (s)
DETECT_CADENCE_S = 1.4       # face detect / re-anchor cadence (s)

# --- Audio/broadcast ------------------------------------------------------
AUDIO_RATE = 48000
LOUDNORM_TARGET = -14.0     # integrated LUFS
TRUE_PEAK = -1.0            # dBTP
DUCK_TRIGGER = 0.02        # sidechain compressor threshold (linear)
DUCK_RATIO = 10

# --- Face detection -------------------------------------------------------
HAAR_CASCADE = os.path.join(MODEL_DIR, "haarcascade_frontalface_alt2.xml")
HAAR_CASCADE_URL = (
    "https://raw.githubusercontent.com/opencv/opencv/4.x/data/haarcascades/"
    "haarcascade_frontalface_alt2.xml"
)

# --- FFmpeg ---------------------------------------------------------------
FFMPEG = "ffmpeg"
FFPROBE = "ffprobe"

APP_NAME = "telugify"