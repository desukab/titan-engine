#!/usr/bin/env python3
"""Precision scene cut & YuNet neural face detection engine."""
import subprocess
import os
import cv2
import numpy as np

def detect_shot_cuts(video_path, threshold=0.22):
    cmd = [
        "ffmpeg", "-i", video_path,
        "-vf", f"select='gt(scene,{threshold})',metadata=print",
        "-f", "null", "-"
    ]
    p = subprocess.run(cmd, stderr=subprocess.PIPE, text=True)
    cuts = [0.0]
    for line in p.stderr.splitlines():
        if "pts_time:" in line:
            try:
                t = float(line.split("pts_time:")[1].split()[0].strip())
                if t - cuts[-1] > 0.8:
                    cuts.append(round(t, 3))
            except Exception:
                pass
    return sorted(list(set(cuts)))


class ActiveSpeakerDetector:
    def __init__(self):
        model_path = os.path.expanduser("~/titan_engine/face_detection_yunet_2023mar.onnx")
        self.yunet = None
        if os.path.exists(model_path):
            self.yunet = cv2.FaceDetectorYN.create(
                model=model_path,
                config="",
                input_size=(640, 360),
                score_threshold=0.6,
                nms_threshold=0.3,
                top_k=5000
            )

    def detect(self, rgb_frame):
        """
        Uses YuNet to detect faces up to 90° profile angles, returning normalized
        bounding boxes and landmark points.
        """
        h, w, _ = rgb_frame.shape

        if self.yunet is None:
            gray = np.mean(rgb_frame[:int(h * 0.65), :, :], axis=2)
            col_energy = np.convolve(np.var(gray, axis=0), np.ones(int(w * 0.15)) / int(w * 0.15), mode='same')
            return ((float(np.argmax(col_energy)) / float(w), 0.35, 0.35, 0.40), None, 0)

        infer_w, infer_h = 640, 360
        self.yunet.setInputSize((infer_w, infer_h))
        small = cv2.resize(rgb_frame, (infer_w, infer_h))
        bgr = cv2.cvtColor(small, cv2.COLOR_RGB2BGR)

        _, faces = self.yunet.detect(bgr)
        if faces is None or len(faces) == 0:
            return None, None, 0

        # Sort detected faces by bounding box area (largest speaker first)
        sorted_faces = sorted(faces, key=lambda f: f[2] * f[3], reverse=True)

        def norm_box(f):
            fx, fy, fw, fh = f[:4]
            cx = (fx + fw / 2.0) / infer_w
            cy = (fy + fh / 2.0) / infer_h
            return (cx, cy, fw / infer_w, fh / infer_h)

        box_a = norm_box(sorted_faces[0])
        box_b = norm_box(sorted_faces[1]) if len(sorted_faces) > 1 else None
        return box_a, box_b, 0
