"""Shared helpers for the music-video skill scripts."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import unicodedata
from pathlib import Path

PROJECT_SUBDIRS = ("source", "shots", "analysis", "hyperframes", "output")


def slugify(name: str) -> str:
    """Filesystem-safe slug: lowercase ASCII letters, digits, hyphens; max 60 chars."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")[:60].strip("-")
    return slug or "video"


def project_dirs(root: Path) -> dict[str, Path]:
    """Create the per-run project folders and return them by name."""
    root = Path(root)
    dirs = {name: root / name for name in PROJECT_SUBDIRS}
    for p in dirs.values():
        p.mkdir(parents=True, exist_ok=True)
    return dirs


def run(args: list[str], binary: bool = False):
    """Run a command (argument list, no shell). Return stdout; raise with stderr tail on failure."""
    proc = subprocess.run([str(a) for a in args], capture_output=True)
    if proc.returncode != 0:
        tail = proc.stderr.decode("utf-8", "replace").strip().splitlines()[-12:]
        raise RuntimeError(f"{args[0]} failed (exit {proc.returncode}):\n" + "\n".join(tail))
    return proc.stdout if binary else proc.stdout.decode("utf-8", "replace")


def run_stderr(args: list[str]) -> str:
    """Run a command whose useful output is on stderr (ffmpeg filters); return stderr."""
    proc = subprocess.run([str(a) for a in args], capture_output=True)
    err = proc.stderr.decode("utf-8", "replace")
    if proc.returncode != 0:
        raise RuntimeError(f"{args[0]} failed (exit {proc.returncode}):\n" + "\n".join(err.strip().splitlines()[-12:]))
    return err


def probe(path: Path) -> dict:
    """Duration, frame size and stream presence of a media file, via ffprobe."""
    out = run(["ffprobe", "-v", "error", "-show_entries",
               "format=duration:stream=codec_type,width,height", "-of", "json", str(path)])
    data = json.loads(out)
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    duration = data.get("format", {}).get("duration")
    return {
        "duration": float(duration) if duration not in (None, "N/A") else 0.0,
        "width": int(video["width"]) if video else None,
        "height": int(video["height"]) if video else None,
        "has_audio": any(s.get("codec_type") == "audio" for s in streams),
        "has_video": video is not None,
    }


def free_gb(path: Path) -> float:
    """Free space in GB on the drive that holds `path` (the folder need not exist yet)."""
    p = Path(path).resolve()
    while not p.exists() and p != p.parent:
        p = p.parent
    return shutil.disk_usage(p).free / 1024 ** 3
