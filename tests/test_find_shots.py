from find_shots import find_shots


def test_detects_scenes_and_drops_black(four_scene_video, tmp_path):
    shots = find_shots(four_scene_video, tmp_path)
    assert len(shots) == 3
    assert all(s["brightness"] > 0.08 for s in shots)
    assert all(s["end"] - s["start"] >= 1.0 for s in shots)


def test_candidate_fields_and_thumbs(four_scene_video, tmp_path):
    shots = find_shots(four_scene_video, tmp_path)
    assert [s["id"] for s in shots] == ["s001", "s002", "s003"]
    for s in shots:
        assert set(s) == {"id", "start", "end", "duration", "brightness", "sharpness", "motion", "thumb"}
        assert (tmp_path / "thumbs" / f"{s['id']}.jpg").exists()
        assert s["thumb"] == f"shots/thumbs/{s['id']}.jpg"


def test_contact_sheet_written(four_scene_video, tmp_path):
    find_shots(four_scene_video, tmp_path)
    assert (tmp_path / "sheets" / "sheet_01.jpg").exists()


def test_single_long_scene_is_split(tmp_path, one_scene_30s_video):
    shots = find_shots(one_scene_30s_video, tmp_path)
    assert len(shots) >= 5
    assert all(s["duration"] <= 6.0 for s in shots)
