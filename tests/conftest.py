import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import subprocess

import pytest


def _ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


@pytest.fixture(scope="session")
def four_scene_video(tmp_path_factory):
    """12 s, 640x360: red, black, blue test pattern, green; 3 s each. Detailed (noisy) so it is 'sharp'."""
    out = tmp_path_factory.mktemp("vid") / "four scene.mp4"
    parts = [
        "testsrc2=size=640x360:rate=30:duration=3,hue=h=0",
        "color=c=black:size=640x360:rate=30:duration=3",
        "testsrc=size=640x360:rate=30:duration=3",
        "smptebars=size=640x360:rate=30:duration=3",
    ]
    inputs = []
    for p in parts:
        inputs += ["-f", "lavfi", "-i", p]
    _ffmpeg(*inputs, "-filter_complex", "[0:v][1:v][2:v][3:v]concat=n=4:v=1:a=0,format=yuv420p",
            "-c:v", "libx264", "-g", "30", out)
    return out


@pytest.fixture(scope="session")
def one_scene_30s_video(tmp_path_factory):
    out = tmp_path_factory.mktemp("vid") / "one_scene.mp4"
    _ffmpeg("-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30:duration=30", "-pix_fmt", "yuv420p",
            "-c:v", "libx264", out)
    return out
