from pathlib import Path

import pytest

from common import probe
from cut_shots import GRADES, cut_shots


def test_clip_is_1080p_30fps_silent(four_scene_video, tmp_path):
    out = cut_shots(four_scene_video, [{"id": "a", "start": 0.5, "end": 2.5, "kind": "clip", "crop": None}],
                    tmp_path, "none")
    assert out[0]["file"] == "shots/clips/a_1.mp4"
    p = probe(tmp_path / "clips" / "a_1.mp4")
    assert (p["width"], p["height"]) == (1920, 1080)
    assert not p["has_audio"] and abs(p["duration"] - 2.0) < 0.15
    assert abs(out[0]["duration"] - 2.0) < 0.15


def test_crop_keeps_16_9_and_same_id_twice(four_scene_video, tmp_path):
    shots = [{"id": "a", "start": 0.5, "end": 2.5, "kind": "clip", "crop": [0.3, 0.3, 0.4, 0.4]},
             {"id": "a", "start": 1.0, "end": 1.0, "kind": "still", "crop": None}]
    out = cut_shots(four_scene_video, shots, tmp_path, "warm-film")
    assert [Path(o["file"]).name for o in out] == ["a_1.mp4", "a_2.jpg"]
    still = probe(tmp_path / "stills" / "a_2.jpg")
    assert (still["width"], still["height"]) == (1920, 1080)
    assert out[1]["duration"] == 0


def test_tall_crop_is_widened_to_16_9(four_scene_video, tmp_path):
    out = cut_shots(four_scene_video, [{"id": "t", "start": 1.0, "end": 1.0, "kind": "still",
                                        "crop": [0.8, 0.0, 0.2, 1.0]}], tmp_path, "none")
    p = probe(tmp_path / "stills" / "t_1.jpg")
    assert (p["width"], p["height"]) == (1920, 1080)


def test_unknown_grade_raises(four_scene_video, tmp_path):
    with pytest.raises(ValueError):
        cut_shots(four_scene_video, [], tmp_path, "nope")


def test_all_grades_are_valid_ffmpeg_filters(four_scene_video, tmp_path):
    assert set(GRADES) == {"warm-film", "cool-night", "mono-contrast", "vivid-pop", "none"}
    for name in GRADES:
        cut_shots(four_scene_video, [{"id": name.replace("-", ""), "start": 1.0, "end": 1.0,
                                      "kind": "still", "crop": None}], tmp_path, name)
