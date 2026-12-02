from setup_project import choose_folder


def test_default_folder_uses_the_slug(tmp_path):
    p = choose_folder("Dil Ka Safar", root=tmp_path)
    assert p == tmp_path / "dil-ka-safar" and (p / "analysis").is_dir()


def test_existing_project_gets_a_new_folder(tmp_path):
    first = choose_folder("My Song", root=tmp_path)
    (first / "source" / "source.mp4").write_bytes(b"x")
    assert choose_folder("My Song", root=tmp_path) == tmp_path / "my-song-2"


def test_non_ascii_titles_do_not_share_one_folder(tmp_path):
    a = choose_folder("दिल का सफर", root=tmp_path)
    (a / "song.mp3").write_bytes(b"x")
    b = choose_folder("या लैल", root=tmp_path)
    assert a != b


def test_named_project_folder_is_used_exactly(tmp_path):
    target = tmp_path / "my exact folder"
    assert choose_folder("Anything", project=target) == target and (target / "shots").is_dir()
