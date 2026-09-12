#!/usr/bin/env python3
"""EMA-smoothed face tracking and crop expression builder."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2


class VisionError(RuntimeError):
    """Raised when vision processing fails."""


@dataclass(slots=True)
class CropPlan:
    crop_x_expr: str
    crop_width_expr: str
    crop_height_expr: str
    frame_width: int
    frame_height: int


def _detect_face_center(detector: Any, frame) -> float | None:
    h, w = frame.shape[:2]
    if detector is None:
        return None

    if hasattr(detector, "setInputSize"):
        small = cv2.resize(frame, (640, 360))
        detector.setInputSize((640, 360))
        _, faces = detector.detect(small)
        if faces is None or len(faces) == 0:
            return None
        best = max(faces, key=lambda f: f[2] * f[3])
        x, _, fw, _ = best[:4]
        center = (x + fw / 2.0) / 640.0
        return max(0.0, min(1.0, float(center)))

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    faces = detector.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4, minSize=(50, 50))
    if len(faces) == 0:
        return None
    x, _, fw, _ = max(faces, key=lambda b: b[2] * b[3])
    center = (x + fw / 2.0) / float(w)
    return max(0.0, min(1.0, float(center)))


def _make_detector(yunet_model: str | Path | None = None) -> Any:
    if yunet_model:
        model_path = Path(yunet_model).expanduser().resolve()
    else:
        model_path = Path(__file__).resolve().parent / "face_detection_yunet_2023mar.onnx"

    if model_path.exists():
        return cv2.FaceDetectorYN.create(
            model=str(model_path),
            config="",
            input_size=(640, 360),
            score_threshold=0.55,
            nms_threshold=0.3,
            top_k=8,
        )

    cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    return cascade if not cascade.empty() else None


def build_crop_plan(
    video_path: str | Path,
    start: float,
    end: float,
    sample_fps: float = 4.0,
    ema_alpha: float = 0.2,
    yunet_model: str | Path | None = None,
) -> CropPlan:
    src = Path(video_path).expanduser().resolve()
    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        raise VisionError(f"Unable to open video: {src}")

    frame_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    frame_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    if frame_width <= 0 or frame_height <= 0:
        cap.release()
        raise VisionError("Video has invalid dimensions")

    detector = _make_detector(yunet_model)
    dt = 1.0 / max(0.5, sample_fps)
    t = max(0.0, start)

    points: list[tuple[float, float]] = []
    ema_center = 0.5
    has_face = False

    while t < end:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
        ok, frame = cap.read()
        if not ok:
            break
        detected_center = _detect_face_center(detector, frame)
        if detected_center is not None:
            has_face = True
            ema_center = (ema_alpha * detected_center) + ((1.0 - ema_alpha) * ema_center)
        points.append((t - start, ema_center))
        t += dt

    cap.release()

    crop_w_expr = "min(iw,ih*9/16)"
    crop_h_expr = "ih"

    if not has_face or not points:
        return CropPlan(
            crop_x_expr="(iw-min(iw,ih*9/16))/2",
            crop_width_expr=crop_w_expr,
            crop_height_expr=crop_h_expr,
            frame_width=frame_width,
            frame_height=frame_height,
        )

    lines: list[str] = []
    prev_t, prev_center = points[0]
    prev_x = f"clip({prev_center:.5f}*iw-{crop_w_expr}/2,0,iw-{crop_w_expr})"
    for curr_t, curr_center in points[1:]:
        curr_x = f"clip({curr_center:.5f}*iw-{crop_w_expr}/2,0,iw-{crop_w_expr})"
        if curr_t <= prev_t:
            continue
        segment = f"{prev_x} + ({curr_x}-{prev_x})*((t-{prev_t:.3f})/{(curr_t - prev_t):.3f})"
        lines.append((f"if(lt(t,{curr_t:.3f}),{segment},"))
        prev_t, prev_x = curr_t, curr_x

    expr = "".join(lines) + prev_x + (")" * len(lines))
    return CropPlan(
        crop_x_expr=expr,
        crop_width_expr=crop_w_expr,
        crop_height_expr=crop_h_expr,
        frame_width=frame_width,
        frame_height=frame_height,
    )
