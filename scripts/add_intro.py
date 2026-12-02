"""Put the "KSB Journeys Music presents" intro in front of a rendered music video.

Usage: python add_intro.py <project> [--video <mp4>] [--line1 T] [--line2 T] [--line3 T]
                                     [--duration S] [--no-render]

Builds a small HyperFrames composition in <project>/intro/ (red and white distressed
condensed type on black, after assets/intro and templates/intro.html), renders it once to
<project>/intro/intro.mp4, and joins it in front of the video with a silent audio track of
exactly the intro's length, so the song stays in sync.

The un-introed video is kept: the first run renames <video> to <name>-nointro.mp4 and
later runs read from that, so running again never stacks two intros.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import probe, run  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = SKILL_ROOT / "templates" / "intro.html"
FONT = SKILL_ROOT / "assets" / "intro" / "Teko-SemiBold.woff2"
LINES = ("KSB Journeys", "Music", "Presents")
DURATION = 3.5
RED, WHITE = "#d8302a", "#ecebe8"


def write_distress(path: Path, seed: int = 11) -> None:
    """Full-frame alpha mask: mostly opaque, with blotches, specks and scratches knocked out."""
    rng = np.random.default_rng(seed)
    w, h = 1920, 1080
    alpha = np.ones((h, w), np.float32)
    # soft blotches: low-frequency noise, thresholded, become darker patches in the type
    low = Image.fromarray((rng.random((h // 24, w // 24)) * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)
    low = np.asarray(low.filter(ImageFilter.GaussianBlur(6)), np.float32) / 255
    alpha -= np.clip((low - 0.62) * 2.2, 0, 0.55)
    # specks: small holes of varied size
    specks = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(specks)
    for _ in range(5200):
        x, y = rng.integers(0, w), rng.integers(0, h)
        r = float(rng.choice([0.8, 1.2, 1.8, 2.6, 4.0], p=[0.42, 0.3, 0.16, 0.09, 0.03]))
        d.ellipse([x - r, y - r, x + r, y + r], fill=int(rng.integers(150, 256)))
    # scratches: thin diagonal strokes
    for _ in range(70):
        x, y = rng.integers(0, w), rng.integers(0, h)
        ln, ang = rng.integers(20, 120), rng.uniform(-0.5, 0.5) + np.pi / 4
        d.line([x, y, x + ln * np.cos(ang), y + ln * np.sin(ang)], fill=int(rng.integers(110, 200)), width=1)
    alpha -= np.asarray(specks.filter(ImageFilter.GaussianBlur(0.6)), np.float32) / 255
    a = (np.clip(alpha, 0, 1) * 255).astype(np.uint8)
    rgba = np.dstack([np.full_like(a, 255)] * 3 + [a])
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgba).save(path)


def write_splatter(path: Path, color: str = RED, seed: int = 5) -> None:
    """Red droplets thrown up around the top of the type, plus a sparse spray over the frame."""
    rng = np.random.default_rng(seed)
    s = 2                                   # draw at 2x, scale down for clean edges
    w, h = 1920 * s, 1080 * s
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    rgb = tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))

    def drop(x, y, r, a):
        d.ellipse([x - r, y - r, x + r, y + r], fill=rgb + (a,))

    # a band just above and across the first line, densest near its top edge
    for _ in range(260):
        x = rng.normal(960, 430) * s
        y = (300 + abs(rng.normal(0, 70)) * rng.choice([-1, 1], p=[0.75, 0.25])) * s
        r = rng.choice([1.2, 2.0, 3.2, 5.0, 8.0], p=[0.4, 0.3, 0.17, 0.09, 0.04]) * s
        drop(x, y, r, int(rng.integers(150, 256)))
        if r > 4 * s:                       # bigger drops get a short trailing streak
            for k in range(1, 4):
                drop(x + k * r * 0.9, y - k * r * 0.25, r * (1 - k * 0.25), 200)
    # sparse spray over the rest of the frame
    for _ in range(90):
        drop(rng.uniform(260, 1660) * s, rng.uniform(250, 800) * s,
             rng.choice([1.0, 1.6, 2.4]) * s, int(rng.integers(90, 200)))
    img = img.resize((1920, 1080), Image.LANCZOS)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)


def build_intro(intro_dir: Path, lines=LINES, duration: float = DURATION) -> Path:
    """Write the intro composition and its media; return index.html."""
    media = intro_dir / "media"
    media.mkdir(parents=True, exist_ok=True)
    shutil.copy2(FONT, media / "teko.woff2")
    write_distress(media / "distress.png")
    write_splatter(media / "splatter.png")
    doc = TEMPLATE.read_text(encoding="utf-8")
    fields = {"DURATION": f"{duration:g}", "RED": RED, "WHITE": WHITE,
              "LINE1": html.escape(lines[0]), "LINE2": html.escape(lines[1]), "LINE3": html.escape(lines[2])}
    for k, v in fields.items():
        doc = doc.replace("{{" + k + "}}", v)
    out = intro_dir / "index.html"
    out.write_text(doc, encoding="utf-8", newline="\n")
    return out


def render_intro(intro_dir: Path, fps: str) -> Path:
    """Render the intro, reusing the last render when nothing that affects it changed."""
    out = intro_dir / "intro.mp4"
    stamp = intro_dir / ".render-key"
    h = hashlib.sha256((intro_dir / "index.html").read_bytes())
    for f in sorted((intro_dir / "media").iterdir()):
        h.update(f.name.encode() + f.read_bytes())
    key = h.hexdigest() + "@" + fps
    if out.exists() and stamp.exists() and stamp.read_text() == key:
        return out
    npx = shutil.which("npx") or "npx"
    proc = subprocess.run([npx, "hyperframes", "render", "--quality", "delivery", "--fps", fps,
                           "--output", str(out)], cwd=intro_dir, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=os.environ.copy())
    if proc.returncode != 0 or not out.exists():
        tail = (proc.stdout + proc.stderr).strip().splitlines()[-15:]
        raise RuntimeError("intro render failed:\n" + "\n".join(tail))
    stamp.write_text(key)
    return out


def _streams(path: Path) -> dict:
    data = json.loads(run(["ffprobe", "-v", "error", "-show_entries",
                           "stream=codec_type,width,height,r_frame_rate,sample_rate,channel_layout,channels:format=duration",
                           "-of", "json", str(path)]))
    v = next(s for s in data["streams"] if s["codec_type"] == "video")
    a = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    return {"w": v["width"], "h": v["height"], "fps": v["r_frame_rate"], "audio": a,
            "duration": float(data["format"]["duration"])}


def splice(intro: Path, body: Path, out: Path) -> None:
    """intro + body -> out, re-encoded; the intro gets silence of exactly its own length."""
    b, i = _streams(body), _streams(intro)
    if not b["audio"]:
        raise ValueError(f"{body} has no audio track")
    rate = b["audio"].get("sample_rate", "48000")
    layout = b["audio"].get("channel_layout") or ("stereo" if b["audio"].get("channels", 2) == 2 else "mono")
    norm = f"scale={b['w']}:{b['h']},fps={b['fps']},format=yuv420p,setsar=1"
    graph = (f"[0:v]{norm}[v0];[2:v]{norm}[v1];"
             f"[1:a]atrim=0:{i['duration']:.6f},asetpts=N/SR/TB[a0];"
             f"[2:a]aformat=sample_rates={rate}:channel_layouts={layout}[a1];"
             "[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]")
    tmp = out.with_name(out.stem + ".partial.mp4")
    run(["ffmpeg", "-v", "error", "-y", "-i", str(intro),
         "-f", "lavfi", "-i", f"anullsrc=r={rate}:cl={layout}", "-i", str(body),
         "-filter_complex", graph, "-map", "[v]", "-map", "[a]",
         "-c:v", "libx264", "-preset", "medium", "-crf", "15", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart", str(tmp)])
    tmp.replace(out)


def add_intro(project: Path, video: Path | None = None, lines=LINES, duration: float = DURATION,
              render: bool = True) -> Path:
    project = Path(project)
    video = Path(video) if video else project / "output" / "final.mp4"
    keep = video.with_name(video.stem + "-nointro" + video.suffix)
    intro_dir = project / "intro"
    build_intro(intro_dir, lines, duration)
    if not render:
        return intro_dir / "index.html"
    if not keep.exists():
        if not video.exists():
            raise ValueError(f"{video} not found; render the video first")
        video.replace(keep)
    intro = render_intro(intro_dir, _streams(keep)["fps"])
    splice(intro, keep, video)
    return video


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Put the KSB Journeys Music intro in front of a rendered video.")
    ap.add_argument("project", type=Path)
    ap.add_argument("--video", type=Path, help="default: <project>/output/final.mp4")
    ap.add_argument("--line1", default=LINES[0])
    ap.add_argument("--line2", default=LINES[1])
    ap.add_argument("--line3", default=LINES[2])
    ap.add_argument("--duration", type=float, default=DURATION)
    ap.add_argument("--no-render", action="store_true", help="only write the intro composition")
    a = ap.parse_args()
    try:
        out = add_intro(a.project, a.video, (a.line1, a.line2, a.line3), a.duration, not a.no_render)
    except (ValueError, RuntimeError) as e:
        sys.exit(str(e))
    print(f"wrote {out}")
