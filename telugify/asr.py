#!/usr/bin/env python3
"""Bulletproof bilingual Whisper engine with live console streaming."""
import os
import sys
import json
import subprocess
from . import config

WHISPER_CLI = os.path.expanduser("~/whisper.cpp/build/bin/whisper-cli")
MODEL_Q5 = os.path.expanduser("~/whisper.cpp/models/ggml-small-q5_1.bin")
MODEL_FP16 = os.path.expanduser("~/whisper.cpp/models/ggml-small.bin")

def get_best_model():
    if os.path.exists(MODEL_Q5) and os.path.getsize(MODEL_Q5) > 100_000_000:
        return MODEL_Q5
    return MODEL_FP16


class Word:
    __slots__ = ("text", "start", "end")
    def __init__(self, text, start, end):
        self.text = str(text).strip()
        self.start = float(start)
        self.end = float(end)


class Segment:
    __slots__ = ("text", "start", "end", "words", "speaker", "lang")
    def __init__(self, text, start, end, words=None, speaker=None, lang="auto"):
        self.text = str(text).strip()
        self.start = float(start)
        self.end = float(end)
        self.words = words or []
        self.speaker = speaker
        self.lang = lang


def extract_full_wav(video_path, out_wav):
    cmd = [
        config.FFMPEG, "-y",
        "-i", video_path,
        "-vn", "-ar", "16000", "-ac", "1",
        "-c:a", "pcm_s16le", out_wav
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    return out_wav


def transcribe_video_whisper_cpp(video_path, scratch_dir=None, language="auto"):
    scratch = scratch_dir or config.SCRATCH
    os.makedirs(scratch, exist_ok=True)

    model_path = get_best_model()
    model_name = os.path.basename(model_path)

    wav_path = os.path.join(scratch, "audio_16k_full.wav")
    if not os.path.exists(wav_path) or os.path.getsize(wav_path) < 1000:
        print(f"  [ASR] Extracting 16kHz audio track...", flush=True)
        extract_full_wav(video_path, wav_path)

    out_prefix = os.path.join(scratch, "whisper_full_out")
    json_path = out_prefix + ".json"
    if os.path.exists(json_path):
        try:
            os.remove(json_path)
        except OSError:
            pass

    # Clean, verified flags that work on all whisper.cpp builds
    cmd = [
        WHISPER_CLI,
        "-m", model_path,
        "-f", wav_path,
        "-t", "4",
        "-bs", "1",
        "-bo", "1",
        "-nfa",
        "-l", "auto",
        "-ojf",
        "-of", out_prefix
    ]

    print(f"  [ASR] Starting live transcription [{model_name}]:", flush=True)
    print("  " + "-" * 60, flush=True)

    # Use binary pipe with safe utf-8 replacement so it NEVER deadlocks or throws UnicodeDecodeError
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    while True:
        line_bytes = proc.stdout.readline()
        if not line_bytes and proc.poll() is not None:
            break
        if line_bytes:
            line = line_bytes.decode("utf-8", errors="replace").strip()
            # Print timestamp lines and key status messages live
            if line.startswith("[") or "main: processing" in line:
                print(f"    {line}", flush=True)

    proc.wait()
    print("  " + "-" * 60, flush=True)

    if not os.path.exists(json_path):
        print(f"  [ASR] Error: JSON output missing at {json_path}", flush=True)
        return [], language

    with open(json_path, "r", encoding="utf-8", errors="replace") as f:
        data = json.load(f)

    transcription = data.get("transcription", [])
    segments = []

    for item in transcription:
        text = item.get("text", "").strip()
        offsets = item.get("offsets", {})
        s_from = float(offsets.get("from", 0)) / 1000.0
        s_to = float(offsets.get("to", 0)) / 1000.0

        words = []
        for tok in item.get("tokens", []):
            tok_text = tok.get("text", "").strip()
            if not tok_text:
                continue
            tok_offsets = tok.get("offsets", {})
            t_from = float(tok_offsets.get("from", 0)) / 1000.0
            t_to = float(tok_offsets.get("to", 0)) / 1000.0
            words.append(Word(tok_text, t_from, t_to))

        if not words and text:
            words.append(Word(text, s_from, s_to))

        if text:
            segments.append(Segment(text, s_from, s_to, words=words, lang="auto"))

    print(f"  [ASR] Completed: {len(segments)} dialogue segments extracted.", flush=True)
    return segments, "auto"
