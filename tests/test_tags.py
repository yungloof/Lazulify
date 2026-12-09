"""Reading tags, covers and lyrics from audio files.

The audio is one second of a sine wave that ffmpeg writes during the run, tagged with mutagen
inside each test. Tests that need it are skipped when ffmpeg is missing; the ones about names,
damaged files and ``.lrc`` files beside a track need no real audio and always run. Every lyric
line is made up.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from lazulify import tags

Tone = Callable[[str], Path]
Tag = Callable[..., None]

FORMATS = [("mp3", "MP3"), ("flac", "FLAC"), ("ogg", "Ogg Vorbis"), ("m4a", "M4A")]
SUFFIXES = [suffix for suffix, _ in FORMATS]
LINES = "O relógio da cozinha aprendeu a nadar\nGuardei três nuvens na gaveta do meio"
TIMED = "[00:01.00]O relógio da cozinha aprendeu a nadar\n[00:04.00]Guardei três nuvens na gaveta do meio"


# ------------------------------------------------------------------ real tags


@pytest.mark.parametrize(("suffix", "label"), FORMATS)
def test_read_tags(tone: Tone, tag: Tag, music_dir: Path, suffix: str, label: str) -> None:
    path = tone(f"pasta qualquer/arquivo.{suffix}")
    tag(
        path,
        title="Maré de Vidro",
        artist="Os Inventados",
        album="Disco de Teste",
        album_artist="Vários Fictícios",
        number="3/12",
        disc="1/2",
        date="2019-05-04",
    )
    info = tags.read(path, music_dir)
    assert info.title == "Maré de Vidro"
    assert info.artists == ("Os Inventados",)
    assert info.album == "Disco de Teste"
    assert info.album_artist == "Vários Fictícios"
    assert info.number == 3
    assert info.disc == 1
    assert info.year == 2019
    assert 900 <= info.duration_ms <= 1300  # one second of sound, give or take the codec's padding
    assert info.format == label
    assert info.has_cover is False
    assert info.tagged is True
    assert info.damaged is False


@pytest.mark.parametrize("suffix", SUFFIXES)
def test_read_several_artists(tone: Tone, tag: Tag, music_dir: Path, suffix: str) -> None:
    path = tone(f"varios.{suffix}")
    tag(path, title="Dueto", artist=["Ana Fictícia", "Beto Inventado"])
    info = tags.read(path, music_dir)
    assert info.artists == ("Ana Fictícia", "Beto Inventado")
    assert info.album_artist == "Ana Fictícia"  # no album artist of its own: the first one answers


@pytest.mark.parametrize(
    ("written", "expected"),
    [
        ("Ana Fictícia; Beto Inventado", ("Ana Fictícia", "Beto Inventado")),
        ("Ana Fictícia / Beto Inventado", ("Ana Fictícia", "Beto Inventado")),
        ("Ana Fictícia;Ana Fictícia; Beto Inventado", ("Ana Fictícia", "Beto Inventado")),
        ("AC/DC de Mentira", ("AC/DC de Mentira",)),
        ("Ana, Beto & Cia", ("Ana, Beto & Cia",)),
    ],
)
def test_read_splits_artists_written_in_one_field(
    tone: Tone, tag: Tag, music_dir: Path, written: str, expected: tuple[str, ...]
) -> None:
    path = tone("juntos.flac")
    tag(path, title="Dueto", artist=written)
    assert tags.read(path, music_dir).artists == expected


def test_read_uses_the_album_artist_when_no_artist_is_written(tone: Tone, tag: Tag, music_dir: Path) -> None:
    path = tone("coletanea.mp3")
    tag(path, title="Faixa da Coletânea", album_artist="Vários Fictícios")
    info = tags.read(path, music_dir)
    assert info.artists == ("Vários Fictícios",)
    assert info.album_artist == "Vários Fictícios"


@pytest.mark.parametrize("suffix", [*SUFFIXES, "wav"])
def test_read_an_untagged_file_is_described_by_its_names(tone: Tone, music_dir: Path, suffix: str) -> None:
    path = tone(f"Banda Fictícia - Disco Azul/03 Canção Sem Etiqueta.{suffix}")
    info = tags.read(path, music_dir)
    assert info.title == "Canção Sem Etiqueta"
    assert info.artists == ("Banda Fictícia",)
    assert info.album == "Disco Azul"
    assert info.album_artist == "Banda Fictícia"
    assert info.number == 3
    assert info.disc is None
    assert info.year is None
    assert info.tagged is False
    assert info.damaged is False
    assert info.has_cover is False
    assert 900 <= info.duration_ms <= 1300


def test_read_tags_win_over_names_field_by_field(tone: Tone, tag: Tag, music_dir: Path) -> None:
    path = tone("Banda Fictícia - Disco Azul/03 Nome do Arquivo.ogg")
    tag(path, title="Nome da Etiqueta")
    info = tags.read(path, music_dir)
    assert info.title == "Nome da Etiqueta"
    assert info.tagged is True
    assert info.artists == ("Banda Fictícia",)  # what the tags lack still comes from the folder
    assert info.album == "Disco Azul"
    assert info.number == 3


@pytest.mark.parametrize(
    ("date", "year"),
    [("2019", 2019), ("2019-05-04", 2019), ("04/05/1987", 1987), ("sem data", None), ("0000", None), ("2150", None)],
)
def test_read_year(tone: Tone, tag: Tag, music_dir: Path, date: str, year: int | None) -> None:
    path = tone("data.flac")
    tag(path, title="Com Data", date=date)
    assert tags.read(path, music_dir).year == year


@pytest.mark.parametrize(("number", "expected"), [("7", 7), ("07/12", 7), ("0", None), ("1000", None), ("lado B", None)])
def test_read_track_number(tone: Tone, tag: Tag, music_dir: Path, number: str, expected: int | None) -> None:
    path = tone("numero.flac")
    tag(path, title="Com Número", number=number)
    assert tags.read(path, music_dir).number == expected


# ---------------------------------------------------------------- only names


@pytest.mark.parametrize(
    ("relative", "expected"),
    [
        ("Artista - Álbum/01 Título.mp3", ("Título", "Artista", "Álbum", 1, None)),
        ("Artista/Álbum/2-05 - Título.flac", ("Título", "Artista", "Álbum", 5, 2)),
        ("Álbum/07. Nome_Com_Sublinhado.m4a", ("Nome Com Sublinhado", "", "Álbum", 7, None)),
        ("Álbum/12 - Título.ogg", ("Título", "", "Álbum", 12, None)),
        ("Álbum/1.03 Título.ogg", ("Título", "", "Álbum", 3, 1)),
        ("solta.ogg", ("solta", "", "", None, None)),
        ("1999.mp3", ("1999", "", "", None, None)),
        ("Sem Número.wav", ("Sem Número", "", "", None, None)),
        ("A - B - C/05) Título.mp3", ("Título", "A", "B - C", 5, None)),
    ],
)
def test_from_names(tmp_path: Path, relative: str, expected: tuple[str, str, str, int | None, int | None]) -> None:
    assert tags.from_names(tmp_path.joinpath(*relative.split("/")), tmp_path) == expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("cover.jpg", True),
        ("Cover.JPG", True),
        ("folder.png", True),
        ("FRONT.jpeg", True),
        ("album.webp", True),
        ("cover.gif", False),
        ("cover", False),
        ("cover.jpg.txt", False),
        ("back.jpg", False),
        ("minha capa.jpg", False),
        (".jpg", False),
    ],
)
def test_is_folder_art(name: str, expected: bool) -> None:
    assert tags.is_folder_art(name) is expected


# -------------------------------------------------------------- damaged files


@pytest.mark.parametrize("suffix", [*SUFFIXES, "wav", "opus", "aac"])
@pytest.mark.parametrize(
    "content",
    [b"", b"isto nao e audio, e so texto. " * 200, bytes(range(256)) * 16],
    ids=["empty", "text", "noise"],
)
def test_a_damaged_file_does_not_raise(music_dir: Path, suffix: str, content: bytes) -> None:
    path = music_dir / "Banda Fictícia - Disco Azul" / f"04 Quebrada.{suffix}"
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(content)
    info = tags.read(path, music_dir)
    assert info.damaged is True
    assert info.tagged is False
    assert info.has_cover is False
    assert info.duration_ms == 0
    assert info.title == "Quebrada"  # still described by its names
    assert info.artists == ("Banda Fictícia",)
    assert info.album == "Disco Azul"
    assert info.number == 4
    assert info.format == tags.FORMATS[f".{suffix}"]
    assert tags.lyrics(path) is None
    assert tags.cover(path) is None


def test_a_file_that_is_gone_does_not_raise(music_dir: Path) -> None:
    path = music_dir / "sumiu.mp3"
    assert tags.read(path, music_dir).damaged is True
    assert tags.lyrics(path) is None
    assert tags.cover(path) is None


def test_a_cut_off_file_does_not_raise(tone: Tone, music_dir: Path) -> None:
    whole = tone("inteira.flac")
    cut = music_dir / "cortada.flac"
    cut.write_bytes(whole.read_bytes()[:20])
    info = tags.read(cut, music_dir)
    assert info.damaged is True
    assert info.title == "cortada"


def test_an_unknown_extension_is_named_after_itself(music_dir: Path) -> None:
    path = music_dir / "estranho.xyz"
    path.write_bytes(b"nada")
    info = tags.read(path, music_dir)
    assert info.format == "XYZ"
    assert info.damaged is True


# --------------------------------------------------------------------- lyrics


def beside(music_dir: Path, raw: bytes, name: str = "faixa") -> Path:
    """A track (not real audio) with an .lrc next to it; returns the track's path."""
    track = music_dir / f"{name}.mp3"
    track.write_bytes(b"nao e audio")
    track.with_suffix(".lrc").write_bytes(raw)
    return track


