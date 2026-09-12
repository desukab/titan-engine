#!/usr/bin/env python3
"""Secure ingest helpers for Titan Engine."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable


class IngestError(RuntimeError):
    """Raised when media ingest fails."""


@dataclass(slots=True)
class DownloadSession:
    root_dir: Path
    downloads_dir: Path
    outputs_dir: Path
    transcripts_dir: Path
    temp_dir: Path
    temp_paths: list[Path] = field(default_factory=list)


@dataclass(slots=True)
class DownloadedMedia:
    source_path: Path
    source_id: str
    title: str
    session: DownloadSession


def create_session_dirs(base_dir: str | Path) -> DownloadSession:
    base = Path(base_dir).expanduser().resolve()
    downloads = base / "downloads"
    outputs = base / "outputs"
    transcripts = base / "transcripts"
    temp_dir = Path(tempfile.mkdtemp(prefix="titan_tmp_", dir=str(base)))
    for d in (base, downloads, outputs, transcripts, temp_dir):
        d.mkdir(parents=True, exist_ok=True)
    return DownloadSession(base, downloads, outputs, transcripts, temp_dir)


def _stable_id(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def _run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, text=True, capture_output=True)
    if proc.returncode != 0:
        raise IngestError(proc.stderr.strip() or "Command failed")


def download_youtube(
    url: str,
    session: DownloadSession,
    cookies_file: str | Path | None = None,
    cookies_from_browser: str | None = None,
) -> DownloadedMedia:
    if not url.strip():
        raise IngestError("Empty YouTube URL")

    output_template = session.downloads_dir / "%(id)s.%(ext)s"
    cmd = [
        "yt-dlp",
        "--no-playlist",
        "--no-warnings",
        "--restrict-filenames",
        "--merge-output-format",
        "mp4",
        "-f",
        "bestvideo[height<=2160]+bestaudio/best",
        "-o",
        str(output_template),
        url,
    ]
    if cookies_file:
        cookie_path = Path(cookies_file).expanduser().resolve()
        if not cookie_path.exists():
            raise IngestError(f"Cookies file not found: {cookie_path}")
        cmd.extend(["--cookies", str(cookie_path)])
    if cookies_from_browser:
        cmd.extend(["--cookies-from-browser", cookies_from_browser])

    _run(cmd)

    id_probe = subprocess.run(
        ["yt-dlp", "--print", "id", "--skip-download", url],
        text=True,
        capture_output=True,
        check=False,
    )
    video_id = id_probe.stdout.strip() if id_probe.returncode == 0 and id_probe.stdout.strip() else _stable_id(url)

    matches = sorted(session.downloads_dir.glob(f"{video_id}.*"))
    if not matches:
        raise IngestError("yt-dlp reported success but no media file was created")

    media_path = matches[0]
    session.temp_paths.append(media_path)
    return DownloadedMedia(source_path=media_path, source_id=video_id, title=video_id, session=session)


def register_temp_paths(session: DownloadSession, paths: Iterable[str | Path]) -> None:
    for path in paths:
        p = Path(path)
        if p.exists():
            session.temp_paths.append(p)


def cleanup_session(session: DownloadSession, keep_outputs: bool = True) -> None:
    protected = {session.outputs_dir.resolve()} if keep_outputs else set()

    for path in reversed(session.temp_paths):
        p = path.resolve()
        if any(str(p).startswith(str(prot)) for prot in protected):
            continue
        if p.is_file():
            p.unlink(missing_ok=True)
        elif p.is_dir():
            shutil.rmtree(p, ignore_errors=True)

    if session.temp_dir.exists():
        shutil.rmtree(session.temp_dir, ignore_errors=True)
