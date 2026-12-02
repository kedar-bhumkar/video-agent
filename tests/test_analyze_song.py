import wave

import numpy as np
import pytest

from analyze_song import analyze

SR = 22050


def _write_wav(path, samples):
    data = (np.clip(samples, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())
    return path


@pytest.fixture(scope="module")
def click_track(tmp_path_factory):
    """30 s of clicks at 120 BPM: first 15 s quiet (0.2), last 15 s loud (0.9)."""
    n = SR * 30
    x = np.zeros(n)
    click = np.sin(2 * np.pi * 1000 * np.arange(int(0.03 * SR)) / SR) * np.hanning(int(0.03 * SR))
    for k in range(60):
        i = int(k * 0.5 * SR)
        amp = 0.2 if k * 0.5 < 15 else 0.9
        x[i:i + len(click)] += amp * click
    return _write_wav(tmp_path_factory.mktemp("audio") / "click track.wav", x)


@pytest.fixture(scope="module")
def silent_wav(tmp_path_factory):
    return _write_wav(tmp_path_factory.mktemp("audio") / "silent.wav", np.zeros(SR * 20))


def test_tempo_and_beats(click_track):
    r = analyze(click_track)
    assert abs(r["tempo"] - 120) <= 2
    assert abs(r["duration"] - 30) < 0.1
    gaps = np.diff(r["beats"])
    assert abs(np.median(gaps) - 0.5) < 0.03


def test_beats_land_on_clicks(click_track):
    r = analyze(click_track)
    offsets = [min(b % 0.5, 0.5 - b % 0.5) for b in r["beats"]]
    assert np.median(offsets) < 0.05


def test_sections_cover_song_and_rank_energy(click_track):
    s = analyze(click_track)["sections"]
    assert s[0]["start"] == 0 and abs(s[-1]["end"] - 30) < 0.1
    assert all(a["end"] == b["start"] for a, b in zip(s, s[1:]))
    assert s[0]["energy"] == "low" and s[-1]["energy"] == "high"


def test_silent_audio_still_returns_grid(silent_wav):
    r = analyze(silent_wav)
    assert r["tempo"] == 120.0 and len(r["beats"]) > 0
    assert [x["energy"] for x in r["sections"]] == ["mid"]
