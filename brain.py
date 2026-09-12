#!/usr/bin/env python3
"""Transcript intelligence against local Ollama."""

from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass
from typing import Any


class BrainError(RuntimeError):
    """Raised when transcript analysis fails."""


@dataclass(slots=True)
class ViralClip:
    start: float
    end: float
    score: float
    title: str
    reason: str


def _chunk_segments(segments: list[dict[str, Any]], max_chars: int = 3500) -> list[list[dict[str, Any]]]:
    chunks: list[list[dict[str, Any]]] = []
    curr: list[dict[str, Any]] = []
    curr_len = 0
    for seg in segments:
        snippet = f"[{seg['start']:.2f}-{seg['end']:.2f}] {seg['text']}"
        if curr and curr_len + len(snippet) > max_chars:
            chunks.append(curr)
            curr = []
            curr_len = 0
        curr.append(seg)
        curr_len += len(snippet)
    if curr:
        chunks.append(curr)
    return chunks


def _prompt_for_chunk(chunk: list[dict[str, Any]]) -> str:
    transcript = "\n".join(f"[{s['start']:.2f}-{s['end']:.2f}] {s['text']}" for s in chunk)
    return (
        "You are a viral clip analyst. Return strict JSON only with no markdown.\n"
        "Schema:\n"
        "{\"clips\":[{\"start\":number,\"end\":number,\"score\":number,\"title\":string,\"reason\":string}]}\n"
        "Rules: max 4 clips, score 0-100, end > start, title <= 80 chars.\n"
        "Transcript:\n"
        f"{transcript}"
    )


def _extract_json_candidates(text: str) -> list[str]:
    stripped = text.strip()
    candidates: list[str] = [stripped]

    for block in re.findall(r"```(?:json)?\s*([\s\S]*?)```", stripped, flags=re.IGNORECASE):
        block = block.strip()
        if block:
            candidates.append(block)

    for opener, closer in (("{", "}"), ("[", "]")):
        start = stripped.find(opener)
        while start != -1:
            depth = 0
            in_string = False
            escape = False
            for idx in range(start, len(stripped)):
                ch = stripped[idx]
                if in_string:
                    if escape:
                        escape = False
                    elif ch == "\\":
                        escape = True
                    elif ch == '"':
                        in_string = False
                    continue
                if ch == '"':
                    in_string = True
                elif ch == opener:
                    depth += 1
                elif ch == closer:
                    depth -= 1
                    if depth == 0:
                        candidate = stripped[start : idx + 1].strip()
                        if candidate:
                            candidates.append(candidate)
                        break
            start = stripped.find(opener, start + 1)

    deduped: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        if candidate not in seen:
            seen.add(candidate)
            deduped.append(candidate)
    return deduped


def _parse_clips(raw: str) -> list[dict[str, Any]]:
    for candidate in _extract_json_candidates(raw):
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue

        if isinstance(parsed, dict):
            clips = parsed.get("clips")
        elif isinstance(parsed, list):
            clips = parsed
        else:
            continue

        if not isinstance(clips, list):
            continue

        normalized: list[dict[str, Any]] = []
        for item in clips:
            if isinstance(item, dict):
                normalized.append(item)
                continue
            if isinstance(item, str):
                try:
                    nested = json.loads(item)
                except json.JSONDecodeError:
                    continue
                if isinstance(nested, dict):
                    normalized.append(nested)
        if normalized:
            return normalized

    raise BrainError("Failed to parse Ollama clips payload")


def _validate_clip(item: dict[str, Any]) -> ViralClip | None:
    required = {"start", "end", "score", "title", "reason"}
    if not required.issubset(item.keys()):
        return None
    try:
        start = float(item["start"])
        end = float(item["end"])
        score = max(0.0, min(100.0, float(item["score"])))
        title = str(item["title"]).strip()[:80]
        reason = str(item["reason"]).strip()
    except Exception:
        return None
    if end <= start or not title or not reason:
        return None
    return ViralClip(start=start, end=end, score=score, title=title, reason=reason)


def _call_ollama(prompt: str, model: str, endpoint: str) -> str:
    payload = json.dumps({"model": model, "prompt": prompt, "stream": False}).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        raise BrainError(f"Failed to reach Ollama endpoint: {exc}") from exc

    response = body.get("response", "")
    if not response:
        raise BrainError("Ollama returned an empty response")
    return response


def extract_top_viral_clips(
    transcript_payload: dict[str, Any],
    top_k: int = 5,
    model: str = "qwen2.5:7b",
    endpoint: str = "http://localhost:11434/api/generate",
) -> list[ViralClip]:
    segments = transcript_payload.get("segments") or []
    if not segments:
        raise BrainError("Transcript has no segments")

    all_candidates: list[ViralClip] = []
    for chunk in _chunk_segments(segments):
        raw = _call_ollama(_prompt_for_chunk(chunk), model=model, endpoint=endpoint)
        clips = _parse_clips(raw)
        for item in clips:
            clip = _validate_clip(item)
            if clip:
                all_candidates.append(clip)

    deduped: list[ViralClip] = []
    for clip in sorted(all_candidates, key=lambda c: c.score, reverse=True):
        overlaps = any(not (clip.end <= d.start or clip.start >= d.end) for d in deduped)
        if not overlaps:
            deduped.append(clip)
        if len(deduped) >= top_k:
            break

    if not deduped:
        raise BrainError("No valid viral clips were returned")
    return deduped