def test_lyrics_from_an_lrc_beside_the_file(music_dir: Path) -> None:
    assert tags.lyrics(beside(music_dir, TIMED.encode("utf-8"))) == TIMED


def test_lyrics_lrc_with_a_utf8_signature(music_dir: Path) -> None:
    assert tags.lyrics(beside(music_dir, b"\xef\xbb\xbf" + TIMED.encode("utf-8"))) == TIMED


@pytest.mark.parametrize("encoding", ["utf-16", "utf-16-le", "utf-16-be"])
def test_lyrics_lrc_in_utf16(music_dir: Path, encoding: str) -> None:
    marks = {"utf-16": b"", "utf-16-le": b"\xff\xfe", "utf-16-be": b"\xfe\xff"}
    assert tags.lyrics(beside(music_dir, marks[encoding] + TIMED.encode(encoding))) == TIMED


def test_lyrics_lrc_in_the_old_windows_encoding(music_dir: Path) -> None:
    text = "[00:01.00]Coração de papelão\n[00:03.00]Não há pressa, amanhã"
    assert tags.lyrics(beside(music_dir, text.encode("cp1252"))) == text


@pytest.mark.parametrize("raw", [b"", b"   \r\n\t\n", b"\xef\xbb\xbf"])
def test_lyrics_an_empty_lrc_counts_as_none(music_dir: Path, raw: bytes) -> None:
    assert tags.lyrics(beside(music_dir, raw)) is None


