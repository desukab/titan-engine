#!/usr/bin/env python3
"""On-device Telugu ASR with anti-hallucination scrubbing."""
import os
import re
import wave
import subprocess
from collections import Counter
from dataclasses import dataclass
from typing import List, Tuple

import numpy as np

from . import config


@dataclass
class Word:
    text: str
    start: float
    end: float


@dataclass
class Segment:
    text: str
    start: float
    end: float
    words: List[Word]
    speaker: str = None
    lang: str = "te"


_LOOP_TOKENS = {"rai", "laee", "paspoda", "mainwanna", "lego", "...", "?"}


def _resolve_whisper_paths() -> Tuple[str, str, str]:
    env_dir = os.getenv("TELUGIFY_WHISPER_DIR")
    candidates = [
        env_dir,
        os.path.join(config.MODEL_DIR, "whisper-base"),
        os.path.join(config.MODEL_DIR, "asr-whisper-base"),
        os.path.expanduser("~/.cache/telugify/models/whisper-base"),
    ]
    for d in candidates:
        if not d:
            continue
        enc = os.path.join(d, "base-encoder.int8.onnx")
        dec = os.path.join(d, "base-decoder.int8.onnx")
        tok = os.path.join(d, "tokens.txt")
        if all(os.path.exists(p) for p in (enc, dec, tok)):
            return enc, dec, tok
    raise FileNotFoundError(
        "Missing whisper int8 model files (base-encoder.int8.onnx, base-decoder.int8.onnx, tokens.txt)."
    )


def _extract_full_wav(video_path, out_wav):
    cmd = [
        config.FFMPEG,
        "-y",
        "-i",
        video_path,
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        out_wav,
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    return out_wav


def _load_wav_float32(wav_path):
    with wave.open(wav_path, "rb") as wf:
        sr = wf.getframerate()
        n = wf.getnframes()
        pcm = wf.readframes(n)
    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
    return sr, samples


def _build_telugu_recognizer():
    import sherpa_onnx

    enc, dec, tok = _resolve_whisper_paths()
    # Preferred API path requested by production spec.
    try:
        return sherpa_onnx.OfflineRecognizer.from_whisper(
            encoder=enc,
            decoder=dec,
            tokens=tok,
            language="te",
            num_threads=4,
        )
    except TypeError:
        return sherpa_onnx.OfflineRecognizer.from_whisper(
            enc,
            dec,
            tok,
            "te",
            4,
        )


def _tokenize_words(text):
    return re.findall(r"[A-Za-z\u0C00-\u0C7F0-9']+", text.lower())


def _is_hallucinated(text):
    if not text:
        return True

    low = text.lower().strip()
    words = _tokenize_words(low)
    if not words:
        return True

    counts = Counter(words)
    top2_ratio = sum(v for _, v in counts.most_common(2)) / float(len(words))
    if top2_ratio > 0.35:
        return True

    if any(w in _LOOP_TOKENS for w in words) or "..." in low:
        return True

    chars = [c for c in text if not c.isspace()]
    if chars:
        bad = 0
        for c in chars:
            is_telugu = "\u0C00" <= c <= "\u0C7F"
            is_latin = ("a" <= c.lower() <= "z")
            is_digit_or_punct = c.isdigit() or c in ".,!?'\"-:;()[]{}"
            if not (is_telugu or is_latin or is_digit_or_punct):
                bad += 1
        if (bad / float(len(chars))) > 0.20:
            return True

    return False


def _estimate_word_times(text, start_s, end_s):
    words = _tokenize_words(text)
    if not words:
        return []
    dur = max(0.01, end_s - start_s)
    step = dur / max(1, len(words))
    out = []
    cur = start_s
    for w in words:
        nxt = min(end_s, cur + step)
        out.append(Word(w, cur, nxt))
        cur = nxt
    return out


def transcribe_video_whisper_cpp(video_path, scratch_dir=None, language="te"):
    """Compatibility entrypoint using sherpa-onnx OfflineRecognizer whisper backend."""
    scratch = scratch_dir or config.SCRATCH
    os.makedirs(scratch, exist_ok=True)

    wav_path = os.path.join(scratch, "audio_16k_full.wav")
    if not os.path.exists(wav_path) or os.path.getsize(wav_path) < 1000:
        _extract_full_wav(video_path, wav_path)

    sr, samples = _load_wav_float32(wav_path)

    try:
        recognizer = _build_telugu_recognizer()
    except Exception:
        return [], "te"

    stream = recognizer.create_stream()
    stream.accept_waveform(sample_rate=sr, waveform=samples)
    recognizer.decode_stream(stream)

    result = recognizer.get_result(stream)
    text = ""
    if isinstance(result, str):
        text = result.strip()
    else:
        text = getattr(result, "text", "").strip()

    if _is_hallucinated(text):
        return [], "te"

    duration_s = len(samples) / float(max(1, sr))
    words = _estimate_word_times(text, 0.0, duration_s)
    segment = Segment(text=text, start=0.0, end=duration_s, words=words, lang="te")
    return [segment], "te"
