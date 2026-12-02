"""Tests added in the review fix pass and from the first end-to-end run."""
import json
import random
import statistics
import subprocess

import pytest
from PIL import Image

from build_composition import BEAT_RESPONSES, build, load_all_looks, load_look
from download import build_command, clear_previous
from find_shots import aspect_warning, find_shots
from plan_edit import plan_edit, slots_needed
from test_build_composition import LYRICS, _make_project


# ---------- download (C1, I5) ----------

def test_download_takes_one_item_and_overwrites(tmp_path):
    cmd = build_command("https://www.youtube.com/playlist?list=PL1", tmp_path)
    assert cmd[cmd.index("--playlist-items") + 1] == "1"
    assert "--force-overwrites" in cmd


def test_previous_source_files_are_removed(tmp_path):
    (tmp_path / "source.mp4").write_bytes(b"old")
    (tmp_path / "source.webm").write_bytes(b"old")
    (tmp_path / "notes.txt").write_text("keep")
    clear_previous(tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["notes.txt"]


# ---------- edit planning (I1, I2, I3) ----------

def _song(bpm, duration=210.0):
    step = 60.0 / bpm
    beats = [round(0.3 + i * step, 3) for i in range(int((duration - 0.3) / step))]
    cuts = [beats[len(beats) * k // 10] for k in (1, 6, 7)]
    bounds = [0.0] + cuts + [duration]
    energy = ["low", "high", "mid", "high"]
    return {"duration": duration, "tempo": float(bpm), "beats": beats,
            "sections": [{"start": a, "end": b, "energy": e} for a, b, e in zip(bounds, bounds[1:], energy)]}


def _mixed_shots():
    rng = random.Random(3)
    clips = [{"id": f"c{i}", "kind": "clip", "file": f"shots/clips/c{i}_1.mp4",
              "duration": round(rng.uniform(1.5, 6.0), 2)} for i in range(50)]
    stills = [{"id": f"s{i}", "kind": "still", "file": f"shots/stills/s{i}_1.jpg", "duration": 0} for i in range(20)]
    return clips + stills


@pytest.mark.parametrize("bpm", [72, 96, 105.5, 128, 150, 174])
def test_no_slot_shorter_than_one_second(bpm):
    song, shots = _song(bpm), _mixed_shots()
    slots = plan_edit(song, shots, seed=5)["slots"]
    by_file = {s["file"]: s for s in shots}
    assert slots[0]["start"] == 0 and slots[-1]["end"] == song["duration"]
    assert all(a["end"] == b["start"] for a, b in zip(slots, slots[1:]))
    assert all(x["start"] in set(song["beats"]) for x in slots[1:])
    assert min(x["end"] - x["start"] for x in slots) >= 1.0
    assert all(x["end"] - x["start"] <= by_file[x["file"]]["duration"] + 1e-6 for x in slots if x["kind"] == "clip")
    assert all(a["file"] != b["file"] for a, b in zip(slots, slots[1:]))


def test_cut_lengths_vary_within_a_section():
    song = {"duration": 120.0, "tempo": 100.0, "beats": [round(i * 0.6, 3) for i in range(200)],
            "sections": [{"start": 0.0, "end": 120.0, "energy": "mid"}]}
    stills = [{"id": f"s{i}", "kind": "still", "file": f"shots/stills/s{i}_1.jpg", "duration": 0} for i in range(80)]
    lengths = {round(x["end"] - x["start"], 2) for x in plan_edit(song, stills)["slots"]}
    assert len(lengths) >= 2          # at 100 BPM a half-length slot would be under 1.5 s


def test_quiet_sections_still_hold_longer_on_average():
    song = _song(100)
    slots = plan_edit(song, _mixed_shots())["slots"]
    mean = lambda e: statistics.mean(x["end"] - x["start"] for x in slots if x["section_energy"] == e)
    assert mean("low") > mean("high")


def test_slots_needed_predicts_the_plan():
    song = _song(105.5)
    stills = [{"id": f"s{i}", "kind": "still", "file": f"shots/stills/s{i}_1.jpg", "duration": 0} for i in range(300)]
    planned = len(plan_edit(song, stills, seed=9)["slots"])
    assert abs(slots_needed(song) - planned) <= 0.1 * planned


# ---------- shot finding (I4, looped sources) ----------

def test_aspect_warning():
    assert aspect_warning(1920, 1080) is None
    assert aspect_warning(1280, 720) is None
    assert "vertical" in aspect_warning(1080, 1920)
    assert "4:3" in aspect_warning(640, 480) or "not 16:9" in aspect_warning(640, 480)


def test_vertical_source_thumbs_are_letterboxed_not_stretched(tmp_path):
    video = tmp_path / "vertical.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=360x640:rate=30:duration=4",
                    "-pix_fmt", "yuv420p", "-c:v", "libx264", str(video)], check=True)
    shots = find_shots(video, tmp_path / "shots")
    with Image.open(tmp_path / "shots" / "thumbs" / f"{shots[0]['id']}.jpg") as im:
        assert im.size == (384, 216)
        left = im.convert("L").crop((0, 0, 100, 216))
        assert max(left.getdata()) < 40          # black bars at the sides


def test_repeated_footage_is_listed_once(tmp_path, four_scene_video):
    looped = tmp_path / "looped.mp4"
    listing = tmp_path / "list.txt"
    listing.write_text(f"file '{four_scene_video.as_posix()}'\n" * 2, encoding="utf-8")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
                    "-c", "copy", str(looped)], check=True)
    once = find_shots(four_scene_video, tmp_path / "a")
    twice = find_shots(looped, tmp_path / "b")
    assert len(twice) == len(once)


