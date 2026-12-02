from common import slugify, project_dirs


def test_slugify_spaces_and_unicode():
    assert slugify("Dil Ka Safar (Final Mix)") == "dil-ka-safar-final-mix"
    assert slugify("दिल का सफर") == "video"
    assert len(slugify("a" * 200)) == 60


def test_project_dirs_created(tmp_path):
    d = project_dirs(tmp_path / "my song")
    assert set(d) == {"source", "shots", "analysis", "hyperframes", "output"}
    assert all(p.is_dir() for p in d.values())
