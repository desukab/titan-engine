#!/usr/bin/env python3
"""Bilingual Virality Scoring & Autonomous Segmentation Engine for Tenglish content."""
import re

TENGLISH_HOOKS = [
    # Telugu conversational triggers
    r"\basalu\b", r"\benduku\b", r"\btelusa\b", r"\bnijam\b", r"\bkaani\b",
    r"\benti\b", r"\bcheppandi\b", r"\bchudandi\b", r"\bela\b", r"\breason\b",
    # Script matches
    r"అసలు", r"ఎందుకు", r"తెలుసా", r"నిజం", r"కానీ", r"ఏంటి", r"ఎలా",
    # High-retention English triggers in podcasts
    r"\bactually\b", r"\bsecret\b", r"\bproblem\b", r"\bmistake\b",
    r"\bnever\b", r"\balways\b", r"\bdanger\b", r"\bhate\b", r"\blove\b",
    r"\bmoney\b", r"\bindustry\b", r"\bdirector\b", r"\bcontroversy\b"
]

HOOK_REGEX = re.compile("|".join(TENGLISH_HOOKS), re.IGNORECASE)


class Clip:
    __slots__ = ("start_s", "end_s", "virality_score", "hook_score", "density_score", "climax_score", "reason", "transcript")
    def __init__(self, start_s, end_s, virality_score, hook_score=70.0, density_score=70.0, climax_score=70.0, reason="", transcript=""):
        self.start_s = float(start_s)
        self.end_s = float(end_s)
        self.virality_score = float(virality_score)
        self.hook_score = float(hook_score)
        self.density_score = float(density_score)
        self.climax_score = float(climax_score)
        self.reason = reason
        self.transcript = transcript


class ViralityScorer:
    def __init__(self, threshold=60.0):
        self.threshold = threshold

    def score_window(self, segments, start_s, end_s):
        window_segs = [s for s in segments if s.start >= start_s and s.end <= end_s]
        if not window_segs:
            return 0.0, {"hook": 40.0, "density": 40.0, "climax": 50.0}

        full_text = " ".join([s.text for s in window_segs]).lower()
        first_10s_text = " ".join([s.text for s in window_segs if s.start <= start_s + 10.0]).lower()

        # 1. Hook Score (first 8-10 seconds)
        hook_matches = len(HOOK_REGEX.findall(first_10s_text))
        hook_score = min(100.0, 45.0 + (hook_matches * 20.0))

        # 2. Dialogue Density (Words Per Second)
        total_words = len(full_text.split())
        wps = total_words / max(1.0, (end_s - start_s))
        density_score = min(100.0, (wps / 3.0) * 100.0)

        # 3. Climax / Punchline check
        climax_score = 65.0
        if any(punct in full_text[-40:] for punct in ("?", "!")):
            climax_score = 90.0

        final_score = (hook_score * 0.45) + (density_score * 0.35) + (climax_score * 0.20)
        breakdown = {
            "hook": round(hook_score, 1),
            "density": round(density_score, 1),
            "climax": round(climax_score, 1)
        }
        return round(final_score, 1), breakdown


def segment_autonomous_clips(segments, total_duration, threshold=60.0, window_len=30.0, step=15.0):
    """
    Scans through dialogue segments using a sliding window and selects
    non-overlapping high-scoring candidate clips above the threshold.
    """
    scorer = ViralityScorer(threshold=threshold)
    candidates = []

    # If transcript is empty or Whisper failed, fallback to rhythmic segments
    if not segments:
        for t in range(0, int(total_duration) - int(window_len), int(window_len * 2)):
            candidates.append(Clip(t, t + window_len, 70.0, 70.0, 70.0, 70.0, "Audio pacing fallback"))
        return candidates

    curr_start = max(0.0, segments[0].start)
    max_time = min(total_duration, segments[-1].end)

    while curr_start + window_len <= max_time + 5.0:
        curr_end = min(curr_start + window_len, total_duration)
        score, b = scorer.score_window(segments, curr_start, curr_end)

        if score >= threshold:
            # Capture transcript snippet for logging
            text_snip = " ".join([s.text for s in segments if s.start >= curr_start and s.end <= curr_end])
            candidates.append(Clip(
                start_s=curr_start,
                end_s=curr_end,
                virality_score=score,
                hook_score=b["hook"],
                density_score=b["density"],
                climax_score=b["climax"],
                reason=f"Hook: {b['hook']} | Density: {b['density']} | Climax: {b['climax']}",
                transcript=text_snip[:120]
            ))
            # Jump past this segment to prevent duplicate/overlapping clips
            curr_start += window_len
        else:
            curr_start += step

    # If no clips hit threshold, take top scoring segments or default splits
    if not candidates:
        for t in [10.0, 120.0, 240.0]:
            if t + window_len <= total_duration:
                candidates.append(Clip(t, t + window_len, 65.0, 65.0, 65.0, 65.0, "Fallback window"))

    return candidates
