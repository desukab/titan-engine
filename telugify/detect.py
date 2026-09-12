#!/usr/bin/env python3
"""Shot cuts + active-speaker aware face selection."""
import subprocess
import os
import re
import cv2
import numpy as np


def detect_shot_cuts(video_path, threshold=0.28):
    cmd = [
        "ffmpeg", "-i", video_path,
        "-filter:v", f"select='gt(scene,{threshold})',metadata=print:file=-",
        "-f", "null", "-"
    ]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    cuts = [0.0]
    stream = f"{p.stdout}\n{p.stderr}"
    for m in re.finditer(r"pts_time:([0-9]+(?:\.[0-9]+)?)", stream):
        t = round(float(m.group(1)), 3)
        cuts.append(t)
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
        self.prev_top_gray = None
        self.prev_cluster_centers = {"left": None, "right": None}
        self.active_cluster = None
        self.hysteresis_frames = 8
        self.hysteresis_left = 0

    @staticmethod
    def _cluster_label(cx):
        return "left" if cx < 0.5 else "right"

    def _motion_map(self, rgb_frame):
        h = rgb_frame.shape[0]
        top = rgb_frame[:max(1, int(h * 0.5)), :, :]
        top_gray = cv2.cvtColor(top, cv2.COLOR_RGB2GRAY)
        if self.prev_top_gray is None or self.prev_top_gray.shape != top_gray.shape:
            self.prev_top_gray = top_gray
            return np.zeros_like(top_gray, dtype=np.float32)
        motion = cv2.absdiff(top_gray, self.prev_top_gray).astype(np.float32)
        self.prev_top_gray = top_gray
        return motion

    @staticmethod
    def _motion_centroid_x(motion_map):
        if motion_map.size == 0:
            return 0.5
        cols = np.sum(motion_map, axis=0)
        total = float(np.sum(cols))
        if total <= 1e-6:
            return 0.5
        xs = np.arange(cols.shape[0], dtype=np.float32)
        return float(np.sum(xs * cols) / total) / float(cols.shape[0])

    def _score_face_activity(self, face, motion_map, infer_w, infer_h, motion_cx):
        fx, fy, fw, fh = face[:4]
        x0 = int(max(0, min(infer_w - 1, fx)))
        x1 = int(max(x0 + 1, min(infer_w, fx + fw)))
        y0 = int(max(0, min(motion_map.shape[0] - 1, fy)))
        y1 = int(max(y0 + 1, min(motion_map.shape[0], fy + fh)))
        roi = motion_map[y0:y1, x0:x1]
        motion_score = float(np.mean(roi)) if roi.size else 0.0
        cx = (fx + fw / 2.0) / infer_w
        label = self._cluster_label(cx)
        prev = self.prev_cluster_centers.get(label)
        delta_score = 0.0 if prev is None else abs(cx - prev)
        centroid_bias = max(0.0, 1.0 - abs(cx - motion_cx))
        return motion_score + (delta_score * 100.0) + (centroid_bias * 10.0), label, cx

    def detect(self, rgb_frame):
        """
        Uses YuNet to detect faces up to 90° profile angles, returning normalized
        bounding boxes and landmark points.
        """
        h, w, _ = rgb_frame.shape
        motion_map = self._motion_map(rgb_frame)
        motion_cx = self._motion_centroid_x(motion_map)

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

        # Sort faces left→right for stable cluster indexing.
        sorted_faces = sorted(faces, key=lambda f: f[0] + (f[2] / 2.0))

        def norm_box(f):
            fx, fy, fw, fh = f[:4]
            cx = (fx + fw / 2.0) / infer_w
            cy = (fy + fh / 2.0) / infer_h
            return (cx, cy, fw / infer_w, fh / infer_h)

        box_a = norm_box(sorted_faces[0])
        box_b = norm_box(sorted_faces[1]) if len(sorted_faces) > 1 else None
        if box_b is None:
            label = self._cluster_label(box_a[0])
            self.prev_cluster_centers[label] = box_a[0]
            self.active_cluster = label
            self.hysteresis_left = self.hysteresis_frames
            return box_a, None, 0

        scored = []
        for idx, f in enumerate(sorted_faces[:2]):
            score, label, cx = self._score_face_activity(f, motion_map, infer_w, infer_h, motion_cx)
            self.prev_cluster_centers[label] = cx
            scored.append((score, idx, label))

        scored.sort(reverse=True, key=lambda x: x[0])
        top_score, top_idx, top_label = scored[0]
        fallback_idx = 0 if self.active_cluster == "left" else 1

        if self.active_cluster is None:
            self.active_cluster = top_label
            self.hysteresis_left = self.hysteresis_frames
        elif top_label != self.active_cluster:
            if self.hysteresis_left > 0:
                self.hysteresis_left -= 1
            else:
                self.active_cluster = top_label
                self.hysteresis_left = self.hysteresis_frames
        else:
            self.hysteresis_left = self.hysteresis_frames

        active = fallback_idx
        if self.active_cluster == top_label:
            active = top_idx
        return box_a, box_b, active
