"""Per-frame frequency-band levels for the waveform visualiser.

Usage: python extract_bands.py <song> <out.json> [--fps 30] [--bands 32]

Output: {"fps", "bands", "frames", "levels"}. levels is one string with one character per
band per frame (frame-major), each a level 0-35 written in base 36, so a five-minute song
fits in about 300 KB of JSON embedded in the composition. Index 0 is the lowest band.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))  # works under `python -I`

from common import run

SR = 22050
WINDOW = 2048
LOW_HZ, HIGH_HZ = 60.0, 10500.0
LEVELS = "0123456789abcdefghijklmnopqrstuvwxyz"
RANGE_DB = 42.0           # dynamic range shown by a bar
BOOST_LIMIT_DB = 18.0     # a quiet band may be scaled up at most this much versus the loudest
RELEASE = 0.80            # per-frame fall-off; bars jump up at once and settle down


def _decode(song: Path) -> np.ndarray:
    raw = run(["ffmpeg", "-v", "error", "-i", str(song), "-vn", "-ac", "1", "-ar", str(SR),
               "-f", "f32le", "-"], binary=True)
    return np.frombuffer(raw, dtype="<f4").astype(np.float64)


def extract(song: Path, fps: int = 30, bands: int = 32) -> dict:
    x = _decode(Path(song))
    frames = int(round(len(x) / SR * fps))
    pad = np.concatenate([np.zeros(WINDOW // 2), x, np.zeros(WINDOW)])
    win = np.hanning(WINDOW)
    freqs = np.fft.rfftfreq(WINDOW, 1 / SR)
    edges = np.geomspace(LOW_HZ, HIGH_HZ, bands + 1)
    bins = [np.where((freqs >= lo) & (freqs < hi))[0] for lo, hi in zip(edges, edges[1:])]
    # the narrow low bands may hold no FFT bin; borrow the nearest one
    bins = [b if len(b) else np.array([int(np.argmin(np.abs(freqs - (lo + hi) / 2)))])
            for b, lo, hi in zip(bins, edges, edges[1:])]

    db = np.empty((frames, bands))
    for f in range(frames):
        c = int(round(f / fps * SR))
        spec = np.abs(np.fft.rfft(pad[c:c + WINDOW] * win)) ** 2
        db[f] = [10 * math.log10(spec[b].mean() + 1e-12) for b in bins]

    loud = db.max(axis=1) > db.max() - 70 if frames else np.zeros(0, bool)
    ref = db[loud] if loud.any() else db
    ceiling = np.maximum(np.percentile(ref, 98, axis=0), np.percentile(ref, 98) - BOOST_LIMIT_DB)
    level = np.clip((db - (ceiling - RANGE_DB)) / RANGE_DB, 0.0, 1.0)

    for f in range(1, frames):
        level[f] = np.maximum(level[f], level[f - 1] * RELEASE)
    q = np.rint(level * (len(LEVELS) - 1)).astype(int)
    q[q < 2] = 0          # release tails would otherwise leave a faint floor during silence
    return {"fps": fps, "bands": bands, "frames": frames,
            "levels": "".join(LEVELS[v] for v in q.ravel())}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Per-frame band levels for the waveform visualiser.")
    ap.add_argument("song", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--bands", type=int, default=32)
    a = ap.parse_args()
    result = extract(a.song, a.fps, a.bands)
    a.out.write_text(json.dumps(result, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {a.out}: {result['frames']} frames x {result['bands']} bands")
