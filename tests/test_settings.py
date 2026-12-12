from screenrecognition.settings import Settings


def test_value_is_still_there_after_restart(tmp_path):
    path = tmp_path / "data" / "settings.json"
    Settings(path).set("box", [0.1, 0.2, 0.3, 0.4])
    assert Settings(path).get("box") == [0.1, 0.2, 0.3, 0.4]


def test_missing_value_gives_the_default(tmp_path):
    assert Settings(tmp_path / "settings.json").get("box", "none") == "none"


def test_setting_none_forgets_the_value(tmp_path):
    path = tmp_path / "settings.json"
    s = Settings(path)
    s.set("box", [0, 0, 1, 1])
    s.set("box", None)
    assert Settings(path).get("box", "gone") == "gone"


def test_damaged_file_is_set_aside_and_the_program_still_starts(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{ not json")
    s = Settings(path)
    assert s.get("box") is None
    assert (tmp_path / "settings.damaged.json").read_text() == "{ not json"
