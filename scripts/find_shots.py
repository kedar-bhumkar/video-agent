"""Split a source video into candidate shots, score them, and write contact sheets.

Usage: python find_shots.py <video> <shots_dir> <candidates.json>

<shots_dir> must be the project's `shots` folder: thumbnails go to shots/thumbs,
contact sheets to shots/sheets.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))  # works under `python -I`

from common import probe, run, run_stderr

SCENE_THRESHOLD = 0.3
MIN_SHOT = 1.0
MAX_SHOT = 6.0
EDGE_TRIM = 0.2
MIN_BRIGHTNESS = 0.08
SHARPNESS_PERCENTILE = 10
MIN_FOR_PERCENTILE = 20      # with few shots a percentile cut would always drop one
ANALYSIS_SIZE = (320, 180)
MAX_ANALYSIS_FRAMES = 2400
THUMB = (384, 216)
GRID = (5, 4)
THUMB_FILTER = (f"scale={THUMB[0]}:{THUMB[1]}:force_original_aspect_ratio=decrease,"
                f"pad={THUMB[0]}:{THUMB[1]}:(ow-iw)/2:(oh-ih)/2:black")
DUPLICATE_DIFF = 0.02        # mean grey difference below which two shots count as the same footage


def aspect_warning(width: int, height: int) -> str | None:
    """A sentence for the user when the source is not 16:9, else None."""
    ratio = width / height
    if abs(ratio - 16 / 9) < 0.06:
        return None
    if ratio < 1:
        return (f"Source is vertical ({width}x{height}), not 16:9: full-frame shots keep only a centre band "
                "and look soft. Prefer a landscape source.")
    shape = "4:3" if abs(ratio - 4 / 3) < 0.06 else f"{ratio:.2f}:1"
    return f"Source is {shape} ({width}x{height}), not 16:9: full-frame shots are cropped top and bottom."


def _scene_cuts(video: Path) -> list[float]:
    err = run_stderr(["ffmpeg", "-hide_banner", "-i", str(video), "-an", "-vf",
                      f"scale=320:-2,select='gt(scene,{SCENE_THRESHOLD})',showinfo", "-f", "null", "-"])
    return sorted(float(m) for m in re.findall(r"pts_time:\s*([0-9.]+)", err))


def _segments(cuts: list[float], duration: float) -> list[tuple[float, float, int]]:
    """(start, end, scene number); long scenes are split into chunks that share a scene number."""
    bounds = [0.0] + [c for c in cuts if 0 < c < duration] + [duration]
    out = []
    for scene, (a, b) in enumerate(zip(bounds, bounds[1:])):
        a, b = a + EDGE_TRIM, b - EDGE_TRIM
        if b - a < MIN_SHOT:
            continue
        n = int(np.ceil((b - a) / MAX_SHOT))
        step = (b - a) / n
        out += [(a + i * step, a + (i + 1) * step, scene) for i in range(n)]
    return [(round(a, 3), round(b, 3), scene) for a, b, scene in out if b - a >= MIN_SHOT]


def _analysis_frames(video: Path, duration: float) -> tuple[np.ndarray, float]:
    """Low-res grey frames sampled across the video, and the sampling rate used."""
    fps = min(4.0, MAX_ANALYSIS_FRAMES / max(duration, 1.0))
    w, h = ANALYSIS_SIZE
    raw = run(["ffmpeg", "-v", "error", "-i", str(video), "-an", "-vf",
               f"fps={fps:.4f},scale={w}:{h},format=gray", "-f", "rawvideo", "-"], binary=True)
    n = len(raw) // (w * h)
    return np.frombuffer(raw[:n * w * h], dtype=np.uint8).reshape(n, h, w).astype(np.float32) / 255.0, fps


def _laplacian_var(img: np.ndarray) -> float:
    lap = (-4 * img[1:-1, 1:-1] + img[:-2, 1:-1] + img[2:, 1:-1] + img[1:-1, :-2] + img[1:-1, 2:])
    return float(lap.var())


def _contact_sheets(shots: list[dict], shots_dir: Path) -> None:
    sheets = shots_dir / "sheets"
    sheets.mkdir(parents=True, exist_ok=True)
    for old in sheets.glob("sheet_*.jpg"):
        old.unlink()
    cols, rows = GRID
    font = ImageFont.load_default(size=24)
    per = cols * rows
    for page in range(0, len(shots), per):
        sheet = Image.new("RGB", (cols * THUMB[0], rows * THUMB[1]), (16, 16, 16))
        draw = ImageDraw.Draw(sheet)
        for i, s in enumerate(shots[page:page + per]):
            x, y = (i % cols) * THUMB[0], (i // cols) * THUMB[1]
            with Image.open(shots_dir / "thumbs" / f"{s['id']}.jpg") as t:
                sheet.paste(t.convert("RGB").resize(THUMB), (x, y))
            label = f"{s['id']}  {s['duration']:.1f}s"
            draw.rectangle([x, y, x + 12 + draw.textlength(label, font=font), y + 32], fill=(0, 0, 0))
            draw.text((x + 6, y + 3), label, fill=(255, 255, 0), font=font)
        sheet.save(sheets / f"sheet_{page // per + 1:02d}.jpg", quality=88)


def _corner_sheet(video: Path, duration: float, shots_dir: Path) -> None:
    """The four corners of a mid-video frame at full detail, for spotting logos and watermarks."""
    sheets = shots_dir / "sheets"
    sheets.mkdir(parents=True, exist_ok=True)
    frame = sheets / "_frame.png"
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{duration / 2:.3f}", "-i", str(video),
         "-frames:v", "1", str(frame)])
    with Image.open(frame) as im:
        im = im.convert("RGB")
        w, h = im.size
        cw, ch = w // 4, h // 4
        tile = (480, 270)
        sheet = Image.new("RGB", (tile[0] * 2, tile[1] * 2), (16, 16, 16))
        corners = [(0, 0), (w - cw, 0), (0, h - ch), (w - cw, h - ch)]
        for i, (x, y) in enumerate(corners):
            part = im.crop((x, y, x + cw, y + ch)).resize(tile, Image.LANCZOS)
            sheet.paste(part, ((i % 2) * tile[0], (i // 2) * tile[1]))
        sheet.save(sheets / "corners.jpg", quality=92)
    frame.unlink()


def find_shots(video: Path, shots_dir: Path) -> list[dict]:
    video, shots_dir = Path(video), Path(shots_dir)
    info = probe(video)
    if not info["has_video"] or info["duration"] <= 0:
        raise RuntimeError(f"{video} has no usable video stream")
    duration = info["duration"]
    frames, fps = _analysis_frames(video, duration)
    if len(frames) == 0:
        raise RuntimeError(f"Could not decode frames from {video}")

    scored = []
    seen_mids: list[tuple[np.ndarray, int]] = []
    for start, end, scene in _segments(_scene_cuts(video), duration):
        i0 = min(int(round(start * fps)), len(frames) - 1)
        i1 = min(max(int(round(end * fps)) - 1, i0), len(frames) - 1)
        mid = frames[(i0 + i1) // 2]
        if any(other != scene and float(np.abs(mid - seen).mean()) < DUPLICATE_DIFF
               for seen, other in seen_mids):
            continue                       # the same footage again (looped or re-used source)
        seen_mids.append((mid, scene))
        scored.append({"start": start, "end": end, "duration": round(end - start, 3),
                       "brightness": round(float(frames[i0:i1 + 1].mean()), 3),
                       "sharpness": _laplacian_var(mid),
                       "motion": round(float(np.abs(frames[i1] - frames[i0]).mean()), 3)})

    kept = [s for s in scored if s["brightness"] >= MIN_BRIGHTNESS]
    if len(kept) >= MIN_FOR_PERCENTILE:
        cut = np.percentile([s["sharpness"] for s in kept], SHARPNESS_PERCENTILE)
        kept = [s for s in kept if s["sharpness"] >= cut]
    top = max((s["sharpness"] for s in kept), default=0.0) or 1.0

    thumbs = shots_dir / "thumbs"
    thumbs.mkdir(parents=True, exist_ok=True)
    for old in thumbs.glob("s*.jpg"):
        old.unlink()
    shots = []
    for n, s in enumerate(kept, 1):
        sid = f"s{n:03d}"
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{(s['start'] + s['end']) / 2:.3f}", "-i", str(video),
             "-frames:v", "1", "-vf", THUMB_FILTER, "-q:v", "3", str(thumbs / f"{sid}.jpg")])
        shots.append({"id": sid, "start": s["start"], "end": s["end"], "duration": s["duration"],
                      "brightness": s["brightness"], "sharpness": round(s["sharpness"] / top, 3),
                      "motion": s["motion"], "thumb": f"shots/thumbs/{sid}.jpg"})
    _contact_sheets(shots, shots_dir)
    _corner_sheet(video, duration, shots_dir)
    return shots


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    found = find_shots(Path(sys.argv[1]), Path(sys.argv[2]))
    Path(sys.argv[3]).write_text(json.dumps(found, indent=1), encoding="utf-8")
    src = probe(Path(sys.argv[1]))
    note = aspect_warning(src["width"], src["height"])
    if note:
        print("WARNING: " + note)
    sheets = sorted((Path(sys.argv[2]) / "sheets").glob("sheet_*.jpg"))
    print(f"{len(found)} candidate shots, {len(sheets)} contact sheets in {Path(sys.argv[2]) / 'sheets'}")
