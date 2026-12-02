from download import build_command


def test_download_command_single_video_no_audio(tmp_path):
    cmd = build_command("https://youtu.be/x?list=PL1", tmp_path)
    assert "--no-playlist" in cmd
    assert "bestvideo[height<=1080]" in " ".join(cmd)
    assert "--restrict-filenames" in cmd
