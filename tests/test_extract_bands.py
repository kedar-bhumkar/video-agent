import json
import wave

import numpy as np
import pytest

from extract_bands import LEVELS, extract

SR = 22050


def _write_wav(path, samples):
    data = (np.clip(samples, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())
    return path


def _tone(freq, seconds, amp=0.5):
    t = np.arange(int(seconds * SR)) / SR
    return amp * np.sin(2 * np.pi * freq * t)


def _levels(result):
    vals = np.array([LEVELS.index(c) for c in result["levels"]], dtype=float)
    return vals.reshape(result["frames"], result["bands"])


def test_shape_and_alphabet(tmp_path):
    song = _write_wav(tmp_path / "s.wav", _tone(440, 4.0))
    r = extract(song, fps=30, bands=24)
    assert r["fps"] == 30 and r["bands"] == 24
    assert r["frames"] == 120
    assert len(r["levels"]) == 120 * 24
    assert set(r["levels"]) <= set(LEVELS)


def test_silence_is_dark_and_sound_is_bright(tmp_path):
    x = np.concatenate([np.zeros(3 * SR), _tone(300, 3.0) + _tone(2500, 3.0, 0.3)])
    r = extract(_write_wav(tmp_path / "s.wav", x), fps=30, bands=24)
    lv = _levels(r)
    assert lv[10:80].max() == 0                       # well inside the silent half
    assert lv[100:170].max(axis=1).min() >= 30        # every sounding frame has a bright bar


def test_low_tone_lights_low_bands_high_tone_lights_high_bands(tmp_path):
    low = _levels(extract(_write_wav(tmp_path / "low.wav", _tone(90, 3.0)), fps=30, bands=24))
    high = _levels(extract(_write_wav(tmp_path / "high.wav", _tone(7000, 3.0)), fps=30, bands=24))
    # a pure tone lights one band, so compare the brightest bar in each group
    assert low[20:70, :6].max() >= 30 and low[20:70, -8:].max() <= 4
    assert high[20:70, -8:].max() >= 30 and high[20:70, :6].max() <= 4


def test_cli_writes_json(tmp_path):
    import subprocess
    import sys
    from pathlib import Path
    song = _write_wav(tmp_path / "s.wav", _tone(440, 2.0))
    out = tmp_path / "bands.json"
    script = Path(__file__).resolve().parent.parent / "scripts" / "extract_bands.py"
    subprocess.run([sys.executable, "-P", str(script), str(song), str(out)], check=True)
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["frames"] == 60 and len(data["levels"]) == 60 * data["bands"]