def test_lyrics_an_oversized_lrc_is_left_alone(music_dir: Path) -> None:
    line = b"[00:01.00]Uma linha inventada\n"
    track = beside(music_dir, line * (tags._LYRIC_LIMIT // len(line) + 1))
    assert track.with_suffix(".lrc").stat().st_size > tags._LYRIC_LIMIT
    assert tags.lyrics(track) is None


def test_lyrics_the_lrc_must_have_the_tracks_own_name(music_dir: Path) -> None:
    track = beside(music_dir, TIMED.encode("utf-8"), name="outra")
    other = music_dir / "faixa.mp3"
    other.write_bytes(b"nao e audio")
    assert tags.lyrics(track) == TIMED
    assert tags.lyrics(other) is None


@pytest.mark.parametrize("suffix", SUFFIXES)
def test_lyrics_kept_inside_the_file(tone: Tone, tag: Tag, suffix: str) -> None:
    path = tone(f"com letra.{suffix}")
    assert tags.lyrics(path) is None
    tag(path, title="Com Letra", lyrics=LINES)
    assert tags.lyrics(path) == LINES


@pytest.mark.parametrize("key", ["lyrics", "LYRICS", "unsyncedlyrics", "UNSYNCEDLYRICS", "syncedlyrics", "unsynced lyrics"])
@pytest.mark.parametrize("suffix", ["flac", "ogg"])
def test_lyrics_under_any_of_the_usual_comment_names(tone: Tone, tag: Tag, suffix: str, key: str) -> None:
    path = tone(f"comentario.{suffix}")
    tag(path, title="Com Letra", lyrics=TIMED, lyrics_key=key)
    assert tags.lyrics(path) == TIMED


def test_lyrics_other_comments_are_not_lyrics(tone: Tone, tag: Tag) -> None:
    path = tone("comentario.flac")
    tag(path, title="Sem Letra", lyrics="Isto é só uma observação", lyrics_key="comment")
    assert tags.lyrics(path) is None


def test_lyrics_the_lrc_wins_over_the_text_inside_the_file(tone: Tone, tag: Tag) -> None:
    path = tone("as duas.mp3")
    tag(path, title="As Duas", lyrics=LINES)
    path.with_suffix(".lrc").write_bytes(TIMED.encode("utf-8"))
    assert tags.lyrics(path) == TIMED


def test_lyrics_an_empty_lrc_falls_back_to_the_text_inside_the_file(tone: Tone, tag: Tag) -> None:
    path = tone("lrc vazio.flac")
    tag(path, title="LRC Vazio", lyrics=LINES)
    path.with_suffix(".lrc").write_bytes(b"  \r\n")
    assert tags.lyrics(path) == LINES


# --------------------------------------------------------------------- covers


@pytest.mark.parametrize("suffix", SUFFIXES)
def test_cover_inside_the_file(tone: Tone, tag: Tag, music_dir: Path, png: bytes, suffix: str) -> None:
    path = tone(f"com capa.{suffix}")
    assert tags.cover(path) is None
    tag(path, title="Com Capa", cover=png)
    assert tags.cover(path) == (png, "image/png")
    assert tags.read(path, music_dir).has_cover is True


@pytest.mark.parametrize(
    ("name", "mime"),
    [("cover.jpg", "image/jpeg"), ("Folder.PNG", "image/png"), ("front.jpeg", "image/jpeg"), ("album.webp", "image/webp")],
)
def test_cover_beside_the_file(music_dir: Path, name: str, mime: str) -> None:
    track = music_dir / "disco" / "01 faixa.mp3"
    track.parent.mkdir()
    track.write_bytes(b"nao e audio")
    (track.parent / name).write_bytes(b"imagem de mentira")
    (track.parent / "notas.txt").write_text("não é capa", "utf-8")
    assert tags.cover(track) == (b"imagem de mentira", mime)


def test_cover_inside_the_file_wins_over_the_one_beside_it(tone: Tone, tag: Tag, music_dir: Path, png: bytes) -> None:
    path = tone("disco/01 faixa.flac")
    (path.parent / "cover.jpg").write_bytes(b"imagem de mentira")
    assert tags.cover(path) == (b"imagem de mentira", "image/jpeg")
    assert tags.read(path, music_dir).has_cover is False  # "has_cover" is only about the file itself
    tag(path, title="Com Capa", cover=png)
    assert tags.cover(path) == (png, "image/png")


def test_cover_other_pictures_in_the_folder_are_not_the_cover(music_dir: Path) -> None:
    track = music_dir / "01 faixa.mp3"
    track.write_bytes(b"nao e audio")
    (music_dir / "foto da banda.jpg").write_bytes(b"imagem de mentira")
    (music_dir / "cover.gif").write_bytes(b"imagem de mentira")
    assert tags.cover(track) is None


def test_a_broken_picture_does_not_hide_a_good_track(tone: Tone, tag: Tag, music_dir: Path) -> None:
    from mutagen.oggvorbis import OggVorbis

    path = tone("capa quebrada.ogg")
    tag(path, title="Capa Quebrada")
    audio = OggVorbis(path)
    audio["metadata_block_picture"] = ["isto não é uma imagem em base64!"]
    audio.save()
    info = tags.read(path, music_dir)
    assert info.damaged is False
    assert info.title == "Capa Quebrada"
    assert info.has_cover is False
    assert tags.cover(path) is None
