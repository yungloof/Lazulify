"""The music folder: what is in it, and which file answers for a given track.

The folder is always a temporary one. Tests that need real audio use the one-second files
ffmpeg writes during the run and are skipped without it; the rest always run.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

import pytest

from lazulify import sources, tags
from lazulify.config import Settings
from lazulify.sources import LocalFileMissing, LocalLibrary, Source, resolve_source

Json = dict[str, Any]
Tone = Callable[[str], Path]
Tag = Callable[..., None]


@pytest.fixture
async def library(settings: Settings) -> AsyncIterator[LocalLibrary]:
    made = LocalLibrary(settings)
    yield made
    await made.close()


@pytest.fixture
def collection(tone: Tone, tag: Tag, music_dir: Path, png: bytes) -> dict[str, Path]:
    """A small folder with a bit of everything: an album, loose files, damage, clutter."""
    first = tone("Banda Fictícia - Disco Azul/01 Abertura.mp3")
    tag(first, title="Abertura", artist="Banda Fictícia", album="Disco Azul", number=1, date="2021")
    second = tone("Banda Fictícia - Disco Azul/02 Segunda Parte.flac")
    tag(
        second,
        title="Segunda Parte (feat. Convidada)",
        artist=["Banda Fictícia", "Convidada"],
        album="Disco Azul",
        album_artist="Banda Fictícia",
        number=2,
        date="2021",
    )
    (first.parent / "cover.png").write_bytes(png)
    loose = tone("Solta Sem Etiqueta.ogg")
    single = tone("Outra Gente/Compacto/01 Lado A.m4a")
    tag(single, title="Lado A", artist="Outra Gente", album="Compacto", number=1, cover=png)
    (music_dir / "quebrada.mp3").write_bytes(b"isto nao e audio" * 50)
    (music_dir / "vazia.flac").write_bytes(b"")
    (music_dir / "notas.txt").write_bytes(b"nao e musica")
    hidden = tone(".oculta/escondida.mp3")
    return {"first": first, "second": second, "loose": loose, "single": single, "hidden": hidden}


def named(listing: Json, name: str) -> Json:
    return next(record for record in listing["tracks"] if record["name"] == name)


def spotify_track(name: str, artist: str, *, album: str | None = None, duration_ms: int | None = 1000) -> Json:
    track: Json = {
        "type": "track",
        "uri": "spotify:track:S1",
        "name": name,
        "artists": [{"name": artist, "uri": "spotify:artist:X"}],
    }
    if album is not None:
        track["album"] = {"name": album, "uri": "spotify:album:Y"}
    if duration_ms is not None:
        track["duration_ms"] = duration_ms
    return track


# ------------------------------------------------------------------- spelling


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Coração Valente!", "coracao valente"),
        ("  BANDA   Fictícia ", "banda ficticia"),
        ("AC/DC", "ac dc"),
        ("Zé & Zézinho", "ze zezinho"),
        ("", ""),
    ],
)
def test_norm(text: str, expected: str) -> None:
    assert sources._norm(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Segunda Parte (feat. Convidada)", "segunda parte"),
        ("Disco Azul [Deluxe]", "disco azul"),
        ("Abertura - Remasterizado 2011", "abertura"),
        ("Abertura (Ao Vivo) - Remasterizado 2011", "abertura"),
        ("(Intro)", "intro"),  # nothing left once the brackets go: keep the name
        ("Abertura", "abertura"),
    ],
)
def test_loose(text: str, expected: str) -> None:
    assert sources._loose(text) == expected


def test_source_json() -> None:
    assert Source("web", "spotify:track:S1").json() == {"kind": "web", "url": "spotify:track:S1"}
    local = Source("local", "/media/a.mp3", "X:/musicas/a.mp3", 1234, "MP3")
    assert local.json() == {"kind": "local", "url": "/media/a.mp3", "path": "X:/musicas/a.mp3", "size": 1234, "format": "MP3"}


# --------------------------------------------------------------------- folder


def test_folder_is_the_chosen_one(settings: Settings, music_dir: Path) -> None:
    library = LocalLibrary(settings)
    assert library.folder == music_dir
    assert library.is_default is False


def test_folder_falls_back_to_the_default(tmp_path: Path) -> None:
    library = LocalLibrary(Settings())
    assert library.folder == sources.DEFAULT_FOLDER
    assert library.is_default is True
    assert tmp_path in library.folder.parents  # and the default, in tests, is temporary


def test_choose_another_folder(settings: Settings, tmp_path: Path) -> None:
    other = tmp_path / "outra pasta"
    other.mkdir()
    library = LocalLibrary(settings)
    assert library.choose(str(other)) == other
    assert library.folder == other
    assert Settings().get("music_dir") == str(other)  # written to the settings file


def test_choose_accepts_quotes_spaces_and_variables(settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    other = tmp_path / "outra pasta"
    other.mkdir()
    library = LocalLibrary(settings)
    assert library.choose(f'  "{other}"  ') == other
    monkeypatch.setenv("LAZULIFY_TEST_PASTA", str(tmp_path))
    assert library.choose(os.path.join("$LAZULIFY_TEST_PASTA", "outra pasta")) == other


@pytest.mark.parametrize("raw", ["", "   ", None, 42, ["lista"]])
def test_choose_nothing_goes_back_to_the_default(settings: Settings, raw: object) -> None:
    library = LocalLibrary(settings)
    assert library.choose(raw) == sources.DEFAULT_FOLDER
    assert library.is_default is True
    assert settings.get("music_dir") is None


def test_choose_refuses_a_relative_path(settings: Settings, music_dir: Path) -> None:
    library = LocalLibrary(settings)
    with pytest.raises(ValueError, match="caminho completo"):
        library.choose("musicas/minhas")
    assert library.folder == music_dir  # the choice before stays


def test_choose_refuses_a_folder_that_is_not_there(settings: Settings, music_dir: Path, tmp_path: Path) -> None:
    library = LocalLibrary(settings)
    with pytest.raises(ValueError, match="não existe"):
        library.choose(str(tmp_path / "nao-existe"))
    file = tmp_path / "arquivo.txt"
    file.write_bytes(b"x")
    with pytest.raises(ValueError, match="não existe"):
        library.choose(str(file))
    assert library.folder == music_dir


def test_reveal_opens_the_chosen_folder(settings: Settings, music_dir: Path, opened: list[str]) -> None:
    LocalLibrary(settings).reveal()
    assert opened == [str(music_dir)]


def test_reveal_creates_the_default_folder_first(opened: list[str]) -> None:
    library = LocalLibrary(Settings())
    assert not sources.DEFAULT_FOLDER.exists()
    library.reveal()
    assert sources.DEFAULT_FOLDER.is_dir()
    assert opened == [str(sources.DEFAULT_FOLDER)]


def test_reveal_refuses_a_chosen_folder_that_is_gone(settings: Settings, tmp_path: Path, opened: list[str]) -> None:
    gone = tmp_path / "sumiu"
    settings.set("music_dir", str(gone))
    with pytest.raises(ValueError, match="não existe mais"):
        LocalLibrary(settings).reveal()
    assert not gone.exists()  # only the default folder is ever created
    assert opened == []


# ------------------------------------------------------------- /media mapping


@pytest.fixture
def files(music_dir: Path, tmp_path: Path) -> Path:
    """Files that only need to exist: ``file_for`` never opens them."""
    (music_dir / "Disco Azul").mkdir()
    (music_dir / "Disco Azul" / "01 Abertura.mp3").write_bytes(b"x")
    (music_dir / "solta.FLAC").write_bytes(b"x")
    (music_dir / "notas.txt").write_bytes(b"x")
    (music_dir / "pasta.mp3").mkdir()
    (tmp_path / "fora.mp3").write_bytes(b"x")
    return music_dir


@pytest.mark.parametrize("relative", ["Disco Azul/01 Abertura.mp3", "solta.FLAC"])
def test_file_for_a_file_in_the_folder(settings: Settings, files: Path, relative: str) -> None:
    found = LocalLibrary(settings).file_for(relative)
    assert found == files.joinpath(*relative.split("/")).resolve()


@pytest.mark.parametrize(
    "relative",
    [
        "../fora.mp3",
        "Disco Azul/../../fora.mp3",
        "Disco Azul/../solta.FLAC",  # stays inside, but ".." is never accepted
        "./solta.FLAC",
        "Disco Azul//01 Abertura.mp3",
        "/solta.FLAC",
        "solta.FLAC/",
        "Disco Azul\\01 Abertura.mp3",
        "..\\fora.mp3",
        "C:/Windows/win.ini",
        "C:solta.FLAC",
        "solta.FLAC\x00.mp3",
        "notas.txt",
        "pasta.mp3",  # a folder with an audio name is not a file
        "nao-existe.mp3",
        "Disco Azul",
        "",
    ],
)
def test_file_for_refuses_everything_else(settings: Settings, files: Path, relative: str) -> None:
    assert LocalLibrary(settings).file_for(relative) is None


def test_file_for_when_the_folder_is_gone(settings: Settings, tmp_path: Path) -> None:
    settings.set("music_dir", str(tmp_path / "sumiu"))
    assert LocalLibrary(settings).file_for("solta.mp3") is None


# -------------------------------------------------------------------- listing


async def test_listing_an_empty_folder(library: LocalLibrary, music_dir: Path) -> None:
    assert await library.listing() == {
        "folder": str(music_dir),
        "default": False,
        "exists": True,
        "total": 0,
        "bytes": 0,
        "duration_ms": 0,
        "untagged": 0,
        "tracks": [],
        "damaged": [],
        "formats": sorted(set(tags.FORMATS.values())),
    }


async def test_listing_a_folder_that_is_not_there(settings: Settings, tmp_path: Path) -> None:
    gone = tmp_path / "sumiu"
    settings.set("music_dir", str(gone))
    library = LocalLibrary(settings)
    listing = await library.listing()
    assert (listing["folder"], listing["exists"], listing["total"], listing["tracks"]) == (str(gone), False, 0, [])
    assert not gone.exists()  # looking never creates it
    await library.close()


async def test_listing_the_default_folder_says_so(tmp_path: Path) -> None:
    library = LocalLibrary(Settings())
    listing = await library.listing()
    assert listing["default"] is True
    assert listing["folder"] == str(sources.DEFAULT_FOLDER)
    assert listing["exists"] is False
    assert not sources.DEFAULT_FOLDER.exists()
    await library.close()


async def test_listing_without_real_audio_only_reports_damage(library: LocalLibrary, music_dir: Path) -> None:
    (music_dir / "sub").mkdir()
    (music_dir / "sub" / "b.mp3").write_bytes(b"isto nao e audio" * 50)
    (music_dir / "a.ogg").write_bytes(b"")
    (music_dir / "capa.jpg").write_bytes(b"x")
    listing = await library.listing()
    assert listing["total"] == 0
    assert listing["damaged"] == [{"path": "a.ogg", "name": "a.ogg"}, {"path": "sub/b.mp3", "name": "b.mp3"}]


async def test_listing(library: LocalLibrary, collection: dict[str, Path], music_dir: Path) -> None:
    listing = await library.listing()
    assert listing["folder"] == str(music_dir)
    assert listing["default"] is False
    assert listing["exists"] is True
    assert listing["total"] == 4
    assert listing["untagged"] == 1
    assert listing["bytes"] == sum(collection[key].stat().st_size for key in ("first", "second", "loose", "single"))
    assert 3600 <= listing["duration_ms"] <= 5200  # four files of about a second each
    assert listing["damaged"] == [
        {"path": "quebrada.mp3", "name": "quebrada.mp3"},
        {"path": "vazia.flac", "name": "vazia.flac"},
    ]
    # Album order: by album artist, album, disc, number. The file with no tags has no artist.
    assert [record["name"] for record in listing["tracks"]] == [
        "Solta Sem Etiqueta",
        "Abertura",
        "Segunda Parte (feat. Convidada)",
        "Lado A",
    ]
    assert "escondida" not in {record["name"] for record in listing["tracks"]}  # folders starting with a dot


async def test_listing_track_record(library: LocalLibrary, collection: dict[str, Path]) -> None:
    listing = await library.listing()
    record = named(listing, "Abertura")
    ident = record["id"]
    assert ident.startswith("local") and len(ident) == 21
    assert record["uri"] == f"local:track:{ident}"
    assert record["type"] == "track"
    assert record["artists"] == [{"name": "Banda Fictícia", "uri": None}]
    assert record["album"]["name"] == "Disco Azul"
    assert record["album"]["artist"] == "Banda Fictícia"
    assert record["album"]["year"] == 2021
    assert record["album"]["uri"].startswith("local:album:")
    assert 900 <= record["duration_ms"] <= 1300
    assert (record["explicit"], record["playable"], record["tagged"], record["color"]) == (False, True, True, None)
    assert record["number"] == 1
    assert "disc" not in record
    assert record["source"] == {
        "kind": "local",
        "url": "/media/Banda%20Fict%C3%ADcia%20-%20Disco%20Azul/01%20Abertura.mp3",
        "path": str(collection["first"]),
        "size": collection["first"].stat().st_size,
        "format": "MP3",
    }


async def test_listing_tracks_of_one_album_share_its_address(library: LocalLibrary, collection: dict[str, Path]) -> None:
    listing = await library.listing()
    first, second, single = (named(listing, name) for name in ("Abertura", "Segunda Parte (feat. Convidada)", "Lado A"))
    assert first["album"]["uri"] == second["album"]["uri"]
    assert first["album"]["uri"] != single["album"]["uri"]
    assert second["artists"] == [{"name": "Banda Fictícia", "uri": None}, {"name": "Convidada", "uri": None}]
    assert len({record["id"] for record in listing["tracks"]}) == 4


async def test_listing_pictures(library: LocalLibrary, collection: dict[str, Path]) -> None:
    listing = await library.listing()
    for name in ("Abertura", "Lado A"):  # a cover beside the file, a cover inside it
        record = named(listing, name)
        assert record["image"].startswith(f"/art/{record['id']}?v=")
        assert record["image"].rpartition("=")[2].isdigit()
        assert record["image_lg"] == record["image"]
    loose = named(listing, "Solta Sem Etiqueta")
    assert (loose["image"], loose["image_lg"], loose["album"], loose["tagged"]) == (None, None, None, False)
    assert loose["artists"] == []


async def test_listing_a_new_cover_changes_the_picture_address(
    library: LocalLibrary, collection: dict[str, Path], png: bytes
) -> None:
    before = named(await library.listing(), "Abertura")["image"]
    cover = collection["first"].parent / "cover.png"
    cover.write_bytes(png + b"outra")
    stamp = cover.stat().st_mtime_ns + 5_000_000_000
    os.utime(cover, ns=(stamp, stamp))
    after = named(await library.listing(fresh=True), "Abertura")["image"]
    assert after != before  # so the interface does not keep showing the old one


async def test_ids_come_from_the_path_and_stay_the_same(settings: Settings, collection: dict[str, Path]) -> None:
    one, two = LocalLibrary(settings), LocalLibrary(settings)
    first = {record["name"]: record["id"] for record in (await one.listing())["tracks"]}
    second = {record["name"]: record["id"] for record in (await two.listing())["tracks"]}
    assert first == second
    renamed = collection["loose"].with_name("Outro Nome.ogg")
    collection["loose"].rename(renamed)
    third = {record["name"]: record["id"] for record in (await one.listing(fresh=True))["tracks"]}
    assert third["Abertura"] == first["Abertura"]
    assert third["Outro Nome"] != first["Solta Sem Etiqueta"]
    await one.close()
    await two.close()


async def test_a_second_look_only_opens_files_that_changed(
    library: LocalLibrary, collection: dict[str, Path], tag: Tag, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[str] = []
    real = tags.read

    def counting(path: Path, root: Path) -> tags.Tags:
        opened.append(path.name)
        return real(path, root)

    monkeypatch.setattr(tags, "read", counting)
    await library.listing()
    assert sorted(opened) == sorted(
        ["01 Abertura.mp3", "02 Segunda Parte.flac", "Solta Sem Etiqueta.ogg", "01 Lado A.m4a", "quebrada.mp3", "vazia.flac"]
    )
    opened.clear()
    await library.listing(fresh=True)
    assert opened == []
    tag(collection["loose"], title="Agora Com Etiqueta", artist="Banda Fictícia")
    listing = await library.listing(fresh=True)
    assert opened == ["Solta Sem Etiqueta.ogg"]
    assert listing["untagged"] == 0
    assert named(listing, "Agora Com Etiqueta")["tagged"] is True


async def test_on_change_fires_when_the_folder_changed(settings: Settings, collection: dict[str, Path], tone: Tone) -> None:
    changes: list[str] = []
    library = LocalLibrary(settings, on_change=lambda: changes.append("mudou"))
    assert (await library.listing())["total"] == 4
    assert changes == []  # the first look is not a change
    await library.listing(fresh=True)
    assert changes == []
    tone("Nova.wav")
    assert (await library.listing(fresh=True))["total"] == 5
    assert changes == ["mudou"]
    collection["loose"].unlink()
    assert (await library.listing(fresh=True))["total"] == 4
    assert changes == ["mudou", "mudou"]
    await library.close()


async def test_listing_follows_the_folder_when_another_is_chosen(
    library: LocalLibrary, collection: dict[str, Path], tmp_path: Path
) -> None:
    assert (await library.listing())["total"] == 4
    other = tmp_path / "outra"
    other.mkdir()
    library.choose(str(other))
    listing = await library.listing()
    assert (listing["folder"], listing["total"]) == (str(other), 0)


async def test_warm_reads_the_folder_in_the_background(library: LocalLibrary, collection: dict[str, Path]) -> None:
    library.warm()
    assert library._refresh is not None
    await library._refresh
    assert library._index is not None and len(library._index.entries) == 4


# ------------------------------------------------------- one track's own data


async def test_track_lyrics_and_art_by_id(library: LocalLibrary, collection: dict[str, Path], png: bytes) -> None:
    assert library.track("local0000000000000000") is None  # nothing is known before a look
    listing = await library.listing()
    first, single, loose = (named(listing, name) for name in ("Abertura", "Lado A", "Solta Sem Etiqueta"))

    assert library.track(first["id"]) == first
    assert library.track("local0000000000000000") is None

    made_up = "[00:01.00]O relógio da cozinha aprendeu a nadar\n[00:04.00]Guardei três nuvens na gaveta do meio"
    collection["first"].with_suffix(".lrc").write_bytes(made_up.encode("utf-8"))
    assert await library.lyrics(first["id"]) == made_up
    assert await library.lyrics(single["id"]) is None
    assert await library.lyrics("local0000000000000000") is None

    assert await library.art(first["id"]) == (png, "image/png")  # cover.png beside it
    assert await library.art(single["id"]) == (png, "image/png")  # the picture inside it
    assert await library.art(loose["id"]) is None
    assert await library.art("local0000000000000000") is None


async def test_art_looks_at_the_folder_when_it_has_not_yet(settings: Settings, collection: dict[str, Path], png: bytes) -> None:
    seen = LocalLibrary(settings)
    ident = named(await seen.listing(), "Abertura")["id"]
    fresh = LocalLibrary(settings)  # as after a restart: the interface still has the old address
    assert await fresh.art(ident) == (png, "image/png")
    await seen.close()
    await fresh.close()


# -------------------------------------------------------------------- resolve


async def test_resolve_a_local_track(library: LocalLibrary, collection: dict[str, Path]) -> None:
    record = named(await library.listing(), "Abertura")
    source = await resolve_source(library, {"uri": record["uri"]})
    assert source.kind == "local"
    assert source.json() == record["source"]
    assert Path(source.path or "") == collection["first"]


async def test_resolve_a_local_track_that_was_never_there(library: LocalLibrary, collection: dict[str, Path]) -> None:
    await library.listing()
    with pytest.raises(LocalFileMissing):
        await resolve_source(library, {"uri": "local:track:local0000000000000000"})


async def test_resolve_a_local_track_whose_file_is_gone(library: LocalLibrary, collection: dict[str, Path]) -> None:
    record = named(await library.listing(), "Abertura")
    collection["first"].unlink()
    with pytest.raises(LocalFileMissing):
        await resolve_source(library, {"uri": record["uri"]})


@pytest.mark.parametrize(
    "track",
    [
        spotify_track("Abertura", "Banda Fictícia"),
        spotify_track("ABERTURA!", "banda ficticia"),  # case, accents and punctuation set aside
        spotify_track("Abertura", "Banda Fictícia", duration_ms=None),  # length unknown
        spotify_track("Abertura", "Banda Fictícia", duration_ms=0),
        spotify_track("Abertura", "Banda Fictícia", duration_ms=7500),  # within a few seconds
        spotify_track("Abertura", "Banda Fictícia", album="Disco Azul", duration_ms=200_000),  # same album settles it
        spotify_track("Abertura", "Banda Fictícia", album="Disco Azul (Deluxe)", duration_ms=200_000),
        spotify_track("Abertura - Remasterizado 2011", "Banda Fictícia", album="Disco Azul"),
        spotify_track("Abertura (Ao Vivo)", "Banda Fictícia", album="Disco Azul [Edição Especial]"),
    ],
)
async def test_resolve_finds_the_file_that_is_the_same_recording(
    library: LocalLibrary, collection: dict[str, Path], track: Json
) -> None:
    await library.listing()
    source = await resolve_source(library, track)
    assert source.kind == "local"
    assert Path(source.path or "") == collection["first"]


async def test_resolve_matches_any_of_the_files_artists(library: LocalLibrary, collection: dict[str, Path]) -> None:
    await library.listing()
    for artist in ("Banda Fictícia", "Convidada"):
        source = await resolve_source(library, spotify_track("Segunda Parte (feat. Convidada)", artist))
        assert Path(source.path or "") == collection["second"]
    loosely = await resolve_source(library, spotify_track("Segunda Parte", "Banda Fictícia", album="Disco Azul"))
    assert Path(loosely.path or "") == collection["second"]


@pytest.mark.parametrize(
    "track",
    [
        spotify_track("Abertura", "Outro Artista"),
        spotify_track("Outra Música", "Banda Fictícia"),
        spotify_track("Abertura", "Banda Fictícia", duration_ms=200_000),  # same names, another recording
        spotify_track("Abertura", "Banda Fictícia", album="Outro Disco", duration_ms=200_000),
        spotify_track("Abertura - Remasterizado 2011", "Banda Fictícia"),  # a loose title needs the album too
        spotify_track("Abertura - Remasterizado 2011", "Banda Fictícia", album="Outro Disco"),
        spotify_track("Abertura (Ao Vivo)", "Banda Fictícia", album="Disco Azul", duration_ms=200_000),
        spotify_track("", "Banda Fictícia"),
        spotify_track("Abertura", ""),
        {"uri": "spotify:track:S1", "name": "Abertura"},
        {"uri": "spotify:track:S1", "name": "Abertura", "artists": []},
        {"uri": "spotify:track:S1", "name": "Abertura", "artists": "Banda Fictícia"},
        {"uri": "spotify:track:S1", "name": "Abertura", "artists": ["Banda Fictícia"]},
        {"uri": "spotify:track:S1"},
    ],
)
async def test_resolve_leaves_the_rest_to_spotify(library: LocalLibrary, collection: dict[str, Path], track: Json) -> None:
    await library.listing()
    assert await resolve_source(library, track) == Source("web", "spotify:track:S1")


async def test_resolve_goes_to_spotify_when_the_matching_file_is_gone(library: LocalLibrary, collection: dict[str, Path]) -> None:
    await library.listing()
    collection["first"].unlink()
    source = await resolve_source(library, spotify_track("Abertura", "Banda Fictícia"))
    assert source.json() == {"kind": "web", "url": "spotify:track:S1"}


async def test_resolve_with_an_empty_folder(library: LocalLibrary) -> None:
    assert await resolve_source(library, spotify_track("Abertura", "Banda Fictícia")) == Source("web", "spotify:track:S1")
    assert await resolve_source(library, {}) == Source("web", "")
    with pytest.raises(LocalFileMissing):
        await resolve_source(library, {"uri": "local:track:local0000000000000000"})
