#!/usr/bin/env python3
"""Multi-speaker tracking & layout planner for Podcasts and Multi-Person interviews."""
from dataclasses import dataclass
from typing import List, Optional
import numpy as np


@dataclass
class TrackFrame:
    t: float
    cx: float
    cy: float
    h: float
    snap: bool = False


@dataclass
class Track:
    mode: str  # "solo" or "split"
    frames: List[TrackFrame]
    frames_a: List[TrackFrame] = None
    frames_b: List[TrackFrame] = None


class Tracker:
    def __init__(self, cut_timestamps: List[float] = None):
        self.cuts = sorted(cut_timestamps or [])
        self.raw_frames = []

    def feed(self, t: float, box_a, box_b, active: int):
        self.raw_frames.append((t, box_a, box_b, active))

    def plan(self) -> Track:
        if not self.raw_frames:
            return Track("solo", [TrackFrame(0.0, 0.5, 0.0, 0.2, True)])

        # Solo tracking with hard-cut snaps and in-shot EMA smoothing.
        ordered = sorted(self.raw_frames, key=lambda x: x[0])
        solo_frames = []
        last_cx = 0.5
        last_t = ordered[0][0]
        cut_idx = 0
        alpha = 0.35

        for t, a, b, active in ordered:
            target = None
            if a is not None and b is not None:
                target = a if int(active or 0) <= 0 else b
            elif a is not None:
                target = a
            elif b is not None:
                target = b

            if target is not None:
                target_cx, _, _, target_h = target
            else:
                target_cx, target_h = last_cx, 0.25

            crossed_cut = False
            while cut_idx < len(self.cuts) and self.cuts[cut_idx] <= last_t:
                cut_idx += 1
            if cut_idx < len(self.cuts) and last_t < self.cuts[cut_idx] <= t:
                crossed_cut = True

            if crossed_cut:
                last_cx = target_cx
            else:
                last_cx = (alpha * target_cx) + ((1.0 - alpha) * last_cx)

            solo_frames.append(TrackFrame(t, float(np.clip(last_cx, 0.0, 1.0)), 0.0, target_h, crossed_cut))
            last_t = t

        return Track("solo", solo_frames)
