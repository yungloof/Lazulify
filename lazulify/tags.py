"""Read what an audio file says about itself. The only module that touches mutagen.

A file with no tags is described by its own name and its folder's. A file that cannot be
read at all comes back marked ``damaged`` so a scan can note it and carry on.
"""

from __future__ import annotations

import base64
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import mutagen
from mutagen.flac import FLAC, Picture
from mutagen.id3 import ID3
from mutagen.mp4 import MP4, MP4Cover

log = logging.getLogger("lazulify.tags")

FORMATS: dict[str, str] = {
    ".mp3": "MP3",
    ".flac": "FLAC",
    ".ogg": "Ogg Vorbis",
    ".oga": "Ogg Vorbis",
    ".opus": "Opus",
    ".m4a": "M4A",
    ".aac": "AAC",
    ".wav": "WAV",
}
MIME: dict[str, str] = {
    ".mp3": "audio/mpeg",
    ".flac": "audio/flac",
    ".ogg": "audio/ogg",
    ".oga": "audio/ogg",
    ".opus": "audio/ogg",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".wav": "audio/wav",
}
FOLDER_ART = ("cover", "folder", "front", "album")
_ART_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
_LEADING_NUMBER = re.compile(r"^\s*(?:(\d{1,2})[-.](\d{1,3})|(\d{1,3}))\s*[-._)]*\s+(?=\S)")
_YEAR = re.compile(r"(1[89]\d\d|20\d\d)")


@dataclass(frozen=True, slots=True)
class Tags:
    title: str
    artists: tuple[str, ...]
    album: str
    album_artist: str
    number: int | None
    disc: int | None
    year: int | None
    duration_ms: int
    format: str
    has_cover: bool
    """True when a picture is embedded in the file itself."""
    tagged: bool
    """False when the title had to come from the file name."""
    damaged: bool
    """True when the file could not be read as audio."""


def _text(value: Any) -> str:
    """One clean string out of whatever shape a tag value has."""
    if value is None:
        return ""
    if hasattr(value, "text"):
        value = value.text
    if isinstance(value, (list, tuple)):
        value = value[0] if value else ""
    if isinstance(value, tuple):
        value = value[0] if value else ""
    return str(value).replace("\x00", " ").strip()


