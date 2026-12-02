import json
import subprocess

import numpy as np
from PIL import Image

import add_intro


def _ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def _durations(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration:format=duration",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    d = json.loads(out)
    streams = {s["codec_type"]: float(s["duration"]) for s in d["streams"]}
    return float(d["format"]["duration"]), streams


def test_build_intro_writes_composition_and_media(tmp_path):
    index = add_intro.build_intro(tmp_path / "intro", ("A & B", "Music", "Presents"), 3.5)
    doc = index.read_text(encoding="utf-8")
    assert "{{" not in doc and "A &amp; B" in doc and 'data-duration="3.5"' in doc
    for name in ("teko.woff2", "distress.png", "splatter.png"):
        assert (tmp_path / "intro" / "media" / name).stat().st_size > 0
    mask = np.asarray(Image.open(tmp_path / "intro" / "media" / "distress.png"))
    assert mask.shape == (1080, 1920, 4) and 0.6 < mask[..., 3].mean() / 255 < 0.97


def test_textures_are_deterministic(tmp_path):
    add_intro.write_splatter(tmp_path / "a.png")
    add_intro.write_splatter(tmp_path / "b.png")
    assert (tmp_path / "a.png").read_bytes() == (tmp_path / "b.png").read_bytes()


def test_splice_keeps_audio_and_video_in_step(tmp_path):
    intro, body, out = tmp_path / "intro.mp4", tmp_path / "body.mp4", tmp_path / "out.mp4"
    _ffmpeg("-f", "lavfi", "-i", "color=c=red:s=320x180:r=30:d=1.5", "-pix_fmt", "yuv420p", intro)
    _ffmpeg("-f", "lavfi", "-i", "testsrc=s=320x180:r=30:d=4", "-f", "lavfi", "-i", "sine=f=440:r=48000:d=4",
            "-ac", "2", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", body)
    add_intro.splice(intro, body, out)
    total, streams = _durations(out)
    assert abs(total - 5.5) < 0.1
    assert abs(streams["video"] - streams["audio"]) < 0.06


def test_add_intro_never_stacks_two_intros(tmp_path, monkeypatch):
    out_dir = tmp_path / "output"
    out_dir.mkdir()
    _ffmpeg("-f", "lavfi", "-i", "testsrc=s=320x180:r=30:d=2", "-f", "lavfi", "-i", "sine=r=48000:d=2",
            "-ac", "2", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", out_dir / "final.mp4")
    fake = tmp_path / "fake-intro.mp4"
    _ffmpeg("-f", "lavfi", "-i", "color=c=black:s=320x180:r=30:d=1", "-pix_fmt", "yuv420p", fake)
    monkeypatch.setattr(add_intro, "render_intro", lambda d, fps: fake)
    for _ in range(2):
        add_intro.add_intro(tmp_path)
    assert (out_dir / "final-nointro.mp4").exists()
    assert abs(_durations(out_dir / "final.mp4")[0] - 3.0) < 0.1


def test_no_render_leaves_the_video_alone(tmp_path):
    (tmp_path / "output").mkdir()
    (tmp_path / "output" / "final.mp4").write_bytes(b"x")
    add_intro.add_intro(tmp_path, render=False)
    assert (tmp_path / "output" / "final.mp4").exists()
    assert not (tmp_path / "output" / "final-nointro.mp4").exists()
