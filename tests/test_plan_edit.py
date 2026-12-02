import pytest

from plan_edit import plan_edit


def _analysis(sections, duration=60.0, bpm=120):
    step = 60.0 / bpm
    beats = [round(i * step, 3) for i in range(int(duration / step))]
    return {"duration": duration, "tempo": float(bpm), "beats": beats, "sections": sections}


def clip(name, duration):
    return {"id": name, "kind": "clip", "file": f"shots/clips/{name}_1.mp4", "duration": duration}


def still(name):
    return {"id": name, "kind": "still", "file": f"shots/stills/{name}_1.jpg", "duration": 0}


def three_shots():
    return [still("a"), still("b"), still("c")]


@pytest.fixture
def analysis_120bpm_60s():
    return _analysis([{"start": 0.0, "end": 60.0, "energy": "mid"}])


@pytest.fixture
def analysis_low_then_high():
    # 32 s of low is a whole number of 8-beat slots, so no short remainder slot
    return _analysis([{"start": 0.0, "end": 32.0, "energy": "low"},
                      {"start": 32.0, "end": 60.0, "energy": "high"}])


@pytest.fixture
def twenty_shots():
    return [clip(f"c{i}", 6.0) for i in range(10)] + [still(f"s{i}") for i in range(10)]


def test_slots_tile_song_on_beats(analysis_120bpm_60s, twenty_shots):
    e = plan_edit(analysis_120bpm_60s, twenty_shots)
    s = e["slots"]
    assert s[0]["start"] == 0 and abs(s[-1]["end"] - 60) < 1e-6
    assert all(a["end"] == b["start"] for a, b in zip(s, s[1:]))
    beats = set(analysis_120bpm_60s["beats"])
    assert all(x["start"] in beats for x in s[1:])


def test_lengths_follow_energy(analysis_low_then_high, twenty_shots):
    s = plan_edit(analysis_low_then_high, twenty_shots)["slots"]
    low = [x["end"] - x["start"] for x in s if x["section_energy"] == "low"]
    high = [x["end"] - x["start"] for x in s if x["section_energy"] == "high"]
    assert sum(low) / len(low) > sum(high) / len(high)
    assert all(1.0 <= d <= 6.0 for d in low + high)


def test_feature_transition_only_at_section_starts(analysis_low_then_high, twenty_shots):
    s = plan_edit(analysis_low_then_high, twenty_shots)["slots"]
    assert [x["transition_in"] for x in s].count("feature") == 1
    assert s[0]["transition_in"] == "cut"
    assert next(x for x in s if x["start"] == 32.0)["transition_in"] == "feature"


def test_too_few_shots_reuses_without_adjacent_repeat(analysis_120bpm_60s):
    e = plan_edit(analysis_120bpm_60s, three_shots())
    assert e["reused_shots"] is True
    assert all(a["file"] != b["file"] for a, b in zip(e["slots"], e["slots"][1:]))


def test_enough_shots_means_no_reuse(analysis_low_then_high):
    shots = [still(f"s{i}") for i in range(80)]
    e = plan_edit(analysis_low_then_high, shots)
    files = [x["file"] for x in e["slots"]]
    assert e["reused_shots"] is False and len(files) == len(set(files))


def test_clip_slot_not_longer_than_clip(analysis_low_then_high):
    e = plan_edit(analysis_low_then_high, [clip("a", 2.2), clip("b", 2.2), clip("c", 2.2)])
    assert all(x["end"] - x["start"] <= 2.2 for x in e["slots"])


def test_stills_move_and_clips_do_not(analysis_120bpm_60s, twenty_shots):
    s = plan_edit(analysis_120bpm_60s, twenty_shots)["slots"]
    assert all(x["move"] == "none" for x in s if x["kind"] == "clip")
    moves = [x["move"] for x in s if x["kind"] == "still"]
    assert moves[:4] == ["push-in", "drift-left", "pull-out", "drift-right"]


def test_seed_changes_order(analysis_120bpm_60s, twenty_shots):
    a = plan_edit(analysis_120bpm_60s, twenty_shots, seed=1)["slots"]
    b = plan_edit(analysis_120bpm_60s, twenty_shots, seed=2)["slots"]
    assert [x["file"] for x in a] != [x["file"] for x in b]
    again = plan_edit(analysis_120bpm_60s, twenty_shots, seed=1)["slots"]
    assert [x["file"] for x in a] == [x["file"] for x in again]


def test_song_ending_off_the_beat_still_tiles():
    a = _analysis([{"start": 0.0, "end": 61.3, "energy": "mid"}], duration=61.3)
    s = plan_edit(a, [still(f"s{i}") for i in range(40)])["slots"]
    assert s[-1]["end"] == 61.3
    assert all(x["end"] > x["start"] for x in s)


def test_no_shots_raises(analysis_120bpm_60s):
    with pytest.raises(ValueError):
        plan_edit(analysis_120bpm_60s, [])


def test_loud_sections_do_not_cut_faster_than_every_1_5_seconds():
    # 105.5 BPM: two beats are 1.14 s, which is frantic when most of the song is "high"
    a = _analysis([{"start": 0.0, "end": 60.0, "energy": "high"}], bpm=105.5)
    s = plan_edit(a, [still(f"s{i}") for i in range(60)])["slots"]
    assert all(x["end"] - x["start"] >= 1.5 for x in s[:-1])