def _many(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if hasattr(value, "text"):
        value = value.text
    if not isinstance(value, (list, tuple)):
        value = [value]
    names: list[str] = []
    for item in value:
        for part in re.split(r"\s*[;\x00]\s*|\s+/\s+", str(item)):
            part = part.strip()
            if part and part not in names:
                names.append(part)
    return tuple(names)


def _number(value: Any) -> int | None:
    if isinstance(value, (list, tuple)) and value and isinstance(value[0], tuple):
        value = value[0][0]
    found = re.match(r"\s*(\d+)", _text(value))
    if not found:
        return None
    number = int(found.group(1))
    return number if 0 < number < 1000 else None


def _year(value: Any) -> int | None:
    found = _YEAR.search(_text(value))
    return int(found.group(1)) if found else None


def _fields(audio: Any) -> dict[str, Any]:
    """Pull the same few fields out of ID3 frames, MP4 atoms or Vorbis comments."""
    tags = audio.tags
    if tags is None:
        return {}
    if isinstance(tags, ID3):
        keys = {"title": "TIT2", "artist": "TPE1", "album": "TALB", "album_artist": "TPE2",
                "number": "TRCK", "disc": "TPOS", "date": "TDRC"}
        found = {name: tags.get(key) for name, key in keys.items()}
        found["date"] = found["date"] or tags.get("TYER")
        return found
    if isinstance(audio, MP4):
        keys = {"title": "\xa9nam", "artist": "\xa9ART", "album": "\xa9alb", "album_artist": "aART",
                "number": "trkn", "disc": "disk", "date": "\xa9day"}
        return {name: tags.get(key) for name, key in keys.items()}
    keys = {"title": "title", "artist": "artist", "album": "album", "album_artist": "albumartist",
            "number": "tracknumber", "disc": "discnumber", "date": "date"}
    return {name: tags.get(key) for name, key in keys.items()}


def _embedded_art(audio: Any) -> tuple[bytes, str] | None:
    tags = audio.tags
    try:
        if isinstance(audio, FLAC) and audio.pictures:
            picture = sorted(audio.pictures, key=lambda item: item.type != 3)[0]
            return bytes(picture.data), picture.mime or "image/jpeg"
        if isinstance(tags, ID3):
            frames = sorted(tags.getall("APIC"), key=lambda frame: frame.type != 3)
            if frames:
                return bytes(frames[0].data), frames[0].mime or "image/jpeg"
        elif isinstance(audio, MP4) and tags is not None:
            covers = tags.get("covr") or []
            if covers:
                png = getattr(covers[0], "imageformat", None) == MP4Cover.FORMAT_PNG
                return bytes(covers[0]), "image/png" if png else "image/jpeg"
        elif tags is not None:
            for encoded in tags.get("metadata_block_picture") or []:
                picture = Picture(base64.b64decode(encoded))
                return bytes(picture.data), picture.mime or "image/jpeg"
    except Exception as error:  # a broken picture must not hide a good track
        log.debug("unreadable cover (%s)", type(error).__name__)
    return None


def is_folder_art(name: str) -> bool:
    """Whether a file name is one of the usual album-cover names."""
    stem, dot, suffix = name.lower().rpartition(".")
    return bool(dot) and stem in FOLDER_ART and "." + suffix in _ART_TYPES


def _folder_art(folder: Path) -> Path | None:
    try:
        for entry in sorted(folder.iterdir()):
            if is_folder_art(entry.name) and entry.is_file():
                return entry
    except OSError:
        pass
    return None


def from_names(path: Path, root: Path) -> tuple[str, str, str, int | None, int | None]:
    """Guess title, artist, album, number and disc from ``Artista - Álbum/01 Título.ext``."""
    title = path.stem.replace("_", " ").strip()
    number = disc = None
    found = _LEADING_NUMBER.match(title)
    if found:
        if found.group(3):
            number = int(found.group(3))
        else:
            disc, number = int(found.group(1)), int(found.group(2))
        title = title[found.end():].strip() or title
    artist = album = ""
    parent = path.parent
    if parent != root:
        album = parent.name
        if " - " in album:
            artist, album = (part.strip() for part in album.split(" - ", 1))
        elif parent.parent != root and parent.parent != parent:
            artist = parent.parent.name
    return title, artist, album, number, disc


def read(path: Path, root: Path) -> Tags:
    """Describe one file. Never raises: an unreadable file is returned as damaged."""
    suffix = path.suffix.lower()
    kind = FORMATS.get(suffix, suffix.lstrip(".").upper())
    name_title, name_artist, name_album, name_number, name_disc = from_names(path, root)
    try:
        audio = mutagen.File(path)
        if audio is None or audio.info is None:
            raise ValueError("not audio")
        length = float(getattr(audio.info, "length", 0) or 0)
        fields = _fields(audio)
    except Exception as error:
        log.info("could not read %s (%s)", path.name, type(error).__name__)
        return Tags(name_title, (name_artist,) if name_artist else (), name_album, name_artist,
                    name_number, name_disc, None, 0, kind, False, False, True)
    title = _text(fields.get("title"))
    artists = _many(fields.get("artist"))
    album_artist = _text(fields.get("album_artist"))
    if not artists:
        artists = (album_artist,) if album_artist else ((name_artist,) if name_artist else ())
    return Tags(
        title=title or name_title,
        artists=artists,
        album=_text(fields.get("album")) or name_album,
        album_artist=album_artist or (artists[0] if artists else ""),
        number=_number(fields.get("number")) or name_number,
        disc=_number(fields.get("disc")) or name_disc,
        year=_year(fields.get("date")),
        duration_ms=max(0, round(length * 1000)),
        format=kind,
        has_cover=_embedded_art(audio) is not None,
        tagged=bool(title),
        damaged=False,
    )


_LYRIC_KEYS = {"lyrics", "unsyncedlyrics", "syncedlyrics", "unsynced lyrics"}
_LYRIC_LIMIT = 512 * 1024


def lyrics(path: Path) -> str | None:
    """Lyrics kept with the file: an .lrc beside it, or the text inside its tags."""
    beside = path.with_suffix(".lrc")
    try:
        if beside.is_file() and beside.stat().st_size <= _LYRIC_LIMIT:
            raw = beside.read_bytes()
            if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
                text = raw.decode("utf-16", errors="replace")
            else:
                try:
                    text = raw.decode("utf-8-sig")
                except UnicodeError:
                    text = raw.decode("cp1252", errors="replace")
            if text.strip():
                return text
    except OSError:
        pass
    try:
        audio = mutagen.File(path)
    except Exception:
        return None
    found = getattr(audio, "tags", None) if audio is not None else None
    if found is None:
        return None
    values: list[Any]
    if isinstance(found, ID3):
        values = [frame.text for frame in found.getall("USLT")]
    elif isinstance(audio, MP4):
        values = list(found.get("\xa9lyr") or [])
    else:
        values = [value for key, value in found.items() if str(key).lower() in _LYRIC_KEYS]
    for value in values:
        if isinstance(value, (list, tuple)):
            value = "\n".join(str(item) for item in value)
        text = str(value).replace("\x00", "").strip()
        if text:
            return text
    return None


def cover(path: Path) -> tuple[bytes, str] | None:
    """The picture inside the file, or a cover image sitting beside it."""
    try:
        audio = mutagen.File(path)
    except Exception:
        audio = None
    if audio is not None:
        found = _embedded_art(audio)
        if found is not None:
            return found
    beside = _folder_art(path.parent)
    if beside is not None:
        try:
            return beside.read_bytes(), _ART_TYPES[beside.suffix.lower()]
        except OSError:
            return None
    return None
