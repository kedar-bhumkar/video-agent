"""Cut the curated shots into graded 1920x1080 clips and stills.

Usage: python cut_shots.py <video> <shots.json> <shots_dir> --grade <name>

shots.json is a list of {"id", "start", "end", "kind": "clip"|"still", "crop": [x, y, w, h] | null}
with crop as fractions of the frame. It is rewritten in place with "file" and "duration" added.
<shots_dir> must be the project's `shots` folder.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # works under `python -I`

from common import probe, run

OUT_W, OUT_H, FPS = 1920, 1080, 30

GRADES: dict[str, str] = {
    "warm-film": "eq=contrast=1.06:saturation=0.90,"
                 "colorbalance=rs=0.07:gs=0.01:bs=-0.08:rm=0.03:bm=-0.03:rh=0.05:bh=-0.07",
    "cool-night": "eq=contrast=1.10:saturation=0.80:brightness=-0.03,"
                  "colorbalance=rs=-0.07:bs=0.09:rm=-0.03:bm=0.04:bh=0.05",
    "mono-contrast": "hue=s=0,eq=contrast=1.25:brightness=-0.02",
    "vivid-pop": "eq=contrast=1.12:saturation=1.35,unsharp=5:5:0.5",
    "none": "null",
}


def crop_box(crop, src_w: int, src_h: int, safe=None) -> tuple[int, int, int, int]:
    """Pixel crop (w, h, x, y): the requested box grown to 16:9 and kept inside the safe area.

    `crop` and `safe` are [x, y, w, h] in fractions of the frame. `safe` is the part of the
    frame shots may use (for example, everything except a corner logo); None means all of it.
    A `crop` of None means the largest 16:9 area in the middle of the safe area.
    """
    fx, fy, fw, fh = safe if safe else (0.0, 0.0, 1.0, 1.0)
    sx, sy, sw, sh = fx * src_w, fy * src_h, fw * src_w, fh * src_h
    aspect = OUT_W / OUT_H
    if crop:
        x, y, w, h = crop
        cx, cy = (x + w / 2) * src_w, (y + h / 2) * src_h
        pw, ph = max(w * src_w, 2.0), max(h * src_h, 2.0)
        if pw / ph < aspect:
            pw = ph * aspect
        else:
            ph = pw / aspect
        scale = min(1.0, sw / pw, sh / ph)
        pw, ph = pw * scale, ph * scale
    else:
        cx, cy = sx + sw / 2, sy + sh / 2
        pw, ph = (sw, sw / aspect) if sw / sh < aspect else (sh * aspect, sh)
    iw, ih = int(pw + 1e-6) // 2 * 2, int(ph + 1e-6) // 2 * 2
    ix = int(min(max(cx - iw / 2, math.ceil(sx - 1e-6)), sx + sw - iw))
    iy = int(min(max(cy - ih / 2, math.ceil(sy - 1e-6)), sy + sh - ih))
    return iw, ih, max(ix, 0), max(iy, 0)


def cut_shots(video: Path, shots: list[dict], shots_dir: Path, grade: str,
              safe_area=None) -> list[dict]:
    if grade not in GRADES:
        raise ValueError(f"Unknown grade {grade!r}; choose from {', '.join(GRADES)}")
    video, shots_dir = Path(video), Path(shots_dir)
    info = probe(video)
    if not info["has_video"]:
        raise RuntimeError(f"{video} has no video stream")
    (shots_dir / "clips").mkdir(parents=True, exist_ok=True)
    (shots_dir / "stills").mkdir(parents=True, exist_ok=True)
    seen: Counter[str] = Counter()
    out = []
    for shot in shots:
        kind = shot.get("kind")
        if kind not in ("clip", "still"):
            raise ValueError(f"Shot {shot.get('id')}: kind must be 'clip' or 'still', got {kind!r}")
        seen[shot["id"]] += 1
        name = f"{shot['id']}_{seen[shot['id']]}"
        w, h, x, y = crop_box(shot.get("crop"), info["width"], info["height"], safe_area)
        vf = f"crop={w}:{h}:{x}:{y},scale={OUT_W}:{OUT_H}:flags=lanczos,setsar=1,{GRADES[grade]}"
        start = float(shot["start"])
        if kind == "clip":
            length = float(shot["end"]) - start
            if length <= 0:
                raise ValueError(f"Shot {shot['id']}: clip end must be after start")
            dest = shots_dir / "clips" / f"{name}.mp4"
            run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.3f}", "-i", str(video), "-t", f"{length:.3f}",
                 "-an", "-vf", f"{vf},fps={FPS},format=yuv420p", "-c:v", "libx264", "-preset", "medium",
                 "-crf", "18", "-g", str(FPS), "-movflags", "+faststart", str(dest)])
            rel, duration = f"shots/clips/{name}.mp4", round(probe(dest)["duration"], 3)
        else:
            dest = shots_dir / "stills" / f"{name}.jpg"
            run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.3f}", "-i", str(video), "-frames:v", "1",
                 "-vf", vf, "-pix_fmt", "yuvj420p", "-q:v", "2", str(dest)])
            rel, duration = f"shots/stills/{name}.jpg", 0
        out.append({**shot, "file": rel, "duration": duration})
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Cut curated shots into graded 1920x1080 clips and stills.")
    ap.add_argument("video", type=Path)
    ap.add_argument("shots_json", type=Path)
    ap.add_argument("shots_dir", type=Path)
    ap.add_argument("--grade", default="none", choices=sorted(GRADES))
    ap.add_argument("--safe-area", help="x,y,w,h in fractions of the frame: the part shots may use "
                                         "(leave out a corner logo). Default: the whole frame.")
    a = ap.parse_args()
    safe = [float(v) for v in a.safe_area.split(",")] if a.safe_area else None
    if safe and len(safe) != 4:
        ap.error("--safe-area needs four numbers: x,y,w,h")
    result = cut_shots(a.video, json.loads(a.shots_json.read_text(encoding="utf-8")), a.shots_dir, a.grade, safe)
    a.shots_json.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(f"cut {sum(s['kind'] == 'clip' for s in result)} clips and "
          f"{sum(s['kind'] == 'still' for s in result)} stills with grade {a.grade}")
