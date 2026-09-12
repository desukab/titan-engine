#!/usr/bin/env python3
"""Model store: cached downloads for face cascade + on-device ASR / diarization."""
import os
import sys
import tarfile
import urllib.request

from . import config


def _download(url, dest, label, timeout=120):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if os.path.exists(dest) and os.path.getsize(dest) > 4096:
        return dest
    print(f"  [>] {label}: downloading {url}")
    tmp = dest + ".part"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "telugify/0.1"})
        with urllib.request.urlopen(req, timeout=timeout) as r, open(tmp, "wb") as f:
            shutil = sys.modules["shutil"]
            shutil.copyfileobj(r, f)
        os.replace(tmp, dest)
    except Exception as e:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise RuntimeError(f"{label} download failed: {e}") from e
    print(f"  [✓] {label}: {os.path.getsize(dest)//1024} KiB cached")
    return dest


def _extract(archive, dest_dir):
    os.makedirs(dest_dir, exist_ok=True)
    with tarfile.open(archive) as t:
        t.extractall(dest_dir)
    return dest_dir


def ensure_face_cascade():
    if os.path.exists(config.HAAR_CASCADE):
        return config.HAAR_CASCADE
    _download(config.HAAR_CASCADE_URL, config.HAAR_CASCADE, "face cascade")
    return config.HAAR_CASCADE


def resolve_asr(name):
    """Return dict with encoder/decoder/tokens paths or None if not installed."""
    spec = config.ASR_MODELS.get(name)
    if not spec:
        return None
    base = os.path.join(config.MODEL_DIR, name)
    found = {}
    for f in spec["files"]:
        p = os.path.join(base, f)
        if os.path.exists(p):
            found[f] = p
    return found if len(found) == len(spec["files"]) else None


def ensure_asr(name):
    import shutil
    spec = config.ASR_MODELS.get(name)
    if not spec:
        raise ValueError(f"unknown ASR model: {name}")
    if resolve_asr(name):
        return resolve_asr(name)
    archive = os.path.join(config.MODEL_DIR, f"sherpa-onnx-{name}.tar.bz2")
    _download(spec["url"], archive, f"ASR model {name}")
    _extract(archive, config.MODEL_DIR)
    return resolve_asr(name)


def resolve_diarize(name="resnet34"):
    spec = config.DIARIZE_MODELS.get(name)
    if not spec:
        return None
    base = os.path.join(config.MODEL_DIR, name)
    found = {f: os.path.join(base, f) for f in spec["files"]
             if os.path.exists(os.path.join(base, f))}
    return found if found else None


def ensure_diarize(name="resnet34"):
    spec = config.DIARIZE_MODELS.get(name)
    if not spec:
        raise ValueError(f"unknown diarize model: {name}")
    if resolve_diarize(name):
        return resolve_diarize(name)
    archive = os.path.join(config.MODEL_DIR, f"diarize-{name}.tar.bz2")
    _download(spec["url"], archive, f"diarization model {name}")
    _extract(archive, config.MODEL_DIR)
    return resolve_diarize(name)