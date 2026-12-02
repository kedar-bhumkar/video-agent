"""Analyse a song: duration, tempo, beat times and low/mid/high energy sections.

Usage: python analyze_song.py <song> <out.json>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))  # works under `python -I`

from common import run

SR = 22050
FRAME = 1024
HOP = 512
FPS = SR / HOP
MIN_SECTION = 8.0
FALLBACK_TEMPO = 120.0


def _decode(song: Path) -> np.ndarray:
    raw = run(["ffmpeg", "-v", "error", "-i", str(song), "-vn", "-ac", "1", "-ar", str(SR),
               "-f", "f32le", "-"], binary=True)
    return np.frombuffer(raw, dtype="<f4").astype(np.float64)


def _onset_envelope(x: np.ndarray) -> np.ndarray:
    """Positive spectral flux per hop."""
    if len(x) < FRAME * 2:
        return np.zeros(1)
    n = 1 + (len(x) - FRAME) // HOP
    idx = np.arange(FRAME)[None, :] + HOP * np.arange(n)[:, None]
    mag = np.abs(np.fft.rfft(x[idx] * np.hanning(FRAME), axis=1))
    mag = np.log1p(100.0 * mag)
    flux = np.maximum(mag[1:] - mag[:-1], 0.0).sum(axis=1)
    return np.concatenate([[0.0], flux])


def _tempo(env: np.ndarray) -> float:
    e = env - env.mean()
    n = len(e)
    size = 1 << int(np.ceil(np.log2(2 * n)))
    spec = np.fft.rfft(e, size)
    ac = np.fft.irfft(spec * np.conj(spec))[:n]
    if ac[0] <= 0:
        return FALLBACK_TEMPO
    ac = ac / ac[0]
    lags = np.arange(n)
    best_bpm, best_score = FALLBACK_TEMPO, -np.inf
    for bpm in np.arange(60.0, 180.01, 0.1):
        lag = FPS * 60.0 / bpm
        score = sum(np.interp(k * lag, lags, ac, right=0.0) for k in (1, 2, 3, 4))
        score *= np.exp(-0.5 * (np.log2(bpm / 120.0) / 0.6) ** 2)  # prefer mid tempos over half/double
        if score > best_score:
            best_bpm, best_score = float(bpm), score
    return round(best_bpm, 1)


def _beats(env: np.ndarray, tempo: float, duration: float) -> list[float]:
    """Beat grid at `tempo`, phase-locked to onsets and nudged to follow slow drift."""
    period = 60.0 / tempo
    t = np.arange(len(env)) / FPS
    head = min(duration, 20.0)
    phases = np.arange(0.0, period, 1.0 / FPS)
    scores = [np.interp(np.arange(p, head, period), t, env).sum() for p in phases]
    beat = float(phases[int(np.argmax(scores))])
    floor = float(np.median(env)) * 2.0
    beats = [beat]
    half_win = 0.12 * period
    while beats[-1] + period < duration:
        pred = beats[-1] + period
        lo, hi = int((pred - half_win) * FPS), int((pred + half_win) * FPS) + 1
        lo, hi = max(lo, 0), min(hi, len(env))
        nxt = pred
        if hi > lo:
            k = lo + int(np.argmax(env[lo:hi]))
            if env[k] > floor:
                nxt = pred + 0.5 * (k / FPS - pred)
        beats.append(nxt)
    while beats[0] - period >= 0:
        beats.insert(0, beats[0] - period)
    return [round(b, 3) for b in beats if 0 <= b < duration]


def _snap(value: float, beats: list[float]) -> float:
    return min(beats, key=lambda b: abs(b - value)) if beats else value


def _sections(x: np.ndarray, duration: float, beats: list[float]) -> list[dict]:
    whole = [{"start": 0.0, "end": round(duration, 3), "energy": "mid"}]
    secs = int(np.ceil(duration))
    if secs < 2:
        return whole
    rms = np.array([np.sqrt(np.mean(x[i * SR:(i + 1) * SR] ** 2)) if len(x[i * SR:(i + 1) * SR]) else 0.0
                    for i in range(secs)])
    k = min(8, secs)
    padded = np.pad(rms, (k // 2, k - 1 - k // 2), mode="edge")
    smooth = np.convolve(padded, np.ones(k) / k, mode="valid")
    lo, hi = float(smooth.min()), float(smooth.max())
    if hi <= 1e-6 or (hi - lo) < 0.1 * hi:
        return whole
    levels = np.digitize(smooth, [lo + (hi - lo) / 3, lo + 2 * (hi - lo) / 3])  # 0, 1, 2
    runs = []  # [start_sec, end_sec, level]
    for i, lv in enumerate(levels):
        if runs and runs[-1][2] == lv:
            runs[-1][1] = i + 1
        else:
            runs.append([i, i + 1, int(lv)])
    while len(runs) > 1:
        short = next((i for i, r in enumerate(runs) if r[1] - r[0] < MIN_SECTION), None)
        if short is None:
            break
        into = short - 1 if short > 0 else 1
        runs[into][0] = min(runs[into][0], runs[short][0])
        runs[into][1] = max(runs[into][1], runs[short][1])
        del runs[short]
        merged = [runs[0]]
        for r in runs[1:]:
            if r[2] == merged[-1][2]:
                merged[-1][1] = r[1]
            else:
                merged.append(r)
        runs = merged
    names = ("low", "mid", "high")
    bounds = [0.0] + [_snap(float(r[0]), beats) for r in runs[1:]] + [round(duration, 3)]
    out = []
    for i, r in enumerate(runs):
        if bounds[i + 1] > bounds[i]:
            out.append({"start": bounds[i], "end": bounds[i + 1], "energy": names[r[2]]})
    return out or whole


def analyze(song: Path) -> dict:
    x = _decode(Path(song))
    duration = len(x) / SR
    if duration <= 0:
        raise RuntimeError(f"No audio decoded from {song}")
    env = _onset_envelope(x)
    if np.abs(x).max() < 1e-4 or env.max() <= 1e-9:
        beats = [round(b, 3) for b in np.arange(0.0, duration, 60.0 / FALLBACK_TEMPO)]
        return {"duration": round(duration, 3), "tempo": FALLBACK_TEMPO, "beats": beats,
                "sections": [{"start": 0.0, "end": round(duration, 3), "energy": "mid"}]}
    tempo = _tempo(env)
    beats = _beats(env, tempo, duration)
    return {"duration": round(duration, 3), "tempo": tempo, "beats": beats,
            "sections": _sections(x, duration, beats)}


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    result = analyze(Path(sys.argv[1]))
    Path(sys.argv[2]).write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(f"duration {result['duration']}s, tempo {result['tempo']} BPM, {len(result['beats'])} beats, "
          f"sections: {', '.join(s['energy'] for s in result['sections'])}")
