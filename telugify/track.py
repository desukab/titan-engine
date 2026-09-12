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
        self.cuts = cut_timestamps or []
        self.raw_frames = []

    def feed(self, t: float, box_a, box_b, active: int):
        self.raw_frames.append((t, box_a, box_b, active))

    def plan(self) -> Track:
        if not self.raw_frames:
            return Track("solo", [TrackFrame(0.0, 0.5, 0.35, 0.2, True)])

        # Determine if scene is multi-speaker (podcast 2-shot)
        has_two_people = sum(1 for _, a, b, _ in self.raw_frames if a is not None and b is not None)
        multi_person_ratio = has_two_people / max(1, len(self.raw_frames))

        # If 2 subjects are visible for more than 40% of the duration, use stacked podcast layout
        if multi_person_ratio >= 0.40:
            frames_a = []
            frames_b = []
            for t, a, b, _ in self.raw_frames:
                # Left speaker vs Right speaker clustering
                p1 = a if a else (0.28, 0.35, 0.25, 0.3)
                p2 = b if b else (0.72, 0.35, 0.25, 0.3)
                if p1[0] > p2[0]:
                    p1, p2 = p2, p1

                frames_a.append(TrackFrame(t, p1[0], p1[1], p1[3], False))
                frames_b.append(TrackFrame(t, p2[0], p2[1], p2[3], False))

            return Track("split", [], frames_a, frames_b)

        # Otherwise, solo tracking with dead-zone smoothing
        solo_frames = []
        last_cx = 0.5
        for t, a, _, _ in self.raw_frames:
            if a is not None:
                cx, cy, _, h = a
                # Dead-zone hysteresis (10% threshold)
                if abs(cx - last_cx) > 0.08:
                    last_cx = last_cx * 0.85 + cx * 0.15
            snap = any(abs(t - c) < 0.25 for c in self.cuts)
            solo_frames.append(TrackFrame(t, last_cx, 0.35, 0.25, snap))

        return Track("solo", solo_frames)
