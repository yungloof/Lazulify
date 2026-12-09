"""Where Lazulify keeps its files, and the small JSON settings file. Always in a temporary home."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from lazulify.config import Settings, data_dir


def test_home_is_the_temporary_folder(home: Path, tmp_path: Path) -> None:
    """The guard every other test relies on: the data folder is never the user's own."""
    assert os.environ["LAZULIFY_HOME"] == str(home)
    assert data_dir() == home
    assert tmp_path in data_dir().parents


def test_data_dir_creates_the_folder(home: Path) -> None:
    assert not home.exists()
    assert data_dir() == home
    assert home.is_dir()


def test_data_dir_creates_missing_parents(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    deep = tmp_path / "a" / "b" / "c"
    monkeypatch.setenv("LAZULIFY_HOME", str(deep))
    assert data_dir() == deep
    assert deep.is_dir()


def test_default_music_folder_is_temporary_too(tmp_path: Path) -> None:
    from lazulify import sources

    assert tmp_path in sources.DEFAULT_FOLDER.parents
    assert not sources.DEFAULT_FOLDER.exists()


def test_settings_start_with_the_defaults(home: Path) -> None:
    settings = Settings()
    assert settings.path == home / "settings.json"
    assert settings.values == Settings.defaults
    assert settings.get("audio_engine") is True
    assert settings.get("music_dir") is None
    assert settings.get("last_device") is None
    assert not settings.path.exists()  # nothing is written until something changes


def test_settings_do_not_share_their_values_with_the_defaults() -> None:
    settings = Settings()
    settings.set("music_dir", "X:/musicas")
    assert Settings.defaults["music_dir"] is None
    assert Settings().values is not Settings.defaults


def test_set_writes_the_file_and_a_new_instance_reads_it(home: Path) -> None:
    settings = Settings()
    settings.set("music_dir", "X:/musicas")
    settings.set("audio_engine", False)
    settings.set("window", {"width": 1280, "height": 800})

    on_disk = json.loads((home / "settings.json").read_text("utf-8"))
    assert on_disk["music_dir"] == "X:/musicas"
    assert on_disk["audio_engine"] is False
    assert set(on_disk) == set(Settings.defaults)

    again = Settings()
    assert again.get("music_dir") == "X:/musicas"
    assert again.get("audio_engine") is False
    assert again.get("window") == {"width": 1280, "height": 800}


def test_set_refuses_unknown_keys(home: Path) -> None:
    settings = Settings()
    with pytest.raises(KeyError):
        settings.set("tema", "escuro")
    assert "tema" not in settings.values
    assert not (home / "settings.json").exists()


def test_get_of_an_unknown_key_is_none() -> None:
    assert Settings().get("tema") is None


def test_setting_the_same_value_does_not_write(home: Path) -> None:
    settings = Settings()
    settings.set("audio_engine", True)  # already the default
    assert not settings.path.exists()
    settings.set("music_dir", "X:/musicas")
    settings.path.write_text("marcador", "utf-8")
    settings.set("music_dir", "X:/musicas")
    assert settings.path.read_text("utf-8") == "marcador"


@pytest.mark.parametrize("content", ["{ isto não é json", "", "[1, 2, 3]", '"texto"', "null"])
def test_a_broken_file_falls_back_to_the_defaults(home: Path, content: str) -> None:
    home.mkdir(parents=True)
    (home / "settings.json").write_text(content, "utf-8")
    settings = Settings()
    assert settings.values == Settings.defaults
    settings.set("music_dir", "X:/musicas")  # and the next change repairs the file
    assert json.loads(settings.path.read_text("utf-8"))["music_dir"] == "X:/musicas"


def test_unknown_keys_in_the_file_are_ignored_and_known_ones_kept(home: Path) -> None:
    home.mkdir(parents=True)
    (home / "settings.json").write_text(
        json.dumps({"music_dir": "X:/musicas", "tema": "escuro", "audio_engine": False}), "utf-8"
    )
    settings = Settings()
    assert settings.get("music_dir") == "X:/musicas"
    assert settings.get("audio_engine") is False
    assert "tema" not in settings.values
    assert settings.get("last_device") is None  # a key the file lacks keeps its default


def test_an_explicit_path_is_used_instead_of_the_home(tmp_path: Path, home: Path) -> None:
    path = tmp_path / "outro" / "lugar.json"
    path.parent.mkdir()
    settings = Settings(path)
    settings.set("last_device", "aparelho-1")
    assert json.loads(path.read_text("utf-8"))["last_device"] == "aparelho-1"
    assert not (home / "settings.json").exists()
    assert Settings(path).get("last_device") == "aparelho-1"


def test_a_folder_that_cannot_be_written_does_not_raise(tmp_path: Path) -> None:
    settings = Settings(tmp_path / "pasta-que-nao-existe" / "settings.json")
    settings.set("last_device", "aparelho-1")
    assert settings.get("last_device") == "aparelho-1"  # kept in memory for this run
