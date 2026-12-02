"""Create the project folder for one music video and print its path.

Usage: python setup_project.py "<song title>" [--root <folder>]      default root: ./music-videos
       python setup_project.py "<song title>" --project <folder>     use exactly this folder

Without --project the folder is <root>/<slug of the title>. If that folder already holds
files from another run, a numbered folder (<slug>-2, <slug>-3 ...) is used instead, so one
video never picks up another video's footage.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # works under `python -P`

from common import project_dirs, slugify


def _has_files(folder: Path) -> bool:
    return folder.exists() and any(p.is_file() for p in folder.rglob("*"))


def choose_folder(title: str, root: Path | None = None, project: Path | None = None) -> Path:
    if project is not None:
        folder = Path(project)
    else:
        base = Path(root if root is not None else "music-videos") / slugify(title)
        folder, n = base, 2
        while _has_files(folder):
            folder, n = base.with_name(f"{base.name}-{n}"), n + 1
    project_dirs(folder)
    return folder


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Create the project folder for one music video.")
    ap.add_argument("title")
    ap.add_argument("--root", type=Path)
    ap.add_argument("--project", type=Path)
    a = ap.parse_args()
    print(choose_folder(a.title, a.root, a.project).resolve())
