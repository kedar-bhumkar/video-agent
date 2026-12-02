import json
import os
from pathlib import Path

import pytest

from transcribe import find_model, words_from_whisper_json

WHISPER_JSON = {"transcription": [
    {"offsets": {"from": 30000, "to": 30560}, "text": " लिखे"},
    {"offsets": {"from": 30560, "to": 30840}, "text": " "},
    {"offsets": {"from": 30840, "to": 31260}, "text": "जो"},
]}


def test_words_are_converted_and_blank_segments_dropped():
    assert words_from_whisper_json(WHISPER_JSON) == [
        {"text": "लिखे", "start": 30.0, "end": 30.56},
        {"text": "जो", "start": 30.84, "end": 31.26},
    ]


def test_model_is_found_under_the_cache_dir(tmp_path, monkeypatch):
    models = tmp_path / "whisper" / "models"
    models.mkdir(parents=True)
    (models / "ggml-medium.bin").write_bytes(b"x")
    monkeypatch.setenv("HYPERFRAMES_CACHE_DIR", str(tmp_path))
    assert find_model("medium") == models / "ggml-medium.bin"


def test_missing_model_says_how_to_get_it(tmp_path, monkeypatch):
    monkeypatch.setenv("HYPERFRAMES_CACHE_DIR", str(tmp_path))
    with pytest.raises(SystemExit, match="hyperframes transcribe"):
        find_model("medium")
