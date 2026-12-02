"""Check that every tool the music-video skill needs is available, and that there is disk space.

Usage: python preflight.py [--project <project folder>]
       exit 0 = ready, exit 1 = something missing or too little disk space

Rendering needs free space both in the project folder and in the system temp folder.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # works under `python -I`

from common import free_gb

NEED_GB = 5.0


def _version(cmd: list[str]) -> str | None:
    exe = shutil.which(cmd[0])
    if not exe:
        return None
    try:
        out = subprocess.run([exe, *cmd[1:]], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    lines = (out.stdout or out.stderr).strip().splitlines()
    return lines[0] if lines else "unknown"


def check() -> tuple[dict[str, str], list[str]]:
    found, missing = {}, []
    for name, cmd in (("yt-dlp", ["yt-dlp", "--version"]), ("ffmpeg", ["ffmpeg", "-version"]),
                      ("ffprobe", ["ffprobe", "-version"]), ("node", ["node", "--version"])):
        v = _version(cmd)
        if v is None:
            missing.append(f"{name}: not found on PATH")
        else:
            found[name] = v
    if "node" in found:
        m = re.match(r"v(\d+)", found["node"])
        if not m or int(m.group(1)) < 22:
            missing.append(f"node: need version 22 or newer, found {found['node']}")
    for mod, label in (("numpy", "numpy"), ("PIL", "Pillow")):
        try:
            found[label] = __import__(mod).__version__
        except ImportError:
            missing.append(f"{label}: Python package not installed")
    return found, missing


def space_problems(paths: list[Path], need_gb: float = NEED_GB) -> list[str]:
    """One message per folder whose drive has less than `need_gb` free."""
    out = []
    for p in paths:
        free = free_gb(p)
        if free < need_gb:
            out.append(f"{p}: {free:.1f} GB free, need about {need_gb:g} GB")
    return out


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and (len(args) != 2 or args[0] != "--project"):
        sys.exit(__doc__)
    found, missing = check()
    folders = [Path(tempfile.gettempdir())] + ([Path(args[1])] if args else [])
    missing += [f"disk space: {m}" for m in space_problems(folders)]
    for k, v in found.items():
        print(f"ok  {k}: {v}")
    for m in missing:
        print(f"MISSING  {m}")
    sys.exit(1 if missing else 0)
