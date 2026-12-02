"""Download one YouTube video (picture only, up to 1080p) into the project's source folder.

Usage: python download.py <url> <source_dir>
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # works under `python -I`

from common import run

FORMAT = "bestvideo[height<=1080][vcodec^=avc1]/bestvideo[height<=1080]/best[height<=1080]"


def build_command(url: str, source_dir: Path) -> list[str]:
    return [
        "yt-dlp", "--no-playlist", "--playlist-items", "1", "--force-overwrites",
        "--restrict-filenames", "--no-progress",
        "-f", FORMAT,
        "-o", str(Path(source_dir) / "source.%(ext)s"),
        url,
    ]


def clear_previous(source_dir: Path) -> None:
    """Remove an earlier download so a new link never silently reuses old footage."""
    for old in Path(source_dir).glob("source.*"):
        old.unlink()


def download(url: str, source_dir: Path) -> Path:
    source_dir = Path(source_dir)
    source_dir.mkdir(parents=True, exist_ok=True)
    clear_previous(source_dir)
    run(build_command(url, source_dir))
    files = sorted(p for p in source_dir.glob("source.*") if p.suffix not in (".part", ".ytdl"))
    if not files:
        raise RuntimeError("yt-dlp finished but no source file was written")
    return files[0]


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    try:
        print(download(sys.argv[1], Path(sys.argv[2])))
    except RuntimeError as e:
        sys.exit(f"Download failed: {e}")
