#!/usr/bin/env python3
"""Resolution-Aware YuNet Face Tracking Reframer."""
import os
import cv2
import numpy as np
import subprocess
from . import config
from .probe import get_video_info

YUNET_PATH = os.path.expanduser("~/titan_engine/models/face_detection_yunet_2023mar.onnx")

def get_detector(w=320, h=180):
    if not os.path.exists(YUNET_PATH):
        return None
    return cv2.FaceDetectorYN.create(
        model=YUNET_PATH,
        config="",
        input_size=(w, h),
        score_threshold=0.35,
        nms_threshold=0.3,
        top_k=5
    )

def build_smart_filtergraph(video_path, start_s, dur_s):
    info = get_video_info(video_path)
    src_w = info["width"]
    src_h = info["height"]

    # Normalize scale prefix for FFmpeg (downscale 4K to 1080p working base)
    if src_w > 1920:
        scale_prefix = "[0:v]scale=1920:1080:flags=lanczos,"
        base_w, base_h = 1920, 1080
    else:
        scale_prefix = "[0:v]"
        base_w, base_h = src_w, src_h

    detector = get_detector(320, 180)
    samples = 5
    step = dur_s / float(samples)
    crop_w = int(base_h * (9 / 16)) # 607
    crop_h = base_h               # 1080
    max_crop_x = base_w - crop_w
    centers_x = []

    if detector is not None:
        for i in range(samples):
            t_off = start_s + (i * step)
            # Sample downscaled proxy frame for fast face detection
            cmd = [
                config.FFMPEG, "-y",
                "-ss", f"{t_off:.2f}",
                "-i", video_path,
                "-vframes", "1",
                "-vf", f"scale={base_w}:{base_h},scale=320:180",
                "-f", "image2pipe", "-vcodec", "rawvideo", "-pix_fmt", "bgr24", "-"
            ]
            p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            raw = p.stdout
            if len(raw) == 320 * 180 * 3:
                img = np.frombuffer(raw, dtype=np.uint8).reshape((180, 320, 3))
                _, faces = detector.detect(img)
                if faces is not None and len(faces) > 0:
                    best = max(faces, key=lambda f: f[2] * f[3])
                    fx = float(best[0])
                    fw = float(best[2])
                    fc_x = fx + (fw / 2.0)
                    centers_x.append(fc_x / 320.0)

    # Compute stable target position from face tracking, fallback to speaker anchor
    if centers_x:
        norm_x = float(np.median(centers_x))
        target_x = int((norm_x * base_w) - (crop_w / 2))
        clamped_x = max(0, min(target_x, max_crop_x))
    else:
        clamped_x = int(base_w * 0.44)  # default host anchor position

    return (
        f"{scale_prefix}"
        f"crop={crop_w}:{crop_h}:{clamped_x}:0,"
        f"scale=1080:1920[outv]"
    )