# ---------- composition (I6, I7, I8) ----------

@pytest.fixture
def project(tmp_path, four_scene_video):
    return _make_project(tmp_path / "proj", four_scene_video, LYRICS)


def test_no_pulsing_dot_beat_response():
    assert "accent-pulse" not in BEAT_RESPONSES
    assert all(l["beat_response"] in BEAT_RESPONSES for l in load_all_looks())


def test_accent_shows_only_while_a_lyric_is_up(project):
    [html] = build(project, load_look("warm-film"), "T", "A", project / "song.wav")
    doc = html.read_text(encoding="utf-8")
    data = json.loads(doc[doc.index("const DATA = ") + 13:doc.index(";\n", doc.index("const DATA = "))])
    assert [(a["start"], a["end"]) for a in data["accentSpans"]] == [(2.0, 5.0), (6.0, 9.5), (12.4, 18.0)]
    spans = data["accentSpans"]
    assert all(any(a["start"] <= p["t"] < a["end"] for a in spans) for p in data["pulses"])


def test_transitions_never_shrink_the_footage_below_full_frame(project):
    [html] = build(project, load_look("vivid-pop"), "T", "A", project / "song.wav")
    doc = html.read_text(encoding="utf-8")
    stage_tweens = [line for line in doc.splitlines() if 'fromTo("#stage"' in line]
    assert stage_tweens and not any("scale: 0." in line for line in stage_tweens)


def test_arabic_marks_the_composition_right_to_left(project):
    [html] = build(project, load_look("mono-contrast"), "T", "A", project / "song.wav", script_hint="arabic")
    doc = html.read_text(encoding="utf-8")
    data = json.loads(doc[doc.index("const DATA = ") + 13:doc.index(";\n", doc.index("const DATA = "))])
    assert data["rtl"] is True


# ---------- source logos (found on the first real run) ----------

def test_corner_sheet_is_written_at_full_detail(four_scene_video, tmp_path):
    find_shots(four_scene_video, tmp_path)
    with Image.open(tmp_path / "sheets" / "corners.jpg") as im:
        assert im.size[0] >= 600 and im.size[1] >= 300


def test_safe_area_keeps_full_frame_shots_clear_of_a_corner_logo():
    from cut_shots import crop_box
    safe = [0.11, 0.0, 0.89, 1.0]                      # logo sits in the left 11% of the frame
    w, h, x, y = crop_box(None, 1920, 1080, safe)
    assert x >= int(0.11 * 1920) and x + w <= 1920 and y + h <= 1080
    assert abs(w / h - 16 / 9) < 0.01
    # an explicit crop that reaches into the logo area is pushed out of it
    w, h, x, y = crop_box([0.0, 0.0, 0.5, 0.5], 1920, 1080, safe)
    assert x >= int(0.11 * 1920) and abs(w / h - 16 / 9) < 0.01


def test_no_safe_area_means_whole_frame():
    from cut_shots import crop_box
    assert crop_box(None, 1920, 1080) == (1920, 1080, 0, 0)
    assert crop_box(None, 640, 480) == (640, 360, 0, 60)


def test_safe_area_option_is_applied_when_cutting(four_scene_video, tmp_path):
    from cut_shots import cut_shots
    out = cut_shots(four_scene_video, [{"id": "a", "start": 1.0, "end": 1.0, "kind": "still", "crop": None}],
                    tmp_path, "none", safe_area=[0.5, 0.0, 0.5, 1.0])
    with Image.open(tmp_path / "stills" / "a_1.jpg") as im:
        assert im.size == (1920, 1080)
    assert out[0]["file"] == "shots/stills/a_1.jpg"
