#!/usr/bin/env python3
"""System tool resolution helpers."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Optional


def _is_executable_ffmpeg(path: str) -> bool:
    try:
        result = subprocess.run(
            [path, "-version"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
        return result.returncode == 0
    except Exception:
        return False


def resolve_ffmpeg() -> Optional[str]:
    """Resolve ffmpeg executable path with env override and Windows fallback."""
    env_bin = os.getenv("FFMPEG_BIN")
    if env_bin:
        p = Path(env_bin).expanduser()
        if p.exists() and _is_executable_ffmpeg(str(p)):
            return str(p)

    for name in ("ffmpeg", "ffmpeg.exe"):
        found = shutil.which(name)
        if found and _is_executable_ffmpeg(found):
            return found

    windows_candidates = [
        Path("/mnt/c/ffmpeg/bin/ffmpeg.exe"),
        Path("/mnt/c/Program Files/ffmpeg/bin/ffmpeg.exe"),
        Path("/mnt/c/Program Files (x86)/ffmpeg/bin/ffmpeg.exe"),
    ]
    for candidate in windows_candidates:
        if candidate.exists() and _is_executable_ffmpeg(str(candidate)):
            return str(candidate)

    # Python package fallback (portable binary)
    try:
        import imageio_ffmpeg

        packaged = imageio_ffmpeg.get_ffmpeg_exe()
        if packaged and _is_executable_ffmpeg(packaged):
            return packaged
    except Exception:
        pass

    return None
