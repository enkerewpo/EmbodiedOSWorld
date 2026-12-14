import pytest
from embodiedosworld.downloads import robot_file


def test_a_chosen_folder_is_never_filled(tmp_path, monkeypatch):
    monkeypatch.setenv("EMBODIEDOSWORLD_ASSETS", str(tmp_path))
    monkeypatch.setattr("embodiedosworld.downloads._run", lambda *_, **__: pytest.fail("downloaded"))
    with pytest.raises(FileNotFoundError, match="EMBODIEDOSWORLD_ASSETS"):
        robot_file("pal_tiago/tiago.xml")


def test_a_missing_robot_is_downloaded_once(tmp_path, monkeypatch):
    runs = []

    def fetch(script):
        runs.append(script)
        (tmp_path/"third_party/menagerie/arm").mkdir(parents=True)
        (tmp_path/"third_party/menagerie/arm/arm.xml").touch()

    monkeypatch.delenv("EMBODIEDOSWORLD_ASSETS", raising=False)
    monkeypatch.setattr("embodiedosworld.downloads._ROOT", tmp_path)
    monkeypatch.setattr("embodiedosworld.downloads._run", fetch)
    for _ in range(2):
        assert robot_file("arm/arm.xml").exists()
    assert runs == ["fetch_assets.py"]
