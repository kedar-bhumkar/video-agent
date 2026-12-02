from common import free_gb
from preflight import space_problems


def test_free_gb_works_for_a_folder_that_does_not_exist_yet(tmp_path):
    assert free_gb(tmp_path / "not" / "made" / "yet") > 0


def test_space_problems_names_the_short_drive(tmp_path):
    problems = space_problems([tmp_path], need_gb=10**9)
    assert len(problems) == 1 and str(tmp_path) in problems[0] and "GB free" in problems[0]


def test_space_problems_empty_when_enough(tmp_path):
    assert space_problems([tmp_path], need_gb=0.000001) == []
